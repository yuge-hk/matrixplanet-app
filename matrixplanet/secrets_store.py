"""Secret storage: keyring / native keychain / Windows DPAPI / config fallback."""
from __future__ import annotations

import base64
import ctypes
import os
import shutil
import subprocess
import sys
from pathlib import Path

SERVICE = "matrixplanet"
DEFAULT_KEY = "todoist-token"


def _run(args, timeout=6):
    return subprocess.run(args, capture_output=True, text=True, timeout=timeout)


# ---------------------------------------------------------------------------
# backends
# ---------------------------------------------------------------------------
def _keyring():
    try:
        import keyring  # optional dependency
        return keyring
    except Exception:
        return None


def _dpapi_path(key: str) -> Path:
    base = Path(os.environ.get("APPDATA", Path.home())) / "matrixplanet"
    base.mkdir(parents=True, exist_ok=True)
    return base / f"secret_{key}.bin"


def _dpapi(data: bytes, encrypt: bool) -> bytes:
    import ctypes.wintypes as wt

    class BLOB(ctypes.Structure):
        _fields_ = [("cbData", wt.DWORD), ("pbData", ctypes.POINTER(ctypes.c_char))]

    def blob(b: bytes):
        buf = ctypes.create_string_buffer(b, len(b))
        return BLOB(len(b), ctypes.cast(buf, ctypes.POINTER(ctypes.c_char))), buf

    src, _keep = blob(data)
    dst = BLOB()
    fn = ctypes.windll.crypt32.CryptProtectData if encrypt else ctypes.windll.crypt32.CryptUnprotectData
    if not fn(ctypes.byref(src), None, None, None, None, 0, ctypes.byref(dst)):
        raise OSError("DPAPI failed")
    try:
        return ctypes.string_at(dst.pbData, dst.cbData)
    finally:
        ctypes.windll.kernel32.LocalFree(dst.pbData)


def backend() -> str:
    if _keyring() is not None:
        return "keyring"
    if sys.platform == "darwin" and shutil.which("security"):
        return "macos-keychain"
    if sys.platform.startswith("linux") and shutil.which("secret-tool"):
        return "secret-service"
    if os.name == "nt":
        return "dpapi"
    return "file"


def backend_label() -> str:
    return {
        "keyring": "系统密钥环",
        "macos-keychain": "macOS 钥匙串",
        "secret-service": "Secret Service",
        "dpapi": "Windows DPAPI",
        "file": "配置文件（明文）",
    }.get(backend(), "配置文件（明文）")


def available() -> bool:
    return backend() != "file"


# ---------------------------------------------------------------------------
# public api
# ---------------------------------------------------------------------------
def get(key: str = DEFAULT_KEY) -> str:
    b = backend()
    try:
        if b == "keyring":
            return _keyring().get_password(SERVICE, key) or ""
        if b == "macos-keychain":
            r = _run(["security", "find-generic-password", "-a", key, "-s", SERVICE, "-w"])
            return r.stdout.strip() if r.returncode == 0 else ""
        if b == "secret-service":
            r = _run(["secret-tool", "lookup", "service", SERVICE, "account", key])
            return r.stdout.strip() if r.returncode == 0 else ""
        if b == "dpapi":
            p = _dpapi_path(key)
            if not p.exists():
                return ""
            return _dpapi(base64.b64decode(p.read_bytes()), False).decode("utf-8")
    except Exception:
        return ""
    return ""


def set(key: str, value: str) -> bool:  # noqa: A001 - keep the short name
    value = (value or "").strip()
    b = backend()
    try:
        if b == "keyring":
            _keyring().set_password(SERVICE, key, value)
            return True
        if b == "macos-keychain":
            r = _run(["security", "add-generic-password", "-a", key, "-s", SERVICE,
                      "-w", value, "-U"])
            return r.returncode == 0
        if b == "secret-service":
            r = subprocess.run(["secret-tool", "store", "--label=MatrixPlanet",
                                "service", SERVICE, "account", key],
                               input=value, capture_output=True, text=True, timeout=6)
            return r.returncode == 0
        if b == "dpapi":
            p = _dpapi_path(key)
            p.write_bytes(base64.b64encode(_dpapi(value.encode("utf-8"), True)))
            p.chmod(0o600)
            return True
    except Exception:
        return False
    return False


def delete(key: str = DEFAULT_KEY) -> None:
    b = backend()
    try:
        if b == "keyring":
            _keyring().delete_password(SERVICE, key)
        elif b == "macos-keychain":
            _run(["security", "delete-generic-password", "-a", key, "-s", SERVICE])
        elif b == "secret-service":
            _run(["secret-tool", "clear", "service", SERVICE, "account", key])
        elif b == "dpapi":
            _dpapi_path(key).unlink(missing_ok=True)
    except Exception:
        pass
