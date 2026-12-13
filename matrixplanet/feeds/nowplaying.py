"""Now Playing for macOS (Music / Spotify via AppleScript)."""
from __future__ import annotations

import hashlib
import os
import subprocess
import sys
import tempfile
import urllib.request
from dataclasses import dataclass
from typing import Optional


@dataclass
class NowPlaying:
    app: str
    title: str
    artist: str
    album: str
    state: str
    position: float
    duration: float
    art: Optional[str] = None


def _osa(script: str, timeout: float = 2.0) -> str:
    try:
        r = subprocess.run(["osascript", "-e", script], capture_output=True, text=True,
                           timeout=timeout)
        return r.stdout.strip() if r.returncode == 0 else ""
    except Exception:
        return ""


def _running(app: str) -> bool:
    try:
        return subprocess.run(["pgrep", "-x", app], capture_output=True).returncode == 0
    except Exception:
        return False


def _music() -> Optional[NowPlaying]:
    if not _running("Music"):
        return None
    meta = _osa('tell application "Music" to if it is running then get {name, artist, album, '
                'duration} of current track')
    if not meta:
        return None
    parts = meta.split(", ")
    if len(parts) < 4:
        return None
    state = _osa('tell application "Music" to get player state') or "stopped"
    pos = _osa('tell application "Music" to get player position') or "0"
    title, artist, album = parts[0], parts[1], parts[2]
    try:
        duration = float(parts[3])
    except ValueError:
        duration = 0.0
    try:
        position = float(str(pos).replace(",", "."))
    except ValueError:
        position = 0.0
    return NowPlaying("Music", title, artist, album, state, position, duration,
                      _music_art(title, artist))


def _music_art(title: str, artist: str) -> Optional[str]:
    key = hashlib.md5(f"{title}|{artist}".encode()).hexdigest()[:10]
    path = os.path.join(tempfile.gettempdir(), f"mp_art_{key}.png")
    if os.path.exists(path):
        return path
    script = f'''tell application "Music"
if it is running then
  try
    set d to data of artwork 1 of current track
    set f to open for access POSIX file "{path}" with write permission
    set eof f to 0
    write d to f
    close access f
    return "ok"
  on error
    return "no"
  end try
end if
end tell'''
    return path if _osa(script, timeout=3.0) == "ok" else None


def _spotify() -> Optional[NowPlaying]:
    if not _running("Spotify"):
        return None
    meta = _osa('tell application "Spotify" to if it is running then get {name, artist, album, '
                'duration} of current track')
    if not meta:
        return None
    parts = meta.split(", ")
    if len(parts) < 4:
        return None
    state = _osa('tell application "Spotify" to get player state') or "stopped"
    pos = _osa('tell application "Spotify" to get player position') or "0"
    try:
        duration = float(parts[3]) / 1000.0
    except ValueError:
        duration = 0.0
    try:
        position = float(str(pos).replace(",", "."))
    except ValueError:
        position = 0.0
    art = _osa('tell application "Spotify" to get artwork url of current track')
    return NowPlaying("Spotify", parts[0], parts[1], parts[2], state, position, duration,
                      _download(art) if art.startswith("http") else None)


def _download(url: str) -> Optional[str]:
    key = hashlib.md5(url.encode()).hexdigest()[:10]
    path = os.path.join(tempfile.gettempdir(), f"mp_art_{key}.jpg")
    if os.path.exists(path):
        return path
    try:
        urllib.request.urlretrieve(url, path)
        return path
    except Exception:
        return None


def now_playing() -> Optional[NowPlaying]:
    if sys.platform != "darwin":
        return None
    return _spotify() or _music()
