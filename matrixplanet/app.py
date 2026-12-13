"""Application entry point."""
from __future__ import annotations

import sys

from PySide6.QtCore import QTimer
from PySide6.QtWidgets import QApplication

from . import scenes, secrets_store
from .config import Config, scenes_dir
from .ui import DARK_QSS, SettingsWindow, Tray, app_icon
from .worker import Worker


def main() -> int:
    selftest = "--selftest" in sys.argv
    if selftest:
        import os
        os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

    cfg = Config.load()
    scenes.load_plugins(scenes_dir())
    for key, values in (cfg.scene_settings or {}).items():
        scenes.set_settings(key, values)

    # token lives in the OS keychain; migrate old keys / plain-text values
    stored = secrets_store.get("todo.token") or secrets_store.get("todoist-token")
    if stored:
        secrets_store.set("todo.token", stored)
        if cfg.token:                       # scrub plain-text copy on disk
            cfg.token = ""
            cfg.save()
        cfg.token = stored
    elif cfg.token and secrets_store.available() and secrets_store.set("todo.token", cfg.token):
        cfg.token = ""
        cfg.save()

    todo = scenes.get_settings("todo")
    if cfg.todo_refresh:
        todo["refresh"] = cfg.todo_refresh
    scenes.set_settings("todo", todo)

    app = QApplication(sys.argv)
    app.setStyle("Fusion")
    app.setStyleSheet(DARK_QSS)
    app.setApplicationName("MatrixPlanet")
    app.setQuitOnLastWindowClosed(False)
    app.setWindowIcon(app_icon(256))

    worker = Worker(cfg)
    window = SettingsWindow(worker, cfg)
    window.setWindowIcon(app_icon())
    tray = Tray(window, worker, cfg)
    tray.show()

    worker.start()
    if selftest:
        QTimer.singleShot(4000, app.quit)
    else:
        if "--show" in sys.argv:
            window.show()
        QTimer.singleShot(700, window.maybe_onboard)

    def cleanup() -> None:
        worker.stop()
        if not selftest:
            try:
                cfg.save()
            except Exception:
                pass

    app.aboutToQuit.connect(cleanup)
    code = app.exec()
    if selftest:
        print("SELFTEST OK")
    return code


if __name__ == "__main__":
    raise SystemExit(main())
