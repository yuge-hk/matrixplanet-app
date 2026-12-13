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
import math
import uuid
import os
import re
import sys
import time
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta
from pathlib import Path
from typing import Dict, List, Optional, Type

from PIL import Image, ImageDraw, ImageFont, ImageOps

from .feeds import moon as moon_feed
from .feeds import nowplaying as np_feed
from .feeds import sysinfo
from .feeds import weather as weather_feed
from .quotes.service import get_service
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


def human_bytes(n: float) -> str:
    for unit in ("B", "KB", "MB", "GB"):
        if abs(n) < 1024 or unit == "GB":
            return f"{n:.0f} {unit}" if unit in ("B", "KB") else f"{n:.1f} {unit}"
        n /= 1024
    return f"{n:.1f} GB"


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
    settings: Dict = field(default_factory=dict)
    syncing: bool = False


class Scene:
    key = ""
    title = ""
    interval = 5.0          # seconds between redraws while visible
    wants_todo = False      # worker should keep Todoist data fresh
    settings: List[Dict] = []   # user-editable fields, see settings dialog

    def render(self, ctx: SceneContext) -> Image.Image:  # pragma: no cover
        raise NotImplementedError


_REGISTRY: Dict[str, Scene] = {}
_ORDER: List[str] = []
_SETTINGS: Dict[str, Dict] = {}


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


def scene_defaults(scene: Scene) -> Dict:
    return {f["key"]: f.get("default") for f in scene.settings}


def get_settings(key: str) -> Dict:
    scene = _REGISTRY.get(key)
    base = scene_defaults(scene) if scene else {}
    base.update(_SETTINGS.get(key, {}))
    return base


def set_settings(key: str, values: Dict) -> None:
    _SETTINGS[key] = dict(values)


def make_entry(key: str, seconds: int = 30, settings: Dict = None,
               legacy: Dict = None) -> Dict:
    scene = get(key)
    base = scene_defaults(scene)
    baseline = dict(legacy or {})
    for f in scene.settings:
        if f.get("secret"):
            baseline.pop(f["key"], None)
    base.update(baseline)
    base.update(settings or {})
    return {"id": uuid.uuid4().hex[:8], "scene": scene.key,
            "seconds": max(3, int(seconds)), "settings": base}


def normalize_entry(entry: Dict, legacy: Dict = None) -> Dict:
    if not isinstance(entry, dict) or not entry.get("scene"):
        return make_entry("todo", 30)
    scene = get(entry["scene"])
    base = scene_defaults(scene)
    if legacy:
        base.update({k: v for k, v in legacy.items() if k in base})
    base.update(entry.get("settings") or {})
    for f in scene.settings:
        if f.get("secret"):
            base.pop(f["key"], None)
    entry["id"] = entry.get("id") or uuid.uuid4().hex[:8]
    entry["scene"] = scene.key
    entry["seconds"] = max(3, int(entry.get("seconds", 30)))
    entry["settings"] = base
    return entry


def display_titles(entries: List[Dict]) -> List[str]:
    counts: Dict[str, int] = {}
    for e in entries:
        counts[e["scene"]] = counts.get(e["scene"], 0) + 1
    seen: Dict[str, int] = {}
    out = []
    for e in entries:
        title = get(e["scene"]).title
        if counts[e["scene"]] > 1:
            seen[e["scene"]] = seen.get(e["scene"], 0) + 1
            title = f"{title} {seen[e['scene']]}"
        out.append(title)
    return out


def public_settings(key: str) -> Dict:
    """Settings safe to persist (secret fields stay in the keychain)."""
    scene = _REGISTRY.get(key)
    secret = {f["key"] for f in scene.settings if f.get("secret")} if scene else set()
    return {k: v for k, v in get_settings(key).items() if k not in secret}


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
                now: Optional[datetime] = None, syncing: bool = False) -> Image.Image:
    now = now or datetime.now()
    img = canvas()
    d = ImageDraw.Draw(img)
    header(d, "TODAY", f"{now.month}/{now.day} · {len(tasks)} 项")

    if syncing and not tasks and not error:
        d.text((24, 118), "正在同步 Todoist…", font=font(26), fill=MUTED)
        d.text((24, 160), "首次加载可能需要几秒", font=font(16), fill=DIM)
        footer(d, "Todoist", "同步中")
        return img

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
    settings = [
        {"key": "token", "label": "API Token", "type": "password", "secret": True,
         "default": "", "help": "Todoist → 设置 → 集成 → 开发者"},
        {"key": "refresh", "label": "刷新间隔", "type": "int", "default": 60,
         "min": 10, "max": 3600, "suffix": "秒"},
    ]

    def render(self, ctx: SceneContext) -> Image.Image:
        return render_todo(ctx.tasks, ctx.synced, ctx.todo_error, ctx.now, ctx.syncing)


@register
class ClockScene(Scene):
    key = "clock"
    title = "时钟"
    interval = 1.0

    def render(self, ctx: SceneContext) -> Image.Image:
        return render_clock(ctx.now)


def _mix(c, f):
    return tuple(int(v * f) for v in c)


def _sparkline(d, box, values, color, fill=True):
    x0, y0, x1, y1 = box
    if len(values) < 2:
        d.line([x0, (y0 + y1) // 2, x1, (y0 + y1) // 2], fill=(40, 43, 54))
        return
    lo, hi = min(values), max(values)
    span = max(1e-9, hi - lo)
    pts = [(x0 + (x1 - x0) * i / (len(values) - 1),
            y1 - (y1 - y0) * (v - lo) / span) for i, v in enumerate(values)]
    if fill:
        d.polygon(pts + [(x1, y1), (x0, y1)], fill=_mix(color, 0.18))
    for i in range(len(pts) - 1):
        d.line([pts[i], pts[i + 1]], fill=color, width=2)
    d.ellipse([pts[-1][0] - 3, pts[-1][1] - 3, pts[-1][0] + 3, pts[-1][1] + 3], fill=color)


@register
class StockScene(Scene):
    key = "stock"
    title = "行情"
    interval = 1.0
    settings = [
        {"key": "layout", "label": "样式", "type": "choice", "default": "list",
         "choices": [["list", "列表"], ["focus", "聚焦"], ["cards", "卡片"],
                     ["table", "表格"], ["indices", "指数"], ["spark", "列表+走势"]]},
        {"key": "rows", "label": "行数", "type": "int", "default": 4,
         "min": 4, "max": 6, "suffix": "行"},
        {"key": "colors", "label": "颜色", "type": "choice", "default": "red_up",
         "choices": [["red_up", "红涨绿跌"], ["green_up", "绿涨红跌"], ["mono", "单色"]]},
        {"key": "chart", "label": "列表底部走势", "type": "bool", "default": True},
        {"key": "watchlist", "label": "自选代码", "type": "text",
         "default": "sh600519, hk00700, usAAPL, crypto:BTC",
         "help": "A股 sh600519 / 港股 hk00700 / 美股 usAAPL / 加密 crypto:BTC"},
        {"key": "indices", "label": "指数列表", "type": "text",
         "default": "sh000001, sz399001, sz399006, hkHSI, usIXIC, crypto:BTC",
         "help": "仅“指数”样式使用"},
        {"key": "proxy", "label": "Binance 代理", "type": "text", "default": "",
         "help": "如 http://127.0.0.1:7890 或 socks5://127.0.0.1:1080"},
        {"key": "refresh", "label": "行情刷新", "type": "int", "default": 15,
         "min": 5, "max": 300, "suffix": "秒"},
        {"key": "page_seconds", "label": "翻页间隔", "type": "int", "default": 8,
         "min": 3, "max": 60, "suffix": "秒"},
    ]

    def _service(self, proxy: str, ttl: int):
        return get_service(proxy, ttl)

    @staticmethod
    def _symbols(text) -> list:
        return [x for x in re.split(r"[,，\s]+", str(text or "")) if x]

    @staticmethod
    def _colors(st):
        mode = st.get("colors", "red_up")
        if mode == "green_up":
            return GREEN, RED
        if mode == "mono":
            return FG, FG
        return RED, GREEN

    def render(self, ctx: SceneContext) -> Image.Image:
        st = ctx.settings
        layout = st.get("layout", "list")
        colors = self._colors(st)
        proxy = str(st.get("proxy", "")).strip()
        ttl = max(5, int(st.get("refresh", 15)))
        page_secs = max(3, int(st.get("page_seconds", 8)))
        rows_n = max(4, min(6, int(st.get("rows", 4))))

        watch = self._symbols(st.get("indices" if layout == "indices" else "watchlist"))
        size = 6 if layout == "indices" else (1 if layout == "focus" else
                                             (4 if layout in ("cards", "spark") else rows_n))

        img = canvas()
        d = ImageDraw.Draw(img)
        page = int(time.time() / page_secs)
        quotes, pages, errors = [], 1, []
        svc = self._service(proxy, ttl)
        if watch:
            try:
                quotes, pages, errors = svc.page(watch, page, size)
            except Exception as exc:
                errors = [str(exc)]

        header(d, "MARKET", f"{page % pages + 1}/{pages}")

        if not watch:
            d.text((24, 116), "还没有自选", font=font(26), fill=MUTED)
            d.text((24, 156), "右键 → 画面设置，填入代码", font=font(18), fill=DIM)
        elif not quotes:
            d.text((24, 116), "行情加载中…" if not errors else "行情获取失败",
                   font=font(24), fill=MUTED if not errors else RED)
            if errors:
                d.text((24, 154), ellipsize(d, errors[0], W - 48, font(15)),
                       font=font(15), fill=DIM)
        elif layout == "focus":
            self._render_focus(d, quotes[0], colors, svc)
        elif layout == "cards":
            self._render_cards(d, quotes, colors)
        elif layout == "table":
            self._render_table(d, quotes, colors)
        elif layout == "indices":
            self._render_indices(d, quotes, colors)
        elif layout == "spark":
            self._render_spark(d, quotes, colors, svc)
        else:
            self._render_list(d, quotes, colors, bool(st.get("chart", True)), svc)

        foot = "延时行情 · 仅供参考"
        if errors:
            foot = "部分数据失败 · " + errors[0][:18]
        footer(d, foot, f"{len(watch)} 个 · {ttl}s")
        return img

    # -- layouts -------------------------------------------------------
    def _row(self, d, q, y, up, down, spark=None):
        color = up if q.pct >= 0 else down
        d.text((16, y), ellipsize(d, q.name, 200, font(20)), font=font(20), fill=FG)
        d.text((16, y + 24), q.symbol.replace("crypto:", ""), font=font(12), fill=DIM)
        if spark:
            _sparkline(d, (150, y + 6, 300, y + 30), spark, color)
        price = f"{q.price:,.2f}"
        d.text((464 - d.textlength(price, font=font(21)), y), price, font=font(21), fill=FG)
        pct = f"{q.pct:+.2f}%"
        d.text((464 - d.textlength(pct, font=font(14)), y + 25), pct, font=font(14), fill=color)

    def _render_list(self, d, quotes, colors, chart, svc):
        up, down = colors
        n = len(quotes)
        row_h = 38 if (chart and n <= 4) else 46
        y = 58
        for q in quotes:
            color = up if q.pct >= 0 else down
            d.text((16, y), ellipsize(d, q.name, 210, font(19)), font=font(19), fill=FG)
            d.text((16, y + 22), q.symbol.replace("crypto:", ""), font=font(12), fill=DIM)
            price = f"{q.price:,.2f}"
            d.text((464 - d.textlength(price, font=font(20)), y), price, font=font(20), fill=FG)
            pct = f"{q.pct:+.2f}%"
            d.text((464 - d.textlength(pct, font=font(14)), y + 24), pct, font=font(14), fill=color)
            y += row_h

        if chart and quotes and y + 44 < H - 34:
            q = quotes[0]
            color = up if q.pct >= 0 else down
            box = (16, y + 6, 464, H - 44)
            _sparkline(d, box, svc.spark(q.symbol), color)
            d.text((20, box[1]), f"{q.name} 日内", font=font(13), fill=DIM)

    def _render_focus(self, d, q, colors, svc):
        up, down = colors
        color = up if q.pct >= 0 else down
        d.text((16, 50), ellipsize(d, q.name, 300, font(26)), font=font(26), fill=FG)
        d.text((16, 84), q.symbol.replace("crypto:", ""), font=font(15), fill=DIM)
        price = f"{q.price:,.2f}"
        d.text((14, 104), price, font=font(66), fill=FG)
        arrow = "▲" if q.pct >= 0 else "▼"
        d.text((18, 180), f"{arrow} {q.change:+.2f}   {q.pct:+.2f}%", font=font(24), fill=color)
        vals = svc.spark(q.symbol)
        _sparkline(d, (16, 224, 464, 278), vals, color)

    def _render_cards(self, d, quotes, colors):
        up, down = colors
        w, h = 220, 104
        spots = [(16, 54), (244, 54), (16, 168), (244, 168)]
        for q, (x, y) in zip(quotes, spots):
            color = up if q.pct >= 0 else down
            d.rounded_rectangle([x, y, x + w, y + h], radius=10, fill=(18, 20, 28),
                                outline=(32, 35, 46))
            d.rounded_rectangle([x, y, x + 5, y + h], radius=2, fill=color)
            d.text((x + 16, y + 12), ellipsize(d, q.name, w - 32, font(17)), font=font(17), fill=FG)
            d.text((x + 16, y + 36), q.symbol.replace("crypto:", ""), font=font(11), fill=DIM)
            price = f"{q.price:,.2f}"
            d.text((x + 16, y + 56), price, font=font(23), fill=FG)
            pct = f"{q.pct:+.2f}%"
            tw = d.textlength(pct, font=font(15))
            d.text((x + w - 14 - tw, y + 78), pct, font=font(15), fill=color)

    def _render_table(self, d, quotes, colors):
        up, down = colors
        x_price, x_pct = 356, 464
        d.text((16, 44), "代码", font=font(12), fill=DIM)
        d.text((96, 44), "名称", font=font(12), fill=DIM)
        d.text((x_price - d.textlength("现价", font=font(12)), 44), "现价",
               font=font(12), fill=DIM)
        d.text((x_pct - d.textlength("涨跌", font=font(12)), 44), "涨跌",
               font=font(12), fill=DIM)
        n = len(quotes)
        row_h = min(44, (H - 34 - 66) // max(1, n))
        y = 66
        for q in quotes:
            color = up if q.pct >= 0 else down
            d.text((16, y), q.symbol.replace("crypto:", ""), font=font(13), fill=MUTED)
            d.text((96, y), ellipsize(d, q.name, 200, font(16)), font=font(16), fill=FG)
            price = f"{q.price:,.2f}"
            d.text((x_price - d.textlength(price, font=font(17)), y), price,
                   font=font(17), fill=FG)
            pct = f"{q.pct:+.2f}%"
            d.text((x_pct - d.textlength(pct, font=font(15)), y), pct,
                   font=font(15), fill=color)
            y += row_h

    def _render_indices(self, d, quotes, colors):
        up, down = colors
        spots = [(16, 54), (244, 54), (16, 132), (244, 132), (16, 210), (244, 210)]
        for q, (x, y) in zip(quotes, spots):
            color = up if q.pct >= 0 else down
            d.text((x, y), ellipsize(d, q.name, 200, font(16)), font=font(16), fill=MUTED)
            d.text((x, y + 22), f"{q.price:,.2f}", font=font(26), fill=FG)
            d.text((x, y + 54), f"{q.pct:+.2f}%", font=font(15), fill=color)

    def _render_spark(self, d, quotes, colors, svc):
        up, down = colors
        y = 56
        for q in quotes:
            self._row(d, q, y, up, down, spark=svc.spark(q.symbol))
            y += 52


# ---------------------------------------------------------------------------
# help
# ---------------------------------------------------------------------------
def _wrap(d, text, f, width):
    lines, line = [], ""
    for ch in text:
        if d.textlength(line + ch, font=f) > width:
            lines.append(line)
            line = ch
        else:
            line += ch
    if line:
        lines.append(line)
    return lines[:2]


def _draw_moon(d, cx, cy, r, age):
    f = age / moon_feed.SYNODIC
    cos_p = math.cos(2 * math.pi * f)
    lit, dark = (236, 233, 218), (24, 26, 34)
    d.ellipse([cx - r, cy - r, cx + r, cy + r], fill=dark, outline=(60, 62, 74))
    for yy in range(-r, r):
        half = math.sqrt(max(0, r * r - yy * yy))
        xt = cos_p * half
        if f < 0.5:
            d.line([cx + xt, cy + yy, cx + half, cy + yy], fill=lit)
        else:
            d.line([cx - half, cy + yy, cx - xt, cy + yy], fill=lit)


def _events(text, today=None):
    today = today or date.today()
    out = []
    for chunk in re.split(r"[;\n]+", str(text or "")):
        parts = [p.strip() for p in chunk.split(",") if p.strip()]
        if len(parts) < 2:
            continue
        name, when = parts[0], parts[1]
        repeat = len(parts) > 2 and parts[2] in ("每年", "repeat", "y", "Y")
        try:
            if re.fullmatch(r"\d{4}-\d{2}-\d{2}", when):
                target = date.fromisoformat(when)
                if target < today:
                    if not repeat:
                        continue
                    target = target.replace(year=today.year + 1)
            elif re.fullmatch(r"\d{1,2}-\d{1,2}", when):
                m, dd = (int(x) for x in when.split("-"))
                target = date(today.year, m, dd)
                if target < today:
                    target = date(today.year + 1, m, dd)
            else:
                continue
        except ValueError:
            continue
        out.append((name, target, (target - today).days))
    return sorted(out, key=lambda x: x[2])


@register
class WeatherScene(Scene):
    key = "weather"
    title = "天气"
    interval = 60.0
    settings = [
        {"key": "city", "label": "城市", "type": "text", "default": "杭州",
         "help": "支持城市名或中国天气网代码，如 杭州 / 101210101"},
    ]

    def render(self, ctx: SceneContext) -> Image.Image:
        city = str(ctx.settings.get("city", "杭州"))
        img = canvas()
        d = ImageDraw.Draw(img)
        header(d, "WEATHER", "")
        try:
            w = weather_feed.fetch(city)
        except Exception as exc:
            d.text((24, 118), "天气获取失败", font=font(26), fill=RED)
            d.text((24, 158), ellipsize(d, str(exc), W - 48, font(15)), font=font(15), fill=DIM)
            footer(d, city, "中国天气网")
            return img

        d.text((14, 44), f"{w.temp}°", font=font(104), fill=FG)
        d.text((196, 62), w.text, font=font(30), fill=FG)
        d.text((196, 106), f"{w.high}° / {w.low}°", font=font(22), fill=MUTED)
        d.text((16, 168), f"湿度 {w.humidity}   {w.aqi}   {w.wind}", font=font(17), fill=MUTED)

        x = 16
        for day in w.days[:3]:
            d.text((x, 210), day.week, font=font(14), fill=DIM)
            d.text((x, 230), ellipsize(d, day.text, 150, font(17)), font=font(17), fill=FG)
            d.text((x, 252), f"{day.high}° / {day.low}°", font=font(14), fill=MUTED)
            x += 160

        footer(d, f"{w.city} · {w.updated}", "中国天气网")
        return img


@register
class CountdownScene(Scene):
    key = "countdown"
    title = "倒计时"
    interval = 3600.0
    settings = [
        {"key": "events", "label": "事件", "type": "text",
         "default": "春节,2027-02-17; 生日,09-14,每年",
         "help": "名称,日期[,每年]；多条用分号分隔，日期可写 2027-02-17 或 09-14"},
    ]

    def render(self, ctx: SceneContext) -> Image.Image:
        img = canvas()
        d = ImageDraw.Draw(img)
        today = date.today()
        header(d, "COUNTDOWN", today.strftime("%m/%d"))
        items = _events(ctx.settings.get("events", ""), today)

        if not items:
            d.text((24, 116), "还没有事件", font=font(26), fill=MUTED)
            d.text((24, 156), "右键 → 画面设置，填入日期", font=font(17), fill=DIM)
            footer(d, "倒计时", "本地计算")
            return img

        name, target, days = items[0]
        d.text((20, 58), f"距离 {name}", font=font(24), fill=MUTED)
        d.text((16, 84), str(days), font=font(120), fill=FG)
        dw = d.textlength(str(days), font=font(120))
        d.text((24 + dw, 168), "天", font=font(26), fill=MUTED)
        d.text((20, 220), f"{target:%Y-%m-%d} · 星期{'一二三四五六日'[target.weekday()]}",
               font=font(18), fill=MUTED)

        y = 100
        for nm, tg, dd in items[1:3]:
            d.text((300, y), nm, font=font(16), fill=DIM)
            val = f"{dd} 天"
            d.text((464 - d.textlength(val, font=font(18)), y), val, font=font(18), fill=FG)
            y += 34

        footer(d, "倒计时", "每年重复支持")
        return img


@register
class StatsScene(Scene):
    key = "stats"
    title = "系统监控"
    interval = 1.0
    settings = [
        {"key": "refresh", "label": "采样间隔", "type": "int", "default": 2,
         "min": 1, "max": 10, "suffix": "秒"},
        {"key": "disk", "label": "显示磁盘", "type": "bool", "default": True},
    ]

    def __init__(self) -> None:
        self.info = sysinfo.SysInfo()

    def render(self, ctx: SceneContext) -> Image.Image:
        st = ctx.settings
        s = self.info.sample()
        img = canvas()
        d = ImageDraw.Draw(img)
        header(d, "SYSTEM", "uptime " + s["uptime"])

        rows = [("CPU", s["cpu"]), ("MEMORY", s["mem"])]
        if st.get("disk", True):
            rows.append(("DISK", s["disk"]))
        y = 44
        for label, value in rows:
            d.text((16, y), label, font=font(15), fill=MUTED)
            val = f"{value:.0f}%"
            d.text((464 - d.textlength(val, font=font(30)), y - 8), val, font=font(30), fill=FG)
            color = GREEN if value < 60 else YELLOW if value < 85 else RED
            d.rounded_rectangle([16, y + 38, 464, y + 46], radius=4, fill=(30, 32, 40))
            w = max(8, int(448 * min(1, value / 100)))
            d.rounded_rectangle([16, y + 38, 16 + w, y + 46], radius=4, fill=color)
            y += 58

        d.text((16, 226), f"↓ {human_bytes(s['down'])}/s", font=font(26), fill=GREEN)
        d.text((252, 226), f"↑ {human_bytes(s['up'])}/s", font=font(26), fill=BLUE)
        osname = "macOS" if sys.platform == "darwin" else ("Windows" if os.name == "nt" else "Linux")
        footer(d, f"{osname} · {s['cores']} cores", "1s")
        return img


@register
class MoonScene(Scene):
    key = "moon"
    title = "月相 · 日出日落"
    interval = 600.0
    settings = [
        {"key": "city", "label": "城市", "type": "text", "default": "杭州",
         "help": "用于经纬度；也可直接填 30.29,120.16"},
    ]

    def render(self, ctx: SceneContext) -> Image.Image:
        img = canvas()
        d = ImageDraw.Draw(img)
        now = datetime.now()
        header(d, "MOON", now.strftime("%Y/%m/%d"))
        age, illum, name, waxing = moon_feed.phase(now)
        _draw_moon(d, 92, 190, 74, age)

        d.text((196, 54), name, font=font(30), fill=FG)
        d.text((196, 98), f"{illum * 100:.0f}% 被照亮", font=font(20), fill=MUTED)
        d.text((196, 128), f"月龄 {age:.1f} 天", font=font(17), fill=DIM)

        city = str(ctx.settings.get("city", "杭州"))
        try:
            if re.fullmatch(r"\s*-?\d+(\.\d+)?\s*,\s*-?\d+(\.\d+)?\s*", city):
                lat, lon = (float(x) for x in city.split(","))
            else:
                lat, lon = moon_feed.geocode(city)
        except Exception:
            lat, lon = 30.29, 120.16
        rise, sett = moon_feed.sun_times(now.date(), lat, lon)

        d.line([196, 164, 464, 164], fill=(40, 42, 50))
        d.text((196, 178), f"日出  {rise}", font=font(19), fill=YELLOW)
        d.text((196, 206), f"日落  {sett}", font=font(19), fill=BLUE)
        try:
            h1, m1 = (int(x) for x in rise.split(":"))
            h2, m2 = (int(x) for x in sett.split(":"))
            mins = (h2 * 60 + m2) - (h1 * 60 + m1)
            d.text((196, 238), f"白天 {mins // 60}h{mins % 60:02d}m", font=font(16), fill=DIM)
        except ValueError:
            pass
        footer(d, city, "本地计算")
        return img


_art_cache = {}


@register
class NowPlayingScene(Scene):
    key = "nowplaying"
    title = "正在播放"
    interval = 1.0
    settings = []

    def render(self, ctx: SceneContext) -> Image.Image:
        img = canvas()
        d = ImageDraw.Draw(img)
        header(d, "NOW PLAYING", "")
        np = np_feed.now_playing()
        if not np:
            d.text((24, 120), "未在播放", font=font(30), fill=MUTED)
            d.text((24, 164), "在 Music / Spotify 里播放后显示", font=font(17), fill=DIM)
            footer(d, "macOS · AppleScript", "")
            return img

        d.text((16, 12), "NOW PLAYING", font=font(22), fill=FG)
        appw = d.textlength(np.app, font=font(16))
        d.text((464 - appw, 18), np.app, font=font(16), fill=MUTED)

        if np.art and os.path.exists(np.art):
            try:
                art = _art_cache.get(np.art)
                if art is None:
                    art = ImageOps.fit(Image.open(np.art).convert("RGB"), (180, 180),
                                       Image.LANCZOS)
                    _art_cache[np.art] = art
                img.paste(art, (16, 54))
                d.rectangle([16, 54, 195, 233], outline=(40, 42, 50))
            except Exception:
                pass

        lines = _wrap(d, np.title, font(25), 248)
        y = 56
        for line in lines:
            d.text((212, y), line, font=font(25), fill=FG)
            y += 32
        d.text((212, y + 4), ellipsize(d, np.artist, 240, font(18)), font=font(18), fill=MUTED)
        d.text((212, y + 30), ellipsize(d, np.album, 240, font(14)), font=font(14), fill=DIM)

        if np.state == "paused":
            d.text((212, y + 58), "已暂停", font=font(16), fill=YELLOW)

        dur = max(1, np.duration)
        pct = max(0, min(1, np.position / dur))
        d.rounded_rectangle([212, 232, 464, 238], radius=3, fill=(34, 36, 46))
        d.rounded_rectangle([212, 232, 212 + int(252 * pct), 238], radius=3, fill=ACCENT)
        d.text((212, 246), f"{int(np.position) // 60}:{int(np.position) % 60:02d}", font=font(13), fill=DIM)
        t = f"{int(np.duration) // 60}:{int(np.duration) % 60:02d}"
        d.text((464 - d.textlength(t, font=font(13)), 246), t, font=font(13), fill=DIM)
        state_cn = {"playing": "播放中", "paused": "已暂停", "stopped": "已停止"}.get(np.state, np.state)
        footer(d, "macOS · AppleScript", state_cn)
        return img
