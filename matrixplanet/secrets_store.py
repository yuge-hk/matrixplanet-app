"""Token storage: OS keychain when possible, config file as fallback."""
from __future__ import annotations

import shutil
import subprocess
import sys

SERVICE = "matrixplanet"
ACCOUNT = "todoist-token"


def _run(args, timeout=6):
    return subprocess.run(args, capture_output=True, text=True, timeout=timeout)


def available() -> bool:
    if sys.platform == "darwin":
        return shutil.which("security") is not None
    if sys.platform.startswith("linux"):
        return shutil.which("secret-tool") is not None
    return False


def get() -> str:
    """Return the stored token, or '' if none/unavailable."""
    try:
        if sys.platform == "darwin":
            r = _run(["security", "find-generic-password", "-a", ACCOUNT, "-s", SERVICE, "-w"])
        elif sys.platform.startswith("linux"):
            r = _run(["secret-tool", "lookup", "service", SERVICE, "account", ACCOUNT])
        else:
            return ""
        return r.stdout.strip() if r.returncode == 0 else ""
    except Exception:
        return ""


def set(token: str) -> bool:
    """Store the token. Returns True on success."""
    token = token.strip()
    try:
        if sys.platform == "darwin":
            r = _run(["security", "add-generic-password", "-a", ACCOUNT, "-s", SERVICE,
                      "-w", token, "-U"])
            return r.returncode == 0
        if sys.platform.startswith("linux"):
            r = subprocess.run(["secret-tool", "store", "--label=MatrixPlanet",
                                "service", SERVICE, "account", ACCOUNT],
                               input=token, capture_output=True, text=True, timeout=6)
            return r.returncode == 0
    except Exception:
        return False
    return False


def delete() -> None:
    try:
        if sys.platform == "darwin":
            _run(["security", "delete-generic-password", "-a", ACCOUNT, "-s", SERVICE])
        elif sys.platform.startswith("linux"):
            _run(["secret-tool", "clear", "service", SERVICE, "account", ACCOUNT])
    except Exception:
        pass
