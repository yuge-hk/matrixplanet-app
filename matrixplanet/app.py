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
    cfg = Config.load()
    scenes.load_plugins(scenes_dir())

    # token lives in the OS keychain; migrate any plain-text value
    stored = secrets_store.get()
    if stored:
        if cfg.token:                       # scrub plain-text copy on disk
            keep = stored
            cfg.token = ""
            cfg.save()
            cfg.token = keep
    elif cfg.token and secrets_store.available() and secrets_store.set(cfg.token):
        cfg.token = ""
        cfg.save()

    app = QApplication(sys.argv)
    app.setStyle("Fusion")
    app.setStyleSheet(DARK_QSS)
    app.setApplicationName("MatrixPlanet")
    app.setQuitOnLastWindowClosed(False)
    app.setWindowIcon(app_icon())

    worker = Worker(cfg)
    window = SettingsWindow(worker, cfg)
    window.setWindowIcon(app_icon())
    tray = Tray(window, worker, cfg)
    tray.show()

    worker.start()
    if "--show" in sys.argv:
        window.show()
    QTimer.singleShot(700, window.maybe_onboard)

    def cleanup() -> None:
        worker.stop()
        try:
            cfg.save()
        except Exception:
            pass

    app.aboutToQuit.connect(cleanup)
    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())
