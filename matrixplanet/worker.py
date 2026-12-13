"""Background render/send loop with playlist rotation."""
from __future__ import annotations

import threading
import time
from datetime import datetime
from typing import Dict, List

from PySide6.QtCore import QThread, Signal
from PySide6.QtGui import QImage

from . import scenes
from .config import Config
from .core import Device, to_buffer, transition
from .todoist import TodoistClient, TodoistError


def to_qimage(img) -> QImage:
    return QImage(img.tobytes(), img.width, img.height, img.width * 3,
                  QImage.Format_RGB888).copy()


class Worker(QThread):
    status = Signal(str)
    frame = Signal(QImage)
    scene_changed = Signal(str)
    error = Signal(str)

    def __init__(self, cfg: Config) -> None:
        super().__init__()
        self.cfg = cfg
        self.rotation = bool(cfg.rotation)
        self.playlist: List[Dict] = list(cfg.playlist)
        self.index = 0
        self.brightness = cfg.brightness
        self.transition = cfg.transition
        self.transition_speed = cfg.transition_speed
        self.refresh = max(10, int(cfg.todo_refresh))
        self.token = cfg.token
        self.paused = cfg.paused
        self._stop = False
        self._force = True
        self._scene_start = 0.0
        self._tasks = []
        self._todo_error = ""
        self._synced = ""
        self._last_fetch = 0.0
        self._fetching = False
        self._reported_ok = False
        self._reconnect = False
        self.device_pid = None

    # -- ui thread API --------------------------------------------------
    def set_playlist(self, playlist: List[Dict], rotation: bool) -> None:
        current = self.current if self.playlist else None
        clean = [scenes.normalize_entry(dict(p)) for p in playlist if p.get("scene")]
        self.playlist = clean or [{"scene": "todo", "seconds": 30}]
        self.rotation = rotation

        if not rotation:
            # rotation off means "show the first entry only"
            self.index = 0
            self._scene_start = 0.0
        else:
            # keep showing the same scene while the user edits the playlist
            idx = next((i for i, p in enumerate(self.playlist)
                        if current and p.get("id") == current.get("id")), None)
            if idx is None:
                key = current.get("scene") if current else None
                idx = next((i for i, p in enumerate(self.playlist)
                            if p.get("scene") == key), None)
            if idx is None:
                self.index = min(self.index, len(self.playlist) - 1)
                self._scene_start = 0.0
            else:
                self.index = idx
                if self._scene_start == 0.0:
                    self._scene_start = time.time()
        self._force = True

    def set_transition(self, mode: str) -> None:
        self.transition = mode

    def set_transition_speed(self, speed: float) -> None:
        self.transition_speed = float(speed)

    def set_brightness(self, value: int) -> None:
        if value != self.brightness:
            self.brightness = value
            self._force = True

    def set_token(self, token: str) -> None:
        if token != self.token:
            self.token = token
            self._last_fetch = 0.0
            self._force = True

    def set_refresh(self, seconds: int) -> None:
        self.refresh = max(10, int(seconds))

    def set_paused(self, paused: bool) -> None:
        self.paused = paused

    def refresh_now(self) -> None:
        self._last_fetch = 0.0
        self._force = True

    def reconnect(self) -> None:
        self._reconnect = True

    def set_current(self, row: int) -> None:
        if 0 <= row < len(self.playlist):
            self.index = row
            self._scene_start = time.time()
            self._force = True

    def next_scene(self) -> None:
        if len(self.playlist) > 1:
            self.index = (self.index + 1) % len(self.playlist)
            self._scene_start = time.time()
            self._force = True

    def scene_context(self):
        """(tasks, synced, error) for previews."""
        return list(self._tasks), self._synced, self._todo_error

    def snapshot(self):
        """(scene title, remaining seconds) for the header."""
        try:
            scene = scenes.get(self.current["scene"])
            if not self.rotation or len(self.playlist) < 2 or not self._scene_start:
                return scene.title, None
            secs = max(3, int(self.current.get("seconds", 30)))
            return scene.title, max(0, int(secs - (time.time() - self._scene_start)))
        except Exception:
            return "", None

    def stop(self) -> None:
        self._stop = True
        self.wait(3000)

    # -- helpers --------------------------------------------------------
    @property
    def current(self) -> Dict:
        if not self.playlist:
            return {"scene": "todo", "seconds": 30}
        return self.playlist[self.index % len(self.playlist)]

    def _fetch(self) -> None:
        """Kick off a background fetch; the render loop never blocks on HTTP."""
        if self._fetching:
            return
        if not self.token:
            self._todo_error = "还没有配置 Todoist Token"
            self._tasks = []
            return
        self._fetching = True
        token = self.token

        def run() -> None:
            try:
                tasks = TodoistClient(token).today()
                self._tasks = tasks
                self._todo_error = ""
                self._synced = "同步 " + datetime.now().strftime("%H:%M")
            except TodoistError as exc:
                self._todo_error = str(exc)
                self.error.emit(self._todo_error)
            finally:
                self._last_fetch = time.time()
                self._fetching = False
                self._force = True

        threading.Thread(target=run, daemon=True).start()

    def _advance(self, now: float) -> None:
        if not self.rotation or len(self.playlist) < 2:
            return
        if self._scene_start == 0.0:
            self._scene_start = now
            return
        secs = max(3, int(self.current.get("seconds", 30)))
        if now - self._scene_start >= secs:
            self.index = (self.index + 1) % len(self.playlist)
            self._scene_start = now
            self._force = True

    # -- loop -----------------------------------------------------------
    def run(self) -> None:
        dev = None
        try:
            dev = Device()
        except Exception as exc:
            self.status.emit(f"缺少 libusb：{exc}")
        prev = None
        applied_brightness = None
        last_render = 0.0
        last_beat = 0.0

        while not self._stop:
            if self._reconnect and dev.connected:
                dev.close()
                prev = None
                applied_brightness = None
                self._reconnect = False

            if not dev.connected:
                if not dev.open():
                    self.status.emit("未找到设备，等待中…")
                    time.sleep(3)
                    continue
                self.status.emit("已连接")
                self.device_pid = dev.pid
                prev = None
                applied_brightness = None

            if self.paused:
                time.sleep(0.3)
                continue

            now = time.time()
            try:
                if not applied_brightness:
                    # pin the hardware backlight to max; dimming is done in software
                    dev.brightness(100)
                    applied_brightness = True

                if now - last_beat >= 1.0:
                    dev.heartbeat()
                    last_beat = now

                self._advance(now)
                scene = scenes.get(self.current["scene"])
                if scene.key != getattr(self, "_last_scene", None):
                    self._last_scene = scene.key
                    self.scene_changed.emit(scene.title)
                    self._force = True

                if scene.wants_todo and not self._fetching \
                        and now - self._last_fetch >= self.refresh:
                    self._fetch()

                if self._force or now - last_render >= scene.interval:
                    settings = self.current.get("settings") or scenes.get_settings(scene.key)
                    ctx = scenes.SceneContext(datetime.now(), self._tasks, self._synced,
                                              self._todo_error, settings, syncing=self._fetching)
                    img = scenes.dim(scene.render(ctx), self.brightness)
                    prev = transition(dev, prev, to_buffer(img), self.transition,
                                      self.transition_speed)
                    self.frame.emit(to_qimage(img))
                    last_render = now
                    self._force = False
            except IOError as exc:
                self.error.emit(str(exc))
                dev.close()
                prev = None
                applied_brightness = None
                self.status.emit("连接中断，重连中…")
                time.sleep(1.5)
            except Exception as exc:  # keep the loop alive
                self.error.emit(f"{type(exc).__name__}: {exc}")
                time.sleep(1.0)

        dev.close()

    def __del__(self) -> None:
        self._stop = True
