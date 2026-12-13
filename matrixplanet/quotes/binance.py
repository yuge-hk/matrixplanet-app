"""Binance spot ticker (crypto), optional HTTP / SOCKS5 proxy."""
from __future__ import annotations

import json
import time
import urllib.parse
from typing import Dict, List

from . import http
from .base import Quote, QuoteError

URL = "https://api.binance.com/api/v3/ticker/24hr?symbols="

CN_NAMES = {
    "BTC": "比特币", "ETH": "以太坊", "SOL": "Solana", "DOGE": "狗狗币",
    "BNB": "BNB", "XRP": "XRP", "ADA": "ADA", "TON": "Toncoin", "AVAX": "Avalanche",
}


def pair(base: str) -> str:
    base = base.upper()
    return base if base.endswith("USDT") else base + "USDT"


def parse(items, ts: float = 0.0) -> Dict[str, Quote]:
    out: Dict[str, Quote] = {}
    for it in items:
        sym = it.get("symbol", "")
        base = sym[:-4] if sym.endswith("USDT") else sym
        try:
            price = float(it.get("lastPrice", 0))
            pct = float(it.get("priceChangePercent", 0))
            change = float(it.get("priceChange", 0))
        except (TypeError, ValueError):
            continue
        out["crypto:" + base] = Quote(
            symbol="crypto:" + base,
            name=CN_NAMES.get(base, base),
            price=price,
            change=change,
            pct=pct,
            ts=ts or time.time(),
            currency="USDT",
        )
    return out


def fetch(bases: List[str], proxy: str = "", timeout: float = 5.0) -> Dict[str, Quote]:
    if not bases:
        return {}
    symbols = json.dumps([pair(b) for b in bases], separators=(",", ":"))
    url = URL + urllib.parse.quote(symbols)
    raw = http.get(url, proxy=proxy, timeout=timeout,
                   headers={"User-Agent": "MatrixPlanet/0.1"})
    try:
        items = json.loads(raw.decode("utf-8"))
    except ValueError as exc:
        raise QuoteError("Binance 返回解析失败") from exc
    data = parse(items)
    if not data:
        raise QuoteError("Binance 返回为空")
    return data


def klines(base: str, proxy: str = "", limit: int = 48, timeout: float = 4.0) -> list:
    """Recent closes (5m candles) for sparklines."""
    url = (f"https://api.binance.com/api/v3/klines?symbol={pair(base)}"
           f"&interval=5m&limit={limit}")
    raw = http.get(url, proxy=proxy, timeout=timeout,
                   headers={"User-Agent": "MatrixPlanet/0.1"})
    try:
        items = json.loads(raw.decode("utf-8"))
        return [float(x[4]) for x in items]
    except Exception:
        return []
