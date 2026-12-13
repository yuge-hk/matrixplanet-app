"""Persistent settings."""
from __future__ import annotations

import json
import os
import sys
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Dict, List


def config_dir() -> Path:
    if sys.platform == "darwin":
        base = Path.home() / "Library" / "Application Support" / "matrixplanet"
    elif os.name == "nt":
        base = Path(os.environ.get("APPDATA", Path.home())) / "matrixplanet"
    else:
        base = Path(os.environ.get("XDG_CONFIG_HOME", Path.home() / ".config")) / "matrixplanet"
    base.mkdir(parents=True, exist_ok=True)
    return base


def config_path() -> Path:
    return config_dir() / "config.json"


def scenes_dir() -> Path:
    """Drop your own scene modules here."""
    path = config_dir() / "scenes"
    path.mkdir(parents=True, exist_ok=True)
    return path


def default_playlist() -> List[Dict]:
    return [{"scene": "todo", "seconds": 30}, {"scene": "clock", "seconds": 10}]


@dataclass
class Config:
    rotation: bool = True
    playlist: List[Dict] = field(default_factory=default_playlist)
    brightness: int = 80
    todo_refresh: int = 60       # seconds between Todoist refetches
    token: str = ""              # Todoist token fallback when no keychain
    scene_settings: Dict[str, Dict] = field(default_factory=dict)
    paused: bool = False
    onboarded: bool = False
    transition: str = "grid"
    transition_speed: float = 1.0

    @classmethod
    def load(cls) -> "Config":
        path = config_path()
        cfg = cls()
        if path.exists():
            try:
                data = json.loads(path.read_text("utf-8"))
                known = {k: v for k, v in data.items() if k in cls.__dataclass_fields__}
                cfg = cls(**known)
                if not data.get("playlist") and data.get("scene"):
                    cfg.playlist = [{"scene": data["scene"], "seconds": 30}]
            except Exception:
                pass
        cfg.playlist = [p for p in cfg.playlist if isinstance(p, dict) and p.get("scene")] \
            or default_playlist()
        from . import scenes as scene_mod
        legacy = cfg.scene_settings or {}
        cfg.playlist = [scene_mod.normalize_entry(dict(p), legacy.get(p.get("scene")))
                        for p in cfg.playlist]
        return cfg

    def save(self) -> None:
        path = config_path()
        path.write_text(json.dumps(asdict(self), ensure_ascii=False, indent=2), "utf-8")
        try:
            path.chmod(0o600)
        except OSError:
            pass
