"""月相、日出日落（纯本地计算）与城市经纬度解析。"""
from __future__ import annotations

import json
import math
import time
import urllib.parse
import urllib.request
from datetime import date, datetime, timezone
from typing import Dict, Tuple

SYNODIC = 29.530588853
NEW_MOON = datetime(2000, 1, 6, 18, 14, tzinfo=timezone.utc)

_geo_cache: Dict[str, tuple] = {}


def phase(now: datetime = None) -> Tuple[float, float, str, bool]:
    """Return (age in days, illuminated fraction 0..1, name, waxing)."""
    now = now or datetime.now(timezone.utc)
    if now.tzinfo is None:
        now = now.replace(tzinfo=timezone.utc)
    days = (now - NEW_MOON).total_seconds() / 86400.0
    age = days % SYNODIC
    illum = (1 - math.cos(2 * math.pi * age / SYNODIC)) / 2
    f = age / SYNODIC
    if f < 0.03 or f > 0.97:
        name = "新月"
    elif f < 0.22:
        name = "娥眉月"
    elif f < 0.28:
        name = "上弦月"
    elif f < 0.47:
        name = "盈凸月"
    elif f < 0.53:
        name = "满月"
    elif f < 0.72:
        name = "亏凸月"
    elif f < 0.78:
        name = "下弦月"
    else:
        name = "残月"
    return age, illum, name, f < 0.5


def sun_times(day: date, lat: float, lon: float) -> Tuple[str, str]:
    """Sunrise / sunset (local time) via the standard sunrise equation."""
    n = (day - date(2000, 1, 1)).days + 0.0008
    jstar = n - lon / 360.0
    m = (357.5291 + 0.98560028 * jstar) % 360
    c = (1.9148 * math.sin(math.radians(m)) + 0.02 * math.sin(math.radians(2 * m))
         + 0.0003 * math.sin(math.radians(3 * m)))
    lam = (m + c + 180 + 102.9372) % 360
    transit = (2451545.0 + jstar + 0.0053 * math.sin(math.radians(m))
               - 0.0069 * math.sin(math.radians(2 * lam)))
    sin_dec = math.sin(math.radians(lam)) * math.sin(math.radians(23.4397))
    try:
        cos_w = ((math.sin(math.radians(-0.833)) - math.sin(math.radians(lat)) * sin_dec)
                 / (math.cos(math.radians(lat)) * math.cos(math.asin(sin_dec))))
    except (ValueError, ZeroDivisionError):
        return "--:--", "--:--"
    if abs(cos_w) > 1:
        return "--:--", "--:--"
    w = math.degrees(math.acos(cos_w)) / 360.0

    def local(j: float) -> str:
        dt = datetime.fromtimestamp((j - 2440587.5) * 86400, tz=timezone.utc)
        return dt.astimezone().strftime("%H:%M")

    return local(transit - w), local(transit + w)


def geocode(name: str) -> Tuple[float, float]:
    """City name -> (lat, lon) via Open-Meteo; falls back to Hangzhou."""
    name = (name or "").strip()
    if not name:
        return 30.29, 120.16
    if name in _geo_cache:
        return _geo_cache[name]
    url = ("https://geocoding-api.open-meteo.com/v1/search?" +
           urllib.parse.urlencode({"name": name, "count": 1, "language": "zh", "format": "json"}))
    try:
        with urllib.request.urlopen(url, timeout=6) as r:
            data = json.loads(r.read().decode("utf-8"))
        hit = (data.get("results") or [{}])[0]
        lat, lon = float(hit["latitude"]), float(hit["longitude"])
        _geo_cache[name] = (lat, lon)
        return lat, lon
    except Exception:
        return 30.29, 120.16
