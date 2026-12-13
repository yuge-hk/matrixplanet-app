"""Quote model and helpers."""
from __future__ import annotations

from dataclasses import dataclass


class QuoteError(Exception):
    pass


@dataclass
class Quote:
    symbol: str          # normalized, e.g. sh600519 / crypto:BTC
    name: str
    price: float
    change: float        # absolute change
    pct: float           # percent change
    ts: float = 0.0      # local fetch time
    currency: str = ""


def normalize(symbol: str) -> str:
    """Accept sh600519 / 600519 / hk00700 / usAAPL / crypto:BTC / btc."""
    s = symbol.strip()
    if not s:
        return ""
    low = s.lower()
    if low.startswith("crypto:"):
        return "crypto:" + s.split(":", 1)[1].upper()
    if low.startswith("hk"):
        return "hk" + s[2:]          # keep case: hkHSI
    if low.startswith("us"):
        return "us" + s[2:].upper()
    if low.startswith(("sh", "sz", "bj")):
        return low
    if s.isdigit():
        if len(s) == 6:
            if s[0] == "6":
                return "sh" + s
            if s[0] in "03":
                return "sz" + s
            return "bj" + s
        if len(s) == 5:
            return "hk" + s
    if s.upper() in {"BTC", "ETH", "SOL", "DOGE", "BNB", "XRP", "ADA", "TON", "AVAX"}:
        return "crypto:" + s.upper()
    # bare tickers are treated as US
    if s.replace(".", "").replace("-", "").isalpha() and len(s) <= 6:
        return "us" + s.upper()
    return low
