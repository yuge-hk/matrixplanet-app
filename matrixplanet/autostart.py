"""Start at login (macOS LaunchAgent / Linux autostart / Windows registry)."""
from __future__ import annotations

import os
import plistlib
import shlex
import shutil
import subprocess
import sys
from pathlib import Path

LABEL = "com.matrixplanet.app"
APP_NAME = "MatrixPlanet"


def command() -> list:
    if getattr(sys, "frozen", False):
        return [sys.executable]
    return [sys.executable, "-m", "matrixplanet"]


def _plist_path() -> Path:
    return Path.home() / "Library" / "LaunchAgents" / f"{LABEL}.plist"


def _desktop_path() -> Path:
    return Path(os.environ.get("XDG_CONFIG_HOME", Path.home() / ".config")) / "autostart" / f"{LABEL}.desktop"


def plist_text(cmd: list) -> str:
    data = {
        "Label": LABEL,
        "ProgramArguments": cmd,
        "RunAtLoad": True,
        "KeepAlive": False,
        "ProcessType": "Interactive",
    }
    return plistlib.dumps(data).decode()


def desktop_text(cmd: list) -> str:
    return ("[Desktop Entry]\n"
            "Type=Application\n"
            f"Name={APP_NAME}\n"
            f"Exec={' '.join(shlex.quote(c) for c in cmd)}\n"
            "X-GNOME-Autostart-enabled=true\n"
            "Terminal=false\n")


def enabled() -> bool:
    if sys.platform == "darwin":
        return _plist_path().exists()
    if sys.platform.startswith("linux"):
        return _desktop_path().exists()
    if os.name == "nt":
        try:
            import winreg
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER,
                                r"Software\Microsoft\Windows\CurrentVersion\Run") as k:
                winreg.QueryValueEx(k, APP_NAME)
                return True
        except OSError:
            return False
    return False


def set_enabled(on: bool) -> bool:
    try:
        if sys.platform == "darwin":
            path = _plist_path()
            if on:
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_text(plist_text(command()), "utf-8")
                subprocess.run(["launchctl", "unload", str(path)], capture_output=True)
                subprocess.run(["launchctl", "load", "-w", str(path)], capture_output=True)
            else:
                if path.exists():
                    subprocess.run(["launchctl", "unload", "-w", str(path)], capture_output=True)
                    path.unlink(missing_ok=True)
            return True
        if sys.platform.startswith("linux"):
            path = _desktop_path()
            if on:
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_text(desktop_text(command()), "utf-8")
            else:
                path.unlink(missing_ok=True)
            return True
        if os.name == "nt":
            import winreg
            key_path = r"Software\Microsoft\Windows\CurrentVersion\Run"
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, key_path, 0,
                                winreg.KEY_SET_VALUE) as k:
                if on:
                    winreg.SetValueEx(k, APP_NAME, 0, winreg.REG_SZ,
                                      subprocess.list2cmdline(command()))
                else:
                    try:
                        winreg.DeleteValue(k, APP_NAME)
                    except FileNotFoundError:
                        pass
            return True
    except Exception:
        return False
    return False
