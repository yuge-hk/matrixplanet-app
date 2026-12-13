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
import re
import sys
import time
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Dict, List, Optional, Type

from PIL import Image, ImageDraw, ImageFont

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
