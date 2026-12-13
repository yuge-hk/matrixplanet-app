"""中国天气网数据（通过公开镜像 t.weather.itboy.net），带城市代码表。"""
from __future__ import annotations

import json
import re
import time
import urllib.parse
import urllib.request
from dataclasses import dataclass, field
from pathlib import Path
from typing import Dict, List, Optional

URL = "http://t.weather.itboy.net/api/weather/city/"
ASSET = Path(__file__).parent.parent / "assets" / "cn_cities.json"


class WeatherError(Exception):
    pass


@dataclass
class Day:
    ymd: str
    week: str
    high: int
    low: int
    text: str


@dataclass
class Weather:
    city: str
    temp: int
    text: str
    high: int
    low: int
    humidity: str
    wind: str
    aqi: str
    sunrise: str
    sunset: str
    updated: str
    notice: str = ""
    days: List[Day] = field(default_factory=list)


_cities: Optional[Dict[str, int]] = None
_cache: Dict[str, tuple] = {}
TTL = 600


def cities() -> Dict[str, int]:
    global _cities
    if _cities is None:
        try:
            _cities = json.loads(ASSET.read_text("utf-8"))
        except Exception:
            _cities = {}
    return _cities


def resolve_city(text: str) -> tuple:
    """City name or numeric code -> (code, display name)."""
    text = (text or "").strip()
    if text.isdigit():
        return text, text
    table = cities()
    for name in (text, text + "市", text.rstrip("市")):
        if name in table:
            return str(table[name]), name
    # substring match, prefer the shortest name
    hits = [(n, c) for n, c in table.items() if text and text in n]
    if hits:
        n, c = min(hits, key=lambda x: len(x[0]))
        return str(c), n
    raise WeatherError(f"找不到城市：{text}")


def _num(text: str) -> int:
    m = re.search(r"-?\d+", str(text))
    return int(m.group()) if m else 0


def parse(payload: dict) -> Weather:
    info = payload.get("cityInfo", {})
    data = payload.get("data", {})
    forecast = data.get("forecast") or []
    if not forecast:
        raise WeatherError("天气数据为空")
    today = forecast[0]
    days = [Day(d.get("ymd", ""), d.get("week", ""), _num(d.get("high")),
                _num(d.get("low")), d.get("type", "")) for d in forecast[1:4]]
    return Weather(
        city=info.get("city", ""),
        temp=_num(data.get("wendu", 0)),
        text=today.get("type", ""),
        high=_num(today.get("high")),
        low=_num(today.get("low")),
        humidity=data.get("shidu", ""),
        wind=f"{today.get('fx','')} {today.get('fl','')}".strip(),
        aqi=data.get("quality", ""),
        sunrise=today.get("sunrise", ""),
        sunset=today.get("sunset", ""),
        updated=info.get("updateTime", "") or payload.get("time", ""),
        notice=today.get("notice", ""),
        days=days,
    )


def fetch(city: str, timeout: float = 6.0) -> Weather:
    code, name = resolve_city(city)
    now = time.time()
    hit = _cache.get(code)
    if hit and now - hit[0] < TTL:
        return hit[1]
    try:
        with urllib.request.urlopen(URL + code, timeout=timeout) as r:
            payload = json.loads(r.read().decode("utf-8"))
    except Exception as exc:
        if hit:
            return hit[1]
        raise WeatherError(str(exc)) from exc
    if payload.get("status") != 200:
        raise WeatherError(payload.get("message", "天气接口错误"))
    weather = parse(payload)
    _cache[code] = (now, weather)
    return weather
