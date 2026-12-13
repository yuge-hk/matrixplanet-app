"""Background render/send loop."""
from __future__ import annotations

import time
from datetime import datetime

from PySide6.QtCore import QThread, Signal
from PySide6.QtGui import QImage

from . import scenes
from .config import Config
from .core import Device, present, to_buffer
from .todoist import TodoistClient, TodoistError


def to_qimage(img) -> QImage:
    return QImage(img.tobytes(), img.width, img.height, img.width * 3,
                  QImage.Format_RGB888).copy()


class Worker(QThread):
    status = Signal(str)
    frame = Signal(QImage)
    error = Signal(str)

    def __init__(self, cfg: Config) -> None:
        super().__init__()
        self.cfg = cfg
        self.scene = cfg.scene
        self.brightness = cfg.brightness
        self.refresh = max(10, int(cfg.todo_refresh))
        self.token = cfg.token
        self.paused = cfg.paused
        self._stop = False
        self._force = False
        self._tasks = []
        self._todo_error = ""
        self._synced = ""
        self._last_fetch = 0.0
        self._reported_ok = False

    # -- ui thread API --------------------------------------------------
    def set_scene(self, name: str) -> None:
        if name != self.scene:
            self.scene = name
            self._force = True

    def set_brightness(self, value: int) -> None:
        self.brightness = value

    def set_token(self, token: str) -> None:
        if token != self.token:
            self.token = token
            self._last_fetch = 0.0

    def set_refresh(self, seconds: int) -> None:
        self.refresh = max(10, int(seconds))

    def set_paused(self, paused: bool) -> None:
        self.paused = paused

    def refresh_now(self) -> None:
        self._last_fetch = 0.0
        self._force = True

    def stop(self) -> None:
        self._stop = True
        self.wait(3000)

    # -- data -----------------------------------------------------------
    def _fetch(self) -> None:
        if not self.token:
            self._todo_error = "还没有配置 Todoist Token"
            self._tasks = []
            return
        try:
            self._tasks = TodoistClient(self.token).today()
            self._todo_error = ""
            self._synced = "同步 " + datetime.now().strftime("%H:%M")
        except TodoistError as exc:
            self._todo_error = str(exc)
            self.error.emit(self._todo_error)

    # -- loop -----------------------------------------------------------
    def run(self) -> None:  # noqa: C901
        dev = Device()
        prev = None
        applied_brightness = None
        last_render = 0.0
        last_beat = 0.0

        while not self._stop:
            if not dev.connected:
                if not dev.open():
                    self.status.emit("未找到设备，等待中…")
                    self._reported_ok = False
                    time.sleep(3)
                    continue
                self.status.emit("已连接")
                self._reported_ok = True
                prev = None
                applied_brightness = None

            if self.paused:
                time.sleep(0.3)
                continue

            now = time.time()
            try:
                if applied_brightness != self.brightness:
                    dev.brightness(self.brightness)
                    applied_brightness = self.brightness

                if now - last_beat >= 1.0:
                    dev.heartbeat()
                    last_beat = now

                interval = 1.0 if self.scene == "clock" else 10.0
                if self._force or now - last_render >= interval:
                    if self.scene == "todo" and (now - self._last_fetch >= self.refresh or self._force):
                        self._fetch()
                        self._last_fetch = now
                        self._force = False
                    img = (scenes.render_clock(datetime.now()) if self.scene == "clock"
                           else scenes.render_todo(self._tasks, self._synced, self._todo_error))
                    buf = to_buffer(img)
                    prev = present(dev, prev, buf)
                    self.frame.emit(to_qimage(img))
                    last_render = now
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
