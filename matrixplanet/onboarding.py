"""First-run wizard: device check -> Todoist token -> pick scenes."""
from __future__ import annotations

from PySide6.QtCore import Qt, QTimer
from PySide6.QtGui import QDesktopServices
from PySide6.QtCore import QUrl
from PySide6.QtWidgets import (QCheckBox, QDialog, QHBoxLayout, QLabel, QLineEdit,
                               QPushButton, QSpinBox, QStackedWidget, QVBoxLayout,
                               QWidget)

from . import scenes
from .config import Config
from .ui import TokenTester, app_icon
from .worker import Worker

STEPS = ["设备", "账号", "画面"]


class Onboarding(QDialog):
    def __init__(self, window, worker: Worker, cfg: Config) -> None:
        super().__init__(window)
        self.window = window
        self.worker = worker
        self.cfg = cfg
        self.setWindowTitle("欢迎使用 MatrixPlanet")
        self.setWindowIcon(app_icon())
        self.setModal(True)
        self.resize(560, 420)

        root = QVBoxLayout(self)
        root.setContentsMargins(24, 20, 24, 18)
        root.setSpacing(14)

        self.step_label = QLabel("")
        self.step_label.setProperty("role", "muted")
        root.addWidget(self.step_label)

        self.stack = QStackedWidget()
        self.stack.addWidget(self._page_device())
        self.stack.addWidget(self._page_account())
        self.stack.addWidget(self._page_scenes())
        root.addWidget(self.stack, 1)

        nav = QHBoxLayout()
        self.skip_btn = QPushButton("跳过引导")
        self.skip_btn.setObjectName("ghost")
        self.skip_btn.clicked.connect(self.reject)
        nav.addWidget(self.skip_btn)
        nav.addStretch(1)
        self.back_btn = QPushButton("上一步")
        self.back_btn.setObjectName("ghost")
        self.back_btn.clicked.connect(self._back)
        self.next_btn = QPushButton("下一步")
        self.next_btn.setObjectName("primary")
        self.next_btn.clicked.connect(self._next)
        nav.addWidget(self.back_btn)
        nav.addWidget(self.next_btn)
        root.addLayout(nav)

        self._timer = QTimer(self)
        self._timer.setInterval(800)
        self._timer.timeout.connect(self._poll_device)
        self._timer.start()
        self._update()

    # -- pages ---------------------------------------------------------
    def _page_device(self) -> QWidget:
        w = QWidget()
        lay = QVBoxLayout(w)
        lay.setContentsMargins(0, 0, 0, 0)
        title = QLabel("先确认屏幕已连接")
        title.setProperty("role", "title")
        lay.addWidget(title)
        lay.addWidget(QLabel("插上 MatrixPlanet 副屏，识别到之后点「下一步」。"))
        self.device_status = QLabel("检测中…")
        self.device_status.setStyleSheet("color:#c9972b")
        lay.addSpacing(8)
        lay.addWidget(self.device_status)
        lay.addStretch(1)
        tip = QLabel("没有屏幕也可以先跳过，之后在「设备」页重新连接。")
        tip.setProperty("role", "muted")
        tip.setWordWrap(True)
        lay.addWidget(tip)
        return w

    def _page_account(self) -> QWidget:
        w = QWidget()
        lay = QVBoxLayout(w)
        lay.setContentsMargins(0, 0, 0, 0)
        title = QLabel("连接 Todoist")
        title.setProperty("role", "title")
        lay.addWidget(title)
        lay.addWidget(QLabel("在 Todoist 设置里生成 API Token，粘贴到这里："))
        self.token = QLineEdit(self.window.token)
        self.token.setEchoMode(QLineEdit.Password)
        self.token.setPlaceholderText("粘贴 API Token")
        lay.addWidget(self.token)

        row = QHBoxLayout()
        self.test_btn = QPushButton("测试连接")
        self.test_btn.clicked.connect(self._test)
        link = QPushButton("如何获取")
        link.setObjectName("ghost")
        link.clicked.connect(lambda: QDesktopServices.openUrl(
            QUrl("https://app.todoist.com/app/settings/integrations/developer")))
        row.addWidget(self.test_btn)
        row.addWidget(link)
        row.addStretch(1)
        lay.addLayout(row)

        self.account_hint = QLabel("")
        self.account_hint.setProperty("role", "muted")
        self.account_hint.setWordWrap(True)
        lay.addWidget(self.account_hint)
        lay.addStretch(1)
        self._tester = None
        return w

    def _page_scenes(self) -> QWidget:
        w = QWidget()
        lay = QVBoxLayout(w)
        lay.setContentsMargins(0, 0, 0, 0)
        title = QLabel("选择要显示的画面")
        title.setProperty("role", "title")
        lay.addWidget(title)
        lay.addWidget(QLabel("之后随时可以在设置里增删、拖拽排序。"))
        self.scene_boxes = []
        for key, default in (("todo", 30), ("clock", 10)):
            sc = scenes.get(key)
            row = QHBoxLayout()
            box = QCheckBox(sc.title)
            box.setChecked(True)
            spin = QSpinBox()
            spin.setRange(3, 3600)
            spin.setValue(default)
            spin.setSuffix(" 秒")
            row.addWidget(box)
            row.addStretch(1)
            row.addWidget(spin)
            lay.addLayout(row)
            self.scene_boxes.append((key, box, spin))
        lay.addStretch(1)
        return w

    # -- flow ----------------------------------------------------------
    def _poll_device(self) -> None:
        text = self.window._conn
        connected = "已连接" in text
        self.device_status.setText("● 已识别到屏幕" if connected else f"● {text}")
        self.device_status.setStyleSheet("color:#28a06a" if connected else "color:#c9972b")

    def _update(self) -> None:
        i = self.stack.currentIndex()
        self.step_label.setText(f"第 {i + 1} / {len(STEPS)} 步 · {STEPS[i]}")
        self.back_btn.setEnabled(i > 0)
        self.next_btn.setText("完成" if i == len(STEPS) - 1 else "下一步")

    def _back(self) -> None:
        self.stack.setCurrentIndex(max(0, self.stack.currentIndex() - 1))
        self._update()

    def _next(self) -> None:
        i = self.stack.currentIndex()
        if i == 1:
            self._commit_token()
        if i < len(STEPS) - 1:
            self.stack.setCurrentIndex(i + 1)
            self._update()
            return
        self._finish()

    def _commit_token(self) -> None:
        token = self.token.text().strip()
        if not token:
            self.account_hint.setText("没有 Token 也可以，之后再填")
            return
        values = dict(scenes.get_settings("todo"))
        values["token"] = token
        self.window.apply_scene_settings("todo", values)

    def _test(self) -> None:
        token = self.token.text().strip()
        if not token:
            self.account_hint.setText("先粘贴 Token")
            return
        self.test_btn.setEnabled(False)
        self.account_hint.setText("测试中…")
        self._tester = TokenTester(token)
        self._tester.done.connect(self._test_done)
        self._tester.start()

    def _test_done(self, ok: bool, msg: str) -> None:
        self.test_btn.setEnabled(True)
        self.account_hint.setText(("✓ " if ok else "✕ ") + msg)
        self.account_hint.setStyleSheet("color:#7ddc9a" if ok else "color:#ff8a80")

    def reject(self) -> None:
        # skipping should not ask again next launch
        self.cfg.onboarded = True
        try:
            self.cfg.save()
        except Exception:
            pass
        super().reject()

    def _finish(self) -> None:
        rows = [{"scene": key, "seconds": spin.value()}
                for key, box, spin in self.scene_boxes if box.isChecked()]
        if not rows:
            rows = [{"scene": "todo", "seconds": 30}]
        self.window.apply_playlist(rows, rotation=True)
        self.cfg.onboarded = True
        self.window._save_now()
        self.accept()
