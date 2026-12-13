import unittest

from matrixplanet.quotes import binance, tencent
from matrixplanet.quotes.base import normalize
from matrixplanet.quotes.service import QuoteService


class QuoteTests(unittest.TestCase):
    def test_normalize(self):
        self.assertEqual(normalize("600519"), "sh600519")
        self.assertEqual(normalize("000001"), "sz000001")
        self.assertEqual(normalize("00700"), "hk00700")
        self.assertEqual(normalize("AAPL"), "usAAPL")
        self.assertEqual(normalize("btc"), "crypto:BTC")
        self.assertEqual(normalize("crypto:eth"), "crypto:ETH")
        self.assertEqual(normalize("hkHSI"), "hkHSI")

    def test_tencent_parse(self):
        f = ["1", "贵州茅台", "600519", "1542.00", "1525.52", "1538.68"] + ["0"] * 24 \
            + ["20261211161459", "16.48", "1.08"] + ["0"] * 10
        line = 'v_sh600519="' + "~".join(f) + '";'
        q = tencent.parse(line)["sh600519"]
        self.assertEqual(q.name, "贵州茅台")
        self.assertAlmostEqual(q.price, 1542.0)
        self.assertAlmostEqual(q.change, 16.48)
        self.assertAlmostEqual(q.pct, 1.08)

    def test_binance_parse(self):
        items = [{"symbol": "BTCUSDT", "lastPrice": "47851.56",
                  "priceChange": "-282.9", "priceChangePercent": "-0.588"}]
        q = binance.parse(items)["crypto:BTC"]
        self.assertEqual(q.name, "比特币")
        self.assertAlmostEqual(q.price, 47851.56)
        self.assertAlmostEqual(q.pct, -0.588)

    def test_pagination(self):
        svc = QuoteService(ttl=999)
        svc._cache = {f"sh60000{i}": __import__("matrixplanet.quotes.base", fromlist=["Quote"]).Quote(
            symbol=f"sh60000{i}", name=str(i), price=1, change=0, pct=0, ts=9e18)
            for i in range(5)}
        rows, pages, errors = svc.page([f"sh60000{i}" for i in range(5)], 1, 4)
        self.assertEqual(pages, 2)
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0].symbol, "sh600004")


if __name__ == "__main__":
    unittest.main()
