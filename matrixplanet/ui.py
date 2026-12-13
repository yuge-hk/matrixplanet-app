"""Tray icon and settings window."""
from __future__ import annotations

import webbrowser

from PIL import Image, ImageDraw, ImageFont
from PySide6.QtCore import Qt, QThread, Signal
from PySide6.QtGui import QAction, QActionGroup, QIcon, QImage, QPixmap
from PySide6.QtWidgets import (QCheckBox, QComboBox, QFormLayout, QHBoxLayout,
                               QLabel, QLineEdit, QMenu, QPushButton, QSlider,
                               QSpinBox, QSystemTrayIcon, QVBoxLayout, QWidget)

from .config import Config
from .todoist import TodoistClient
from .worker import Worker


def app_icon(size: int = 64) -> QIcon:
    img = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    r = size // 8
    d.rounded_rectangle([0, 0, size - 1, size - 1], radius=r, fill=(228, 67, 50, 255))
    try:
        f = ImageFont.truetype("/Library/Fonts/Arial Unicode.ttf", int(size * 0.62))
    except OSError:
        f = ImageFont.load_default()
    d.text((size * 0.18, size * 0.10), "M", font=f, fill=(255, 255, 255, 255))
    return QIcon(QPixmap.fromImage(
        QImage(img.tobytes(), size, size, size * 4, QImage.Format_RGBA8888).copy()))


def pil_to_pixmap(img) -> QPixmap:
    return QPixmap.fromImage(
        QImage(img.tobytes(), img.width, img.height, img.width * 3,
               QImage.Format_RGB888).copy())


class TokenTester(QThread):
    done = Signal(bool, str)

    def __init__(self, token: str) -> None:
        super().__init__()
        self.token = token

    def run(self) -> None:
        try:
            tasks = TodoistClient(self.token).today()
            self.done.emit(True, f"连接成功，今天 {len(tasks)} 项")
        except Exception as exc:
            self.done.emit(False, str(exc)[:120])


class SettingsWindow(QWidget):
    def __init__(self, worker: Worker, cfg: Config) -> None:
        super().__init__()
        self.worker = worker
        self.cfg = cfg
        self.setWindowTitle("MatrixPlanet")
        self.setWindowIcon(app_icon())
        self.setMinimumWidth(560)

        root = QVBoxLayout(self)

        # status
        self.status = QLabel("启动中…")
        self.status.setStyleSheet("color:#888;font-size:12px")
        root.addWidget(self.status)

        # preview
        self.preview = QLabel()
        self.preview.setFixedSize(480, 320)
        self.preview.setStyleSheet("background:#080a10;border:1px solid #333;border-radius:8px")
        self.preview.setAlignment(Qt.AlignCenter)
        root.addWidget(self.preview, alignment=Qt.AlignHCenter)

        # form
        form = QFormLayout()
        self.scene = QComboBox()
        self.scene.addItem("Todoist 待办", "todo")
        self.scene.addItem("时钟", "clock")
        self.scene.setCurrentIndex(0 if cfg.scene == "todo" else 1)
        self.scene.currentIndexChanged.connect(self._scene_changed)
        form.addRow("画面", self.scene)

        row = QHBoxLayout()
        self.bright = QSlider(Qt.Horizontal)
        self.bright.setRange(0, 100)
        self.bright.setValue(cfg.brightness)
        self.bright_val = QLabel(f"{cfg.brightness}%")
        self.bright.valueChanged.connect(self._brightness_changed)
        row.addWidget(self.bright)
        row.addWidget(self.bright_val)
        form.addRow("亮度", row)

        self.refresh = QSpinBox()
        self.refresh.setRange(10, 3600)
        self.refresh.setValue(cfg.todo_refresh)
        self.refresh.setSuffix(" 秒")
        self.refresh.valueChanged.connect(lambda v: self.worker.set_refresh(v))
        form.addRow("Todoist 刷新", self.refresh)

        tok_row = QHBoxLayout()
        self.token = QLineEdit(cfg.token)
        self.token.setEchoMode(QLineEdit.Password)
        self.token.setPlaceholderText("Todoist → 设置 → 集成 → 开发者 → API Token")
        self.token.textChanged.connect(lambda t: self.worker.set_token(t.strip()))
        self.test_btn = QPushButton("测试")
        self.test_btn.clicked.connect(self._test_token)
        tok_row.addWidget(self.token)
        tok_row.addWidget(self.test_btn)
        form.addRow("API Token", tok_row)

        self.autostart = QCheckBox("开机自动启动")
        self.autostart.setChecked(False)
        self.autostart.setEnabled(False)
        self.autostart.setToolTip("后续版本支持")
        form.addRow("", self.autostart)

        root.addLayout(form)

        buttons = QHBoxLayout()
        self.hint = QLabel("")
        self.hint.setStyleSheet("color:#7d7")
        self.save_btn = QPushButton("保存")
        self.save_btn.clicked.connect(self._save)
        self.close_btn = QPushButton("关闭窗口")
        self.close_btn.clicked.connect(self.hide)
        buttons.addWidget(self.hint)
        buttons.addStretch(1)
        buttons.addWidget(self.save_btn)
        buttons.addWidget(self.close_btn)
        root.addLayout(buttons)

        self._tester = None
        worker.status.connect(self.status.setText)
        worker.frame.connect(self._on_frame)

    # -- slots ---------------------------------------------------------
    def _on_frame(self, qimg: QImage) -> None:
        self.preview.setPixmap(QPixmap.fromImage(qimg))

    def _scene_changed(self, idx: int) -> None:
        self.worker.set_scene(self.scene.itemData(idx))
        self.cfg.scene = self.scene.itemData(idx)

    def _brightness_changed(self, value: int) -> None:
        self.bright_val.setText(f"{value}%")
        self.worker.set_brightness(value)
        self.cfg.brightness = value

    def _test_token(self) -> None:
        token = self.token.text().strip()
        if not token:
            self.hint.setStyleSheet("color:#f88")
            self.hint.setText("先填 Token")
            return
        self.test_btn.setEnabled(False)
        self.hint.setStyleSheet("color:#888")
        self.hint.setText("测试中…")
        self._tester = TokenTester(token)
        self._tester.done.connect(self._test_done)
        self._tester.start()

    def _test_done(self, ok: bool, msg: str) -> None:
        self.test_btn.setEnabled(True)
        self.hint.setStyleSheet("color:#7d7" if ok else "color:#f88")
        self.hint.setText(msg)

    def _save(self) -> None:
        self.cfg.token = self.token.text().strip()
        self.cfg.scene = self.scene.currentData()
        self.cfg.brightness = self.bright.value()
        self.cfg.todo_refresh = self.refresh.value()
        self.cfg.paused = self.worker.paused
        self.cfg.save()
        self.worker.refresh_now()
        self.hint.setStyleSheet("color:#7d7")
        self.hint.setText("已保存")

    def closeEvent(self, ev) -> None:  # keep living in the tray
        ev.ignore()
        self.hide()


class Tray(QSystemTrayIcon):
    def __init__(self, window: SettingsWindow, worker: Worker, cfg: Config) -> None:
        super().__init__(app_icon(), window)
        self.window = window
        self.worker = worker
        self.cfg = cfg
        self.setToolTip("MatrixPlanet")

        menu = QMenu()
        act_show = QAction("设置…", menu)
        act_show.triggered.connect(self._show)
        menu.addAction(act_show)

        self.act_pause = QAction("暂停", menu)
        self.act_pause.setCheckable(True)
        self.act_pause.toggled.connect(self._toggle_pause)
        menu.addAction(self.act_pause)

        bright = menu.addMenu("亮度")
        group = QActionGroup(bright)
        for pct in (25, 50, 75, 100):
            a = QAction(f"{pct}%", bright)
            a.setCheckable(True)
            a.setChecked(pct == 80)
            a.triggered.connect(lambda _=False, p=pct: self._set_bright(p))
            group.addAction(a)
            bright.addAction(a)

        act_refresh = QAction("立即刷新", menu)
        act_refresh.triggered.connect(worker.refresh_now)
        menu.addAction(act_refresh)

        menu.addSeparator()
        act_quit = QAction("退出", menu)
        act_quit.triggered.connect(self._quit)
        menu.addAction(act_quit)

        self.setContextMenu(menu)
        self.activated.connect(self._activated)

    def _show(self) -> None:
        self.window.show()
        self.window.raise_()
        self.window.activateWindow()

    def _activated(self, reason) -> None:
        if reason == QSystemTrayIcon.Trigger:
            self._show()

    def _toggle_pause(self, paused: bool) -> None:
        self.worker.set_paused(paused)
        self.act_pause.setText("继续" if paused else "暂停")

    def _set_bright(self, pct: int) -> None:
        self.worker.set_brightness(pct)
        self.window.bright.setValue(pct)

    def _quit(self) -> None:
        self.worker.stop()
        self.hide()
        from PySide6.QtWidgets import QApplication
        QApplication.quit()
