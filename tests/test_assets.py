import json
import unittest
from pathlib import Path

ASSETS = Path(__file__).resolve().parent.parent / "matrixplanet" / "assets"


class AssetTests(unittest.TestCase):
    def test_icons_exist(self):
        for name in ("icon-256.png", "icon-64.png", "icon.ico", "icon.icns"):
            path = ASSETS / name
            self.assertTrue(path.exists(), name)
            self.assertGreater(path.stat().st_size, 200)

    def test_city_table(self):
        data = json.loads((ASSETS / "cn_cities.json").read_text("utf-8"))
        self.assertGreater(len(data), 1000)
        self.assertEqual(data["杭州"], 101210101)


if __name__ == "__main__":
    unittest.main()
