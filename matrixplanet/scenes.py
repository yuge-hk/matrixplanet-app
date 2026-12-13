"""Frame rendering (480x320 landscape, PIL)."""
from __future__ import annotations

from datetime import datetime
from typing import List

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
if not __import__("os").path.exists(_FONT):
    _FONT = "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"
_cache = {}


def font(size: int):
    if size not in _cache:
        try:
            _cache[size] = ImageFont.truetype(_FONT, size)
        except OSError:
            _cache[size] = ImageFont.load_default()
    return _cache[size]


def _canvas() -> Image.Image:
    return Image.new("RGB", (W, H), BG)


def _header(d: ImageDraw.ImageDraw, title: str, right: str) -> None:
    d.rectangle([0, 0, W - 1, 4], fill=ACCENT)
    d.text((16, 12), title, font=font(22), fill=FG)
    if right:
        tw = d.textlength(right, font=font(16))
        d.text((W - 16 - tw, 18), right, font=font(16), fill=MUTED)


def _footer(d: ImageDraw.ImageDraw, left: str, right: str = "") -> None:
    d.line([16, H - 34, W - 16, H - 34], fill=(40, 40, 48))
    d.text((16, H - 26), left, font=font(15), fill=DIM)
    if right:
        tw = d.textlength(right, font=font(15))
        d.text((W - 16 - tw, H - 26), right, font=font(15), fill=DIM)


def _ellipsize(d: ImageDraw.ImageDraw, text: str, max_w: float, f) -> str:
    if d.textlength(text, font=f) <= max_w:
        return text
    while text and d.textlength(text + "…", font=f) > max_w:
        text = text[:-1]
    return text + "…"


def render_todo(tasks: List[Task], synced: str = "", error: str = "",
                now: datetime = None) -> Image.Image:
    now = now or datetime.now()
    img = _canvas()
    d = ImageDraw.Draw(img)
    _header(d, "TODAY", f"{now.month}/{now.day} · {len(tasks)} 项")

    if error:
        d.text((24, 120), "Todoist 连接失败", font=font(28), fill=RED)
        d.text((24, 162), _ellipsize(d, error, W - 48, font(18)), font=font(18), fill=MUTED)
        d.text((24, 210), "在设置里检查 Token 或网络", font=font(18), fill=MUTED)
        _footer(d, "Todoist", "未同步")
        return img

    if not tasks:
        d.text((150, 120), "今天没有任务", font=font(30), fill=GREEN)
        d.text((168, 168), "✓  All clear", font=font(20), fill=MUTED)
        _footer(d, "Todoist", synced)
        return img

    shown = tasks[:5]
    y = 62
    for t in shown:
        color = PRIO.get(t.priority, PRIO[4])
        cx, cy, r = 30, y + 14, 9
        d.ellipse([cx - r, cy - r, cx + r, cy + r], outline=color, width=2)
        meta = " · ".join(x for x in (t.project, t.due) if x)
        mw = d.textlength(meta, font=font(14))
        f = font(23)
        label = _ellipsize(d, t.content, 448 - 60 - mw - 20, f)
        d.text((52, y), label, font=f, fill=FG)
        d.text((464 - mw, y + 5), meta, font=font(14), fill=MUTED)
        if t is not shown[-1]:
            d.line([16, y + 38, 464, y + 38], fill=(26, 28, 34))
        y += 46

    extra = len(tasks) - len(shown)
    left = f"Todoist · {synced}" if synced else "Todoist"
    _footer(d, left, f"+{extra} 项" if extra > 0 else "")
    return img


def render_clock(now: datetime = None) -> Image.Image:
    now = now or datetime.now()
    img = _canvas()
    d = ImageDraw.Draw(img)
    _header(d, "CLOCK", now.strftime("%Y/%m/%d"))
    t = now.strftime("%H:%M:%S")
    d.text(((W - d.textlength(t, font=font(108))) / 2, 70), t, font=font(108), fill=FG)
    weekdays = ["星期一", "星期二", "星期三", "星期四", "星期五", "星期六", "星期日"]
    d.text((24, 208), weekdays[now.weekday()], font=font(26), fill=GREEN)
    d.text((24, 246), "MatrixPlanet · 480×320", font=font(19), fill=MUTED)
    _footer(d, "USB 2.0 · 12 Mb/s", "mplcd")
    return img
