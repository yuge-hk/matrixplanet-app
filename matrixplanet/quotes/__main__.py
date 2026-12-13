"""Quick check: python -m matrixplanet.quotes sh600519 hk00700 usAAPL btc"""
from __future__ import annotations

import sys

from .service import QuoteService


def main() -> int:
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    proxy = ""
    for i, a in enumerate(sys.argv):
        if a == "--proxy" and i + 1 < len(sys.argv):
            proxy = sys.argv[i + 1]
    args = [a for a in args if a != proxy]
    if not args:
        args = ["sh600519", "hk00700", "usAAPL", "crypto:BTC"]
    quotes, errors = QuoteService(proxy=proxy).get(args)
    for q in quotes.values():
        print(f"{q.symbol:14s} {q.name:10s} {q.price:>12,.2f} {q.pct:+6.2f}%")
    for e in errors:
        print("! " + e, file=sys.stderr)
    return 0 if quotes else 1


if __name__ == "__main__":
    raise SystemExit(main())
