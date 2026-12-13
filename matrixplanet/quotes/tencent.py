"""Tencent quote endpoint (A-share / HK / US, no key required)."""
from __future__ import annotations

import re
import time
from typing import Dict, List

from . import http
from .base import Quote, QuoteError

URL = "https://qt.gtimg.cn/q="


def parse(text: str, ts: float = 0.0) -> Dict[str, Quote]:
    out: Dict[str, Quote] = {}
    for m in re.finditer(r'v_([^=]+)="([^"]*)"', text):
        key, body = m.group(1), m.group(2)
        f = body.split("~")
        if len(f) < 33:
            continue
        try:
            out[key] = Quote(
                symbol=key,
                name=f[1],
                price=float(f[3] or 0),
                change=float(f[31] or 0),
                pct=float(f[32] or 0),
                ts=ts or time.time(),
            )
        except ValueError:
            continue
    return out


def fetch(symbols: List[str], timeout: float = 5.0) -> Dict[str, Quote]:
    if not symbols:
        return {}
    url = URL + ",".join(symbols)
    raw = http.get(url, timeout=timeout)
    text = raw.decode("gbk", "replace")
    data = parse(text)
    if not data:
        raise QuoteError("腾讯行情返回为空")
    return data
