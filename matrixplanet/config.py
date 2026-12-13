"""Persistent settings."""
from __future__ import annotations

import json
import os
import sys
from dataclasses import asdict, dataclass, field
from pathlib import Path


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


@dataclass
class Config:
    scene: str = "todo"          # todo | clock
    brightness: int = 80
    todo_refresh: int = 60       # seconds between Todoist refetches
    token: str = ""              # Todoist API token
    paused: bool = False

    @classmethod
    def load(cls) -> "Config":
        path = config_path()
        if path.exists():
            try:
                data = json.loads(path.read_text("utf-8"))
                return cls(**{k: v for k, v in data.items() if k in cls.__dataclass_fields__})
            except Exception:
                pass
        return cls()

    def save(self) -> None:
        path = config_path()
        path.write_text(json.dumps(asdict(self), ensure_ascii=False, indent=2), "utf-8")
        try:
            path.chmod(0o600)
        except OSError:
            pass
