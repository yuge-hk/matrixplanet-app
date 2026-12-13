"""Aggregated quote service with caching and graceful degradation."""
from __future__ import annotations

import time
from typing import Dict, List, Tuple

from . import binance, tencent
from .base import Quote, QuoteError, normalize


_SERVICES = {}


def get_service(proxy: str = "", ttl: float = 15.0) -> "QuoteService":
    """Shared instances so worker and preview reuse the same cache."""
    key = (proxy.strip(), float(ttl))
    if key not in _SERVICES:
        _SERVICES[key] = QuoteService(key[0], key[1])
    return _SERVICES[key]


class QuoteService:
    def __init__(self, proxy: str = "", ttl: float = 15.0) -> None:
        self.proxy = proxy.strip()
        self.ttl = ttl
        self._cache: Dict[str, Quote] = {}
        self._spark: Dict[str, tuple] = {}   # symbol -> (ts, values)
        self._errors: List[str] = []

    def get(self, symbols: List[str]) -> Tuple[Dict[str, Quote], List[str]]:
        """Return {symbol: Quote} plus non-fatal error messages."""
        norm = [normalize(s) for s in symbols if s.strip()]
        now = time.time()
        need = [s for s in norm if s not in self._cache or now - self._cache[s].ts > self.ttl]
        stocks = [s for s in need if not s.startswith("crypto:")]
        cryptos = [s.split(":", 1)[1] for s in need if s.startswith("crypto:")]
        errors: List[str] = []

        if stocks:
            try:
                self._cache.update(tencent.fetch(stocks))
            except QuoteError as exc:
                errors.append(f"腾讯行情：{exc}")
        if cryptos:
            try:
                self._cache.update(binance.fetch(cryptos, proxy=self.proxy))
            except QuoteError as exc:
                errors.append(f"Binance：{exc}")

        self._errors = errors
        return {s: self._cache[s] for s in norm if s in self._cache}, errors

    def spark(self, symbol: str, ttl: float = 60.0) -> List[float]:
        """Intraday series for one symbol, cached; stale data beats nothing."""
        sym = normalize(symbol)
        now = time.time()
        hit = self._spark.get(sym)
        if hit and now - hit[0] < ttl:
            return hit[1]
        values: List[float] = []
        try:
            if sym.startswith("crypto:"):
                values = binance.klines(sym.split(":", 1)[1], proxy=self.proxy)
            else:
                values = tencent.minute(sym)
        except Exception:
            values = []
        if not values and hit:
            return hit[1]
        self._spark[sym] = (now, values)
        return values

    def page(self, symbols: List[str], index: int, size: int = 4):
        quotes, errors = self.get(symbols)
        ordered = [quotes[s] for s in [normalize(x) for x in symbols] if s in quotes]
        pages = max(1, (len(ordered) + size - 1) // size)
        start = (index % pages) * size
        return ordered[start:start + size], pages, errors

