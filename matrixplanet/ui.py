"""Tray icon and settings window (dark two-column layout)."""
from __future__ import annotations

import json
import time
import uuid
from datetime import datetime
from pathlib import Path
from typing import Dict, List, Optional

from PIL import Image, ImageDraw, ImageFont
from PySide6.QtCore import QSize, Qt, QThread, QTimer, Signal
from PySide6.QtGui import (QAction, QActionGroup, QColor, QIcon, QImage, QKeySequence,
                           QPainter, QPixmap, QShortcut)
from PySide6.QtWidgets import (QAbstractItemView, QCheckBox, QComboBox, QDialog, QFormLayout, QFrame, QScrollArea,
                               QHBoxLayout, QLabel, QLineEdit, QListWidget, QMenu,
                               QPushButton, QSlider, QSpinBox, QStyle,
                               QStyledItemDelegate, QSystemTrayIcon, QTabWidget,
                               QVBoxLayout, QWidget)

from . import __version__, autostart, scenes, secrets_store
from .config import Config
from .todoist import TodoistClient
from .worker import Worker, to_qimage

ASSETS = Path(__file__).parent / "assets"
ACCENT = "#e44332"
TEXT = "#e8e8ec"
MUTED = "#9aa0b0"
CARD = "#12141c"

DARK_QSS = f"""
QWidget {{ background:#0b0d14; color:{TEXT}; font-size:13px; }}
QLabel[role="title"] {{ font-size:20px; font-weight:600; }}
QLabel[role="pill"] {{ border-radius:9px; padding:3px 10px; font-size:12px; }}
QLabel[role="muted"] {{ color:{MUTED}; }}
QTabWidget::pane {{ border:1px solid #1e2230; border-radius:10px; top:-1px; }}
QTabBar::tab {{ background:transparent; color:{MUTED}; padding:8px 16px; margin-right:4px; }}
QTabBar::tab:selected {{ color:{TEXT}; border-bottom:2px solid {ACCENT}; }}
QPushButton {{ background:#181b26; border:1px solid #262a3a; border-radius:7px; padding:7px 14px; }}
QPushButton:hover {{ background:#202433; }}
QPushButton:pressed {{ background:#2a2f41; }}
QPushButton#primary {{ background:{ACCENT}; border:none; color:white; font-weight:600; }}
QPushButton#primary:hover {{ background:#f05545; }}
QPushButton#ghost {{ background:transparent; border:1px solid #262a3a; }}
QLineEdit, QSpinBox, QComboBox {{ background:#11131b; border:1px solid #262a3a;
  border-radius:7px; padding:6px 8px; selection-background-color:{ACCENT}; }}
QLineEdit:focus, QSpinBox:focus, QComboBox:focus {{ border-color:#3a4055; }}
QComboBox QAbstractItemView {{ background:#141722; border:1px solid #262a3a;
  selection-background-color:#202433; }}
QSlider::groove:horizontal {{ height:4px; background:#262a3a; border-radius:2px; }}
QSlider::sub-page:horizontal {{ background:{ACCENT}; border-radius:2px; }}
QSlider::handle:horizontal {{ background:{TEXT}; width:14px; margin:-6px 0;
  border-radius:7px; }}
QListWidget {{ background:transparent; border:none; outline:none; }}
QListWidget::item {{ border:1px solid transparent; border-radius:8px; }}
QListWidget::item:selected {{ background:#1a1e2b; border-color:#2a3046; }}
QListWidget::item:hover {{ background:#151823; }}
QMenu {{ background:#12141c; border:1px solid #262a3a; border-radius:8px; padding:6px; }}
QMenu::item {{ padding:6px 18px; border-radius:6px; }}
QMenu::item:selected {{ background:#202433; }}
QScrollBar:vertical {{ background:transparent; width:8px; }}
QScrollBar::handle:vertical {{ background:#2a2f41; border-radius:4px; min-height:24px; }}
QCheckBox::indicator {{ width:16px; height:16px; border-radius:4px;
  border:1px solid #3a4055; background:#11131b; }}
QCheckBox::indicator:checked {{ background:{ACCENT}; border-color:{ACCENT};
  image:url({ASSETS.as_posix()}/check.svg); }}
"""


def app_icon(size: int = 64, paused: bool = False) -> QIcon:
    img = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    color = (90, 94, 110, 255) if paused else (228, 67, 50, 255)
    d.rounded_rectangle([0, 0, size - 1, size - 1], radius=size // 8, fill=color)
    if paused:
        d.rectangle([size * 0.34, size * 0.28, size * 0.45, size * 0.72], fill=(255, 255, 255, 255))
        d.rectangle([size * 0.55, size * 0.28, size * 0.66, size * 0.72], fill=(255, 255, 255, 255))
    else:
        try:
            f = ImageFont.truetype("/Library/Fonts/Arial Unicode.ttf", int(size * 0.62))
        except OSError:
            f = ImageFont.load_default()
        d.text((size * 0.18, size * 0.10), "M", font=f, fill=(255, 255, 255, 255))
    return QIcon(QPixmap.fromImage(
        QImage(img.tobytes(), size, size, size * 4, QImage.Format_RGBA8888).copy()))


class Preview(QLabel):
    def __init__(self) -> None:
        super().__init__()
        self.setMinimumSize(360, 240)
        self.setAlignment(Qt.AlignCenter)
        self.setText("等待设备画面…")
        self.setStyleSheet("background:#06070b;border:1px solid #1e2230;border-radius:12px;color:#3a4055")
        self._img: Optional[QImage] = None

    def set_image(self, img: QImage) -> None:
        if self.text():
            self.setText("")
        self._img = img
        self._rescale()

    def resizeEvent(self, ev) -> None:
        super().resizeEvent(ev)
        self._rescale()

    def _rescale(self) -> None:
        if self._img is None or self.width() < 40 or self.height() < 40:
            return
        pm = QPixmap.fromImage(self._img).scaled(
            self.size() - QSize(10, 10), Qt.KeepAspectRatio, Qt.SmoothTransformation)
        self.setPixmap(pm)


class PlaylistDelegate(QStyledItemDelegate):
    def sizeHint(self, option, index) -> QSize:
        return QSize(0, 38)

    def paint(self, painter: QPainter, option, index) -> None:
        data = index.data(Qt.UserRole) or {}
        painter.save()
        painter.setRenderHint(QPainter.Antialiasing, True)
        bg = QColor("#1a1e2b") if option.state & QStyle.State_Selected else QColor("#12141c")
        if option.state & QStyle.State_MouseOver and not (option.state & QStyle.State_Selected):
            bg = QColor("#161924")
        painter.setPen(Qt.NoPen)
        painter.setBrush(bg)
        painter.drawRoundedRect(option.rect.adjusted(0, 1, -1, -1), 8, 8)
        rect = option.rect.adjusted(10, 0, -12, 0)
        painter.setPen(QColor("#3a3f52"))
        painter.drawText(rect, Qt.AlignVCenter | Qt.AlignLeft, "⋮⋮")
        painter.setPen(QColor(TEXT))
        painter.drawText(rect.adjusted(26, 0, -70, 0), Qt.AlignVCenter | Qt.AlignLeft,
                         str(data.get("title", "")))
        painter.setPen(QColor(MUTED))
        painter.drawText(rect, Qt.AlignVCenter | Qt.AlignRight, f"{data.get('seconds', 30)} 秒")
        painter.restore()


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


_PREVIEW_THREADS = set()


class ScenePreview(QThread):
    done = Signal(int, QImage)

    def __init__(self, gen, inst, values, now, tasks, synced, error) -> None:
        super().__init__()
        self.gen = gen
        self.inst = inst
        self.values = values
        self.now = now
        self.tasks = tasks
        self.synced = synced
        self.error = error

    def run(self) -> None:
        try:
            ctx = scenes.SceneContext(self.now, self.tasks, self.synced, self.error, self.values)
            img = self.inst.render(ctx)
            self.done.emit(self.gen, to_qimage(img))
        except Exception:
            pass


class SceneSettingsDialog(QDialog):
    """Auto-generated form from ``Scene.settings`` with a live preview."""

    def __init__(self, window: "SettingsWindow", scene, values: Dict, row: int) -> None:
        super().__init__(window)
        self.window = window
        self.scene = scene
        self.row = row
        self.setWindowTitle(f"{scene.title} · 画面设置")
        self.setWindowIcon(app_icon())
        self.resize(900, 520)
        self._tester = None
        self._editors = {}
        self._gen = 0
        self._thread = None
        self._pending = False
        self._closing = False
        self._last_key = None
        self._inst = type(scene)()

        root = QVBoxLayout(self)
        root.setContentsMargins(20, 18, 20, 16)
        body = QHBoxLayout()
        body.setSpacing(18)

        form_holder = QWidget()
        form = QFormLayout(form_holder)
        form.setSpacing(10)
        for f in scene.settings:
            key, kind = f["key"], f.get("type", "text")
            val = values.get(key, f.get("default"))
            if kind == "bool":
                w = QCheckBox()
                w.setChecked(bool(val))
                w.toggled.connect(self._schedule)
            elif kind == "choice":
                w = QComboBox()
                for value, label in f.get("choices", []):
                    w.addItem(label, value)
                idx = w.findData(val or f.get("default"))
                w.setCurrentIndex(idx if idx >= 0 else 0)
                w.currentIndexChanged.connect(self._schedule)
            elif kind == "int":
                w = QSpinBox()
                w.setRange(int(f.get("min", 0)), int(f.get("max", 9999)))
                w.setSuffix(f.get("suffix", ""))
                w.setValue(int(val or 0))
                w.valueChanged.connect(self._schedule)
            else:
                w = QLineEdit(str(val or ""))
                if kind == "password":
                    w.setEchoMode(QLineEdit.Password)
                else:
                    w.textChanged.connect(self._schedule)
            self._editors[key] = w
            form.addRow(f.get("label", key), w)
            if f.get("help"):
                hint = QLabel(f["help"])
                hint.setProperty("role", "muted")
                hint.setWordWrap(True)
                form.addRow("", hint)

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.NoFrame)
        scroll.setWidget(form_holder)
        body.addWidget(scroll, 1)

        right = QVBoxLayout()
        self.cap = QLabel("预览（未保存）")
        self.cap.setProperty("role", "muted")
        right.addWidget(self.cap)
        self.preview = Preview()
        self.preview.setFixedSize(420, 280)
        right.addWidget(self.preview)
        if scene.key == "todo":
            note = QLabel("预览使用最近一次同步的数据")
            note.setProperty("role", "muted")
            note.setWordWrap(True)
            right.addWidget(note)
        right.addStretch(1)
        body.addLayout(right)
        root.addLayout(body, 1)

        if scene.key == "todo":
            row = QHBoxLayout()
            self.test_btn = QPushButton("测试连接")
            self.test_btn.clicked.connect(self._test)
            self.test_hint = QLabel("")
            self.test_hint.setProperty("role", "muted")
            row.addWidget(self.test_btn)
            row.addWidget(self.test_hint, 1)
            root.addLayout(row)

        gap = QLabel(f"密钥存储：{secrets_store.backend_label()}")
        gap.setProperty("role", "muted")
        root.addWidget(gap)

        btns = QHBoxLayout()
        btns.addStretch(1)
        cancel = QPushButton("取消")
        cancel.setObjectName("ghost")
        cancel.clicked.connect(self.reject)
        ok = QPushButton("保存")
        ok.setObjectName("primary")
        ok.clicked.connect(self._accept)
        btns.addWidget(cancel)
        btns.addWidget(ok)
        root.addLayout(btns)

        self._timer = QTimer(self)
        self._timer.setSingleShot(True)
        self._timer.setInterval(600)
        self._timer.timeout.connect(self._render)
        QTimer.singleShot(80, self._render)

    def _values(self) -> Dict:
        out = {}
        for f in self.scene.settings:
            key, kind = f["key"], f.get("type", "text")
            w = self._editors[key]
            if kind == "bool":
                out[key] = w.isChecked()
            elif kind == "int":
                out[key] = w.value()
            elif kind == "choice":
                out[key] = w.currentData()
            else:
                out[key] = w.text().strip()
        return out

    # -- preview -------------------------------------------------------
    def _schedule(self, *_) -> None:
        if not self._closing:
            self._timer.start()

    def _render(self) -> None:
        if self._closing:
            return
        if self._thread is not None and self._thread.isRunning():
            self._pending = True
            return
        values = self._values()
        key = repr(sorted(values.items()))
        if key == self._last_key:
            return
        self._last_key = key
        self._gen += 1
        self.cap.setText("预览（更新中…）")
        tasks, synced, error = self.window.worker.scene_context()
        t = ScenePreview(self._gen, self._inst, values, datetime.now(),
                         tasks, synced, error)
        t.done.connect(self._on_preview)
        t.finished.connect(self._on_finished)
        _PREVIEW_THREADS.add(t)
        self._thread = t
        t.start()

    def _on_preview(self, gen: int, img: QImage) -> None:
        if gen == self._gen and not self._closing:
            self.preview.set_image(img)
            self.cap.setText("预览（未保存）")

    def _on_finished(self) -> None:
        t = self._thread
        _PREVIEW_THREADS.discard(t)
        self._thread = None
        self.cap.setText("预览（未保存）")
        if self._pending and not self._closing:
            self._pending = False
            self._render()

    # -- token test ----------------------------------------------------
    def _test(self) -> None:
        token = self._editors.get("token")
        value = token.text().strip() if token else ""
        if not value:
            self.test_hint.setText("先填 Token")
            return
        self.test_btn.setEnabled(False)
        self.test_hint.setText("测试中…")
        self._tester = TokenTester(value)
        self._tester.done.connect(self._test_done)
        self._tester.start()

    def _test_done(self, ok: bool, msg: str) -> None:
        self.test_btn.setEnabled(True)
        self.test_hint.setStyleSheet("color:#7ddc9a" if ok else "color:#ff8a80")
        self.test_hint.setText(("✓ " if ok else "✕ ") + msg)

    def _accept(self) -> None:
        self._closing = True
        self.window.apply_entry_settings(self.row, self._values())
        self.accept()

    def reject(self) -> None:
        self._closing = True
        super().reject()


class SettingsWindow(QWidget):
    def __init__(self, worker: Worker, cfg: Config) -> None:
        super().__init__()
        self.worker = worker
        self.cfg = cfg
        self.setWindowTitle("MatrixPlanet")
        self.setWindowIcon(app_icon())
        self.resize(940, 600)
        self.setMinimumSize(820, 540)

        self.token = cfg.token
        self._token_in_keychain = bool(self.token) and secrets_store.available() \
            and secrets_store.get("todo.token") == self.token
        self._conn = "启动中…"
        self._scene = ""
        self._remaining = None
        self._saving_guard = False

        root = QVBoxLayout(self)
        root.setContentsMargins(18, 14, 18, 12)
        root.setSpacing(12)

        head = QHBoxLayout()
        title = QLabel("MatrixPlanet")
        title.setProperty("role", "title")
        head.addWidget(title)
        self.pill = QLabel("启动中")
        self.pill.setProperty("role", "pill")
        self._set_pill("#3a3f52", "启动中")
        head.addSpacing(10)
        head.addWidget(self.pill)
        self.scene_label = QLabel("")
        self.scene_label.setProperty("role", "muted")
        head.addSpacing(8)
        head.addWidget(self.scene_label)
        head.addStretch(1)
        root.addLayout(head)

        body = QHBoxLayout()
        body.setSpacing(16)
        left = QVBoxLayout()
        left.setSpacing(10)
        self.preview = Preview()
        left.addWidget(self.preview, 1)

        self.banner = QLabel()
        self.banner.setVisible(False)
        self.banner.setWordWrap(True)
        self.banner.setTextFormat(Qt.RichText)
        self.banner.linkActivated.connect(lambda _: self.tabs.setCurrentIndex(0))
        left.addWidget(self.banner)

        row = QHBoxLayout()
        row.addWidget(QLabel("亮度"))
        self.bright = QSlider(Qt.Horizontal)
        self.bright.setToolTip("软件调光：屏幕固件不响应亮度命令，改为缩放画面像素")
        self.bright.setRange(10, 100)
        self.bright.setValue(cfg.brightness)
        self.bright_val = QLabel(f"{cfg.brightness}%")
        self.bright_val.setProperty("role", "muted")
        self.bright_val.setFixedWidth(40)
        self.bright.valueChanged.connect(self._brightness_changed)
        row.addWidget(self.bright, 1)
        row.addWidget(self.bright_val)
        left.addLayout(row)

        quick = QHBoxLayout()
        self.refresh_btn = QPushButton("立即刷新")
        self.refresh_btn.clicked.connect(self._refresh_now)
        self.pause_btn = QPushButton("暂停")
        self.pause_btn.setCheckable(True)
        self.pause_btn.setChecked(cfg.paused)
        self.pause_btn.toggled.connect(self._toggle_pause)
        quick.addWidget(self.refresh_btn)
        quick.addWidget(self.pause_btn)
        quick.addStretch(1)
        left.addLayout(quick)
        body.addLayout(left, 3)

        self.tabs = QTabWidget()
        self.tabs.addTab(self._build_frames_tab(), "画面")
        self.tabs.addTab(self._build_device_tab(), "设备")
        self.tabs.addTab(self._build_general_tab(), "通用")
        body.addWidget(self.tabs, 2)
        root.addLayout(body, 1)

        foot = QHBoxLayout()
        self.saved = QLabel("")
        self.saved.setProperty("role", "muted")
        foot.addWidget(self.saved)
        foot.addStretch(1)
        self.save_btn = QPushButton("保存")
        self.save_btn.setObjectName("primary")
        self.save_btn.clicked.connect(self._save_now)
        self.quit_btn = QPushButton("退出")
        self.quit_btn.setObjectName("ghost")
        self.quit_btn.clicked.connect(self._quit)
        foot.addWidget(self.save_btn)
        foot.addWidget(self.quit_btn)
        root.addLayout(foot)

        self._tester = None
        self._autosave = QTimer(self)
        self._autosave.setSingleShot(True)
        self._autosave.setInterval(600)
        self._autosave.timeout.connect(self._autosave_now)

        self._ticker = QTimer(self)
        self._ticker.setInterval(1000)
        self._ticker.timeout.connect(self._tick)
        self._ticker.start()

        worker.status.connect(self._on_status)
        worker.frame.connect(self.preview.set_image)
        worker.scene_changed.connect(self._on_scene)

        for entry in (cfg.playlist or [scenes.make_entry("todo", 30)]):
            self._append_entry(scenes.normalize_entry(dict(entry)))
        self._recalc_total()
        self._apply(live=False)
        self.worker.set_token(self.token)
        self._update_banner()

        QShortcut(QKeySequence.Preferences, self, activated=self._show_self)
        QShortcut(QKeySequence("Ctrl+R"), self, activated=self._refresh_now)
        QShortcut(QKeySequence("Ctrl+Q"), self, activated=self._quit)

    # ------------------------------------------------------------------
    # tabs
    # ------------------------------------------------------------------
    def _build_frames_tab(self) -> QWidget:
        w = QWidget()
        lay = QVBoxLayout(w)
        lay.setContentsMargins(14, 12, 14, 12)
        lay.setSpacing(10)

        top = QHBoxLayout()
        self.rotation = QCheckBox("轮播")
        self.rotation.setChecked(self.cfg.rotation)
        self.rotation.toggled.connect(lambda *_: self._apply())
        top.addWidget(self.rotation)
        self.total = QLabel("")
        self.total.setProperty("role", "muted")
        top.addStretch(1)
        top.addWidget(self.total)
        lay.addLayout(top)

        self.list = QListWidget(self)
        self.list.setItemDelegate(PlaylistDelegate(self.list))
        self.list.setDragDropMode(QAbstractItemView.InternalMove)
        self.list.setDefaultDropAction(Qt.MoveAction)
        self.list.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.list.setSelectionMode(QAbstractItemView.SingleSelection)
        self.list.setSpacing(2)
        self.list.setContextMenuPolicy(Qt.CustomContextMenu)
        self.list.customContextMenuRequested.connect(self._context_menu)
        self.list.itemDoubleClicked.connect(lambda item: self._open_settings(self.list.row(item)))
        self.list.model().rowsMoved.connect(lambda *_: self._apply())
        lay.addWidget(self.list, 1)

        btns = QHBoxLayout()
        self.add_btn = QPushButton("＋ 添加画面")
        self.add_btn.setMenu(self._add_menu())
        self.del_btn = QPushButton("删除")
        self.del_btn.setObjectName("ghost")
        self.del_btn.clicked.connect(self._remove_selected)
        btns.addWidget(self.add_btn)
        btns.addWidget(self.del_btn)
        btns.addStretch(1)
        lay.addLayout(btns)

        hint = QLabel("拖拽排序 · 右键设置 / 设为当前显示 · 双击打开设置")
        hint.setProperty("role", "muted")
        lay.addWidget(hint)
        return w

    def _add_menu(self) -> QMenu:
        menu = QMenu(self)
        builtin_keys = {"todo", "clock", "stock", "weather", "countdown", "stats", "moon", "nowplaying"}
        groups = {"内置": [], "插件": []}
        for sc in scenes.all_scenes():
            groups["内置" if sc.key in builtin_keys else "插件"].append(sc)
        for name, items in groups.items():
            if not items:
                continue
            menu.addSection(name)
            for sc in items:
                act = menu.addAction(sc.title)
                act.triggered.connect(lambda _=False, k=sc.key: self._add_scene(k))
        return menu

    def _build_device_tab(self) -> QWidget:
        w = QWidget()
        lay = QVBoxLayout(w)
        lay.setContentsMargins(14, 12, 14, 12)
        form = QFormLayout()
        self.dev_state = QLabel("—")
        self.dev_id = QLabel("—")
        form.addRow("状态", self.dev_state)
        form.addRow("设备", self.dev_id)
        form.addRow("链路", QLabel("USB 全速 · 12 Mb/s"))
        form.addRow("显存", QLabel("320×480 · RGB565"))
        lay.addLayout(form)

        row = QHBoxLayout()
        self.reconnect_btn = QPushButton("重新连接")
        self.reconnect_btn.clicked.connect(self.worker.reconnect)
        self.reset_bright = QPushButton("亮度恢复 80%")
        self.reset_bright.setObjectName("ghost")
        self.reset_bright.clicked.connect(lambda: self.bright.setValue(80))
        row.addWidget(self.reconnect_btn)
        row.addWidget(self.reset_bright)
        row.addStretch(1)
        lay.addLayout(row)
        lay.addStretch(1)

        tip = QLabel("拔插屏幕后会自动重连；长时间无响应可点“重新连接”。")
        tip.setWordWrap(True)
        tip.setProperty("role", "muted")
        lay.addWidget(tip)
        return w

    def _build_general_tab(self) -> QWidget:
        w = QWidget()
        lay = QVBoxLayout(w)
        lay.setContentsMargins(14, 12, 14, 12)
        lay.setSpacing(10)

        form = QFormLayout()
        self.transition = QComboBox()
        for value, label in (("grid", "网格（默认）"), ("fine", "细网格"),
                             ("replace", "整体替换"), ("fade", "淡入"),
                             ("dim", "压暗淡入"), ("dissolve", "溶解")):
            self.transition.addItem(label, value)
        idx = self.transition.findData(self.cfg.transition)
        self.transition.setCurrentIndex(idx if idx >= 0 else 0)
        self.transition.currentIndexChanged.connect(self._transition_changed)
        form.addRow("切换动效", self.transition)

        self.speed = QComboBox()
        for value, label in ((0.5, "快"), (1.0, "正常"), (2.0, "慢")):
            self.speed.addItem(label, value)
        idx = self.speed.findData(self.cfg.transition_speed)
        self.speed.setCurrentIndex(idx if idx >= 0 else 1)
        self.speed.currentIndexChanged.connect(self._speed_changed)
        form.addRow("切换速度", self.speed)
        hint = QLabel("只影响场景切换；速度仅对 淡入 / 压暗 / 溶解 生效")
        hint.setProperty("role", "muted")
        form.addRow("", hint)
        lay.addLayout(form)

        self.autostart = QCheckBox("开机自动启动")
        self.autostart.setChecked(autostart.enabled())
        self.autostart.toggled.connect(self._toggle_autostart)
        lay.addWidget(self.autostart)

        self.storage = QLabel("密钥存储：" + secrets_store.backend_label())
        self.storage.setProperty("role", "muted")
        self.storage.setWordWrap(True)
        lay.addWidget(self.storage)

        self.speed.setEnabled(self.cfg.transition in ("fade", "dim", "dissolve"))
        self.onboard_btn = QPushButton("重新运行引导")
        self.onboard_btn.setObjectName("ghost")
        self.onboard_btn.clicked.connect(lambda: self.maybe_onboard(force=True))
        lay.addWidget(self.onboard_btn, alignment=Qt.AlignLeft)

        lay.addStretch(1)
        about = QLabel(f"MatrixPlanet v{__version__} · 仅展示，不写回 Todoist")
        about.setProperty("role", "muted")
        about.setWordWrap(True)
        lay.addWidget(about)
        return w

    # ------------------------------------------------------------------
    # playlist
    # ------------------------------------------------------------------
    def _append_entry(self, entry: Dict) -> None:
        from PySide6.QtWidgets import QListWidgetItem
        item = QListWidgetItem()
        item.setData(Qt.UserRole, dict(entry))
        self._saving_guard = True
        self.list.addItem(item)
        self._saving_guard = False

    def _rows(self) -> List[Dict]:
        return [dict(self.list.item(i).data(Qt.UserRole) or {})
                for i in range(self.list.count())]

    def _renumber(self) -> None:
        rows = self._rows()
        for i, title in enumerate(scenes.display_titles(rows)):
            item = self.list.item(i)
            data = dict(item.data(Qt.UserRole) or {})
            if data.get("title") != title:
                data["title"] = title
                item.setData(Qt.UserRole, data)

    def _add_scene(self, key: str) -> None:
        self._append_entry(scenes.make_entry(key, 30 if key == "todo" else 10))
        self._apply()

    def _remove_selected(self) -> None:
        if self.list.count() <= 1:
            return
        row = self.list.currentRow()
        if row < 0:
            row = self.list.count() - 1
        self.list.takeItem(row)
        self._apply()

    def _recalc_total(self) -> None:
        self.total.setText(f"一轮 {sum(e.get('seconds', 30) for e in self._rows())} 秒")

    def _apply(self, live: bool = True) -> None:
        if self._saving_guard:
            return
        self._renumber()
        self._recalc_total()
        rows = self._rows()
        if live:
            self.worker.set_playlist(rows, self.rotation.isChecked())
        self.cfg.playlist = rows
        self.cfg.rotation = self.rotation.isChecked()
        self._touch()

    def _set_seconds(self, row: int, seconds: int) -> None:
        item = self.list.item(row)
        if not item:
            return
        data = dict(item.data(Qt.UserRole) or {})
        data["seconds"] = seconds
        item.setData(Qt.UserRole, data)
        self._apply()

    def _copy_row(self, row: int) -> None:
        rows = self._rows()
        if row >= len(rows):
            return
        entry = json.loads(json.dumps(rows[row]))
        entry["id"] = uuid.uuid4().hex[:8]
        rows.insert(row + 1, entry)
        self._rebuild(rows)
        self.list.setCurrentRow(row + 1)
        self._apply()

    def _move_row(self, row: int, delta: int) -> None:
        rows = self._rows()
        target = row + delta
        if not (0 <= target < len(rows)):
            return
        rows[row], rows[target] = rows[target], rows[row]
        self._rebuild(rows)
        self.list.setCurrentRow(target)
        self._apply()

    def _rebuild(self, rows: List[Dict]) -> None:
        self._saving_guard = True
        self.list.clear()
        for entry in rows:
            self._append_entry(entry)
        self._saving_guard = False
        self._renumber()

    def _set_current(self, row: int) -> None:
        self.worker.set_current(row)

    def _context_menu(self, pos) -> None:
        item = self.list.itemAt(pos)
        if not item:
            return
        row = self.list.row(item)
        data = item.data(Qt.UserRole) or {}
        menu = QMenu(self)

        act = menu.addAction("画面设置…")
        act.triggered.connect(lambda: self._open_settings(row))
        act = menu.addAction("设为当前显示")
        act.triggered.connect(lambda: self._set_current(row))

        secs = menu.addMenu("停留时间")
        current = int(data.get("seconds", 30))
        for s in (5, 10, 15, 30, 60, 120):
            a = secs.addAction(f"{s} 秒")
            a.setCheckable(True)
            a.setChecked(s == current)
            a.triggered.connect(lambda _=False, v=s: self._set_seconds(row, v))

        menu.addSeparator()
        act = menu.addAction("复制画面")
        act.triggered.connect(lambda: self._copy_row(row))
        act = menu.addAction("上移")
        act.triggered.connect(lambda: self._move_row(row, -1))
        act = menu.addAction("下移")
        act.triggered.connect(lambda: self._move_row(row, 1))
        act = menu.addAction("删除")
        act.triggered.connect(self._remove_selected)
        menu.exec(self.list.viewport().mapToGlobal(pos))

    def _open_settings(self, row: int) -> None:
        rows = self._rows()
        if row >= len(rows):
            return
        entry = rows[row]
        scene = scenes.get(entry["scene"])
        values = dict(entry.get("settings") or {})
        if scene.key == "todo":
            values["token"] = self.token
        dlg = SceneSettingsDialog(self, scene, values, row)
        dlg.exec()

    def apply_entry_settings(self, row: int, values: Dict) -> None:
        rows = self._rows()
        if row >= len(rows):
            return
        entry = rows[row]
        values = dict(values)
        if entry["scene"] == "todo":
            token = values.pop("token", self.token)
            self._set_token(token)
        entry["settings"] = {**(entry.get("settings") or {}), **values}
        item = self.list.item(row)
        item.setData(Qt.UserRole, entry)
        self.worker.set_playlist(self._rows(), self.rotation.isChecked())
        self.cfg.playlist = self._rows()
        self._touch()
        self._update_banner()

    def _set_token(self, token: str) -> None:
        self.token = token
        if token and secrets_store.available() and secrets_store.set("todo.token", token):
            self._token_in_keychain = True
        else:
            self._token_in_keychain = False
        self.worker.set_token(token)

    def apply_todo_settings(self, values: Dict) -> None:
        rows = self._rows()
        for i, entry in enumerate(rows):
            if entry["scene"] == "todo":
                self.apply_entry_settings(i, values)
                return

    def apply_playlist(self, rows: List[Dict], rotation: bool = True) -> None:
        self.rotation.setChecked(rotation)
        entries = [scenes.normalize_entry(dict(r)) for r in rows]
        self._rebuild(entries)
        self._apply()

    # ------------------------------------------------------------------
    # settings
    # ------------------------------------------------------------------
    def _brightness_changed(self, value: int) -> None:
        self.bright_val.setText(f"{value}%")
        self.worker.set_brightness(value)
        self.cfg.brightness = value
        self._touch()

    def _toggle_pause(self, paused: bool) -> None:
        self.worker.set_paused(paused)
        self.pause_btn.setText("继续" if paused else "暂停")
        self.cfg.paused = paused
        self._touch()

    def _refresh_now(self) -> None:
        self.worker.refresh_now()
        self.saved.setText("正在刷新…")

    # ------------------------------------------------------------------
    # autosave
    # ------------------------------------------------------------------
    def _touch(self) -> None:
        self._autosave.start()

    def _sync_cfg(self) -> None:
        self.cfg.token = "" if self._token_in_keychain else self.token
        self.cfg.playlist = self._rows()

    def _autosave_now(self) -> None:
        try:
            self._sync_cfg()
            self.cfg.save()
            self.saved.setText("已自动保存 " + time.strftime("%H:%M:%S"))
        except Exception as exc:
            self.saved.setText(f"保存失败：{exc}")

    def _save_now(self) -> None:
        self._sync_cfg()
        self.cfg.save()
        self.worker.refresh_now()
        self.saved.setText("已保存 " + time.strftime("%H:%M:%S"))

    def maybe_onboard(self, force: bool = False) -> None:
        if self.cfg.onboarded and not force:
            return
        from .onboarding import Onboarding
        Onboarding(self, self.worker, self.cfg).exec()

    def _show_self(self) -> None:
        self.show()
        self.raise_()
        self.activateWindow()

    def _transition_changed(self, *_) -> None:
        mode = self.transition.currentData()
        self.cfg.transition = mode
        self.worker.set_transition(mode)
        self.speed.setEnabled(mode in ("fade", "dim", "dissolve"))
        self._touch()

    def _speed_changed(self, *_) -> None:
        value = float(self.speed.currentData())
        self.cfg.transition_speed = value
        self.worker.set_transition_speed(value)
        self._touch()

    def _toggle_autostart(self, on: bool) -> None:
        ok = autostart.set_enabled(on)
        if ok:
            self.saved.setText(("已设置开机自启 " if on else "已取消开机自启 ")
                               + time.strftime("%H:%M:%S"))
        else:
            self.autostart.blockSignals(True)
            self.autostart.setChecked(not on)
            self.autostart.blockSignals(False)
            self.saved.setText("开机自启设置失败")

    def _update_banner(self) -> None:
        if not self.token:
            self.banner.setText('还没连接 Todoist · <a href="cfg" style="color:#e0b45a">右键画面 → 画面设置</a>')
            self.banner.setStyleSheet("background:#2a2314;color:#e0b45a;border-radius:8px;padding:7px 10px")
            self.banner.setVisible(True)
        elif "已连接" not in self._conn and self._conn != "启动中…":
            self.banner.setText("未找到设备 · 请检查 USB 连接")
            self.banner.setStyleSheet("background:#2a1614;color:#ff8a80;border-radius:8px;padding:7px 10px")
            self.banner.setVisible(True)
        else:
            self.banner.setVisible(False)

    # ------------------------------------------------------------------
    # worker signals
    # ------------------------------------------------------------------
    def _on_status(self, text: str) -> None:
        self._conn = text
        if "未找到" in text:
            self._set_pill("#e44332", "未找到设备")
        elif "中断" in text:
            self._set_pill("#c9972b", "重连中")
        elif "已连接" in text:
            self._set_pill("#28a06a", "已连接")
            self.dev_state.setText("已连接")
            if self.worker.device_pid:
                self.dev_id.setText(f"1209:{self.worker.device_pid:04X}")
        else:
            self._set_pill("#3a3f52", text)
        self._refresh_scene_label()
        self._update_banner()

    def _on_scene(self, title: str) -> None:
        self._scene = title
        self._refresh_scene_label()

    def _tick(self) -> None:
        title, remain = self.worker.snapshot()
        self._scene = title or self._scene
        self._remaining = remain
        self._refresh_scene_label()

    def _refresh_scene_label(self) -> None:
        if not self._scene:
            return
        if self._remaining is None:
            self.scene_label.setText(f"正在显示：{self._scene}")
        else:
            self.scene_label.setText(f"正在显示：{self._scene} · {self._remaining}s 后切换")

    def _set_pill(self, color: str, text: str) -> None:
        self.pill.setText("● " + text)
        self.pill.setStyleSheet(
            f"background:{color}22;color:{color};border-radius:9px;padding:3px 10px;font-size:12px")

    def _quit(self) -> None:
        self.worker.stop()
        from PySide6.QtWidgets import QApplication
        QApplication.quit()

    def closeEvent(self, ev) -> None:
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
        self.act_scene = QAction("正在显示：—", menu)
        self.act_scene.setEnabled(False)
        menu.addAction(self.act_scene)

        act_next = QAction("下一屏", menu)
        act_next.triggered.connect(worker.next_scene)
        menu.addAction(act_next)
        menu.addSeparator()

        act_show = QAction("设置…", menu)
        act_show.triggered.connect(self._show)
        menu.addAction(act_show)

        self.act_pause = QAction("暂停", menu)
        self.act_pause.setCheckable(True)
        self.act_pause.setChecked(cfg.paused)
        self.act_pause.toggled.connect(self._toggle_pause)
        menu.addAction(self.act_pause)

        bright = menu.addMenu("亮度")
        group = QActionGroup(bright)
        for pct in (25, 50, 75, 100):
            a = QAction(f"{pct}%", bright)
            a.setCheckable(True)
            a.triggered.connect(lambda _=False, p=pct: self._set_bright(p))
            group.addAction(a)
            bright.addAction(a)

        act_refresh = QAction("立即刷新", menu)
        act_refresh.triggered.connect(worker.refresh_now)
        menu.addAction(act_refresh)

        menu.addSeparator()
        act_quit = QAction("退出", menu)
        act_quit.triggered.connect(window._quit)
        menu.addAction(act_quit)

        self.setContextMenu(menu)
        self.activated.connect(self._activated)
        self._timer = QTimer(self)
        self._timer.setInterval(1000)
        self._timer.timeout.connect(self._tick)
        self._timer.start()

    def _tick(self) -> None:
        title, remain = self.worker.snapshot()
        if title:
            suffix = f" · {remain}s" if remain is not None else ""
            self.act_scene.setText(f"正在显示：{title}{suffix}")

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
        self.window.pause_btn.setChecked(paused)
        self.setIcon(app_icon(paused=paused))

    def _set_bright(self, pct: int) -> None:
        self.window.bright.setValue(pct)
