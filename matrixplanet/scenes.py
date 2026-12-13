"""Frame rendering + scene plugin registry.

A scene is a small class:

    from matrixplanet.scenes import Scene, register

    @register
    class Weather(Scene):
        key = "weather"
        title = "天气"
        interval = 60          # redraw cadence, seconds
        def render(self, ctx):
            return my_480x320_image

Drop a file like that into ``<config>/scenes/*.py`` and it shows up in the
settings window automatically.
"""
from __future__ import annotations

import importlib.util
import sys
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Dict, List, Optional, Type

from PIL import Image, ImageDraw, ImageFont

from .todoist import Task

W, H = 480, 320
BG = (8, 10, 16)
FG = (255, 255, 255)
MUTED = (150, 150, 160)
DIM = (90, 90, 100)
ACCENT = (228, 67, 50)
GREEN = (120, 255, 170)
RED = (255, 90, 90)
YELLOW = (255, 200, 60)
BLUE = (90, 170, 255)
PRIO = {1: RED, 2: YELLOW, 3: BLUE, 4: (110, 110, 120)}

_FONT = "/Library/Fonts/Arial Unicode.ttf"
if not Path(_FONT).exists():
    _FONT = "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"
_cache = {}


def font(size: int):
    if size not in _cache:
        try:
            _cache[size] = ImageFont.truetype(_FONT, size)
        except OSError:
            _cache[size] = ImageFont.load_default()
    return _cache[size]


def canvas() -> Image.Image:
    return Image.new("RGB", (W, H), BG)


def dim(img: Image.Image, percent: int) -> Image.Image:
    """Software brightness: scale RGB values (the panel ignores DIM0)."""
    pct = max(0, min(100, int(percent)))
    if pct >= 100:
        return img
    f = pct / 100.0
    lut = [int(i * f) for i in range(256)] * 3
    return img.point(lut)


def header(d: ImageDraw.ImageDraw, title: str, right: str) -> None:
    d.rectangle([0, 0, W - 1, 4], fill=ACCENT)
    d.text((16, 12), title, font=font(22), fill=FG)
    if right:
        tw = d.textlength(right, font=font(16))
        d.text((W - 16 - tw, 18), right, font=font(16), fill=MUTED)


def footer(d: ImageDraw.ImageDraw, left: str, right: str = "") -> None:
    d.line([16, H - 34, W - 16, H - 34], fill=(40, 40, 48))
    d.text((16, H - 26), left, font=font(15), fill=DIM)
    if right:
        tw = d.textlength(right, font=font(15))
        d.text((W - 16 - tw, H - 26), right, font=font(15), fill=DIM)


def ellipsize(d: ImageDraw.ImageDraw, text: str, max_w: float, f) -> str:
    if d.textlength(text, font=f) <= max_w:
        return text
    while text and d.textlength(text + "…", font=f) > max_w:
        text = text[:-1]
    return text + "…"


# ---------------------------------------------------------------------------
# scene contract
# ---------------------------------------------------------------------------
@dataclass
class SceneContext:
    now: datetime
    tasks: List[Task] = field(default_factory=list)
    synced: str = ""
    todo_error: str = ""


class Scene:
    key = ""
    title = ""
    interval = 5.0          # seconds between redraws while visible
    wants_todo = False      # worker should keep Todoist data fresh

    def render(self, ctx: SceneContext) -> Image.Image:  # pragma: no cover
        raise NotImplementedError


_REGISTRY: Dict[str, Scene] = {}
_ORDER: List[str] = []


def register(cls: Type[Scene]) -> Type[Scene]:
    inst = cls()
    if not inst.key:
        raise ValueError(f"{cls.__name__} 缺少 key")
    _REGISTRY[inst.key] = inst
    if inst.key not in _ORDER:
        _ORDER.append(inst.key)
    return cls


def get(key: str) -> Scene:
    return _REGISTRY.get(key) or _REGISTRY[_ORDER[0]]


def all_scenes() -> List[Scene]:
    return [_REGISTRY[k] for k in _ORDER if k in _REGISTRY]


def load_plugins(directory: Path) -> List[str]:
    """Import ``<directory>/*.py``; each module may register scenes."""
    loaded = []
    if not directory.is_dir():
        return loaded
    for path in sorted(directory.glob("*.py")):
        if path.name.startswith("_"):
            continue
        name = f"matrixplanet_plugin_{path.stem}"
        try:
            spec = importlib.util.spec_from_file_location(name, path)
            mod = importlib.util.module_from_spec(spec)
            sys.modules[name] = mod
            spec.loader.exec_module(mod)
            loaded.append(path.stem)
        except Exception as exc:  # a broken plugin must not kill the app
            print(f"[scenes] 插件 {path.name} 加载失败: {exc}")
    return loaded


# ---------------------------------------------------------------------------
# built-in scenes
# ---------------------------------------------------------------------------
def render_todo(tasks: List[Task], synced: str = "", error: str = "",
                now: Optional[datetime] = None) -> Image.Image:
    now = now or datetime.now()
    img = canvas()
    d = ImageDraw.Draw(img)
    header(d, "TODAY", f"{now.month}/{now.day} · {len(tasks)} 项")

    if error:
        d.text((24, 118), "Todoist 连接失败", font=font(28), fill=RED)
        d.text((24, 160), ellipsize(d, error, W - 48, font(18)), font=font(18), fill=MUTED)
        d.text((24, 208), "在设置里检查 Token 或网络", font=font(18), fill=MUTED)
        footer(d, "Todoist", "未同步")
        return img

    if not tasks:
        d.text((150, 120), "今天没有任务", font=font(30), fill=GREEN)
        d.text((172, 168), "✓  All clear", font=font(20), fill=MUTED)
        footer(d, "Todoist", synced)
        return img

    shown = tasks[:5]
    y = 62
    for t in shown:
        color = PRIO.get(t.priority, PRIO[4])
        cx, cy, r = 30, y + 14, 9
        d.ellipse([cx - r, cy - r, cx + r, cy + r], outline=color, width=2)
        meta = " · ".join(x for x in (t.project, t.due) if x)
        mw = d.textlength(meta, font=font(14))
        label = ellipsize(d, t.content, 448 - 60 - mw - 20, font(23))
        d.text((52, y), label, font=font(23), fill=FG)
        d.text((464 - mw, y + 5), meta, font=font(14), fill=MUTED)
        if t is not shown[-1]:
            d.line([16, y + 38, 464, y + 38], fill=(26, 28, 34))
        y += 46

    extra = len(tasks) - len(shown)
    footer(d, f"Todoist · {synced}" if synced else "Todoist",
           f"+{extra} 项" if extra > 0 else "")
    return img


def render_clock(now: Optional[datetime] = None) -> Image.Image:
    now = now or datetime.now()
    img = canvas()
    d = ImageDraw.Draw(img)
    header(d, "CLOCK", now.strftime("%Y/%m/%d"))
    t = now.strftime("%H:%M:%S")
    d.text(((W - d.textlength(t, font=font(108))) / 2, 70), t, font=font(108), fill=FG)
    weekdays = ["星期一", "星期二", "星期三", "星期四", "星期五", "星期六", "星期日"]
    d.text((24, 208), weekdays[now.weekday()], font=font(26), fill=GREEN)
    d.text((24, 246), "MatrixPlanet · 480×320", font=font(19), fill=MUTED)
    footer(d, "USB 2.0 · 12 Mb/s", "mplcd")
    return img


@register
class TodoScene(Scene):
    key = "todo"
    title = "Todoist 待办"
    interval = 5.0
    wants_todo = True

    def render(self, ctx: SceneContext) -> Image.Image:
        return render_todo(ctx.tasks, ctx.synced, ctx.todo_error, ctx.now)


@register
class ClockScene(Scene):
    key = "clock"
    title = "时钟"
    interval = 1.0

    def render(self, ctx: SceneContext) -> Image.Image:
        return render_clock(ctx.now)
