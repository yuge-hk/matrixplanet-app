import unittest
from datetime import date, datetime, timezone

from matrixplanet import scenes
from matrixplanet.feeds import moon, weather


class FeedTests(unittest.TestCase):
    def test_weather_parse(self):
        payload = {
            "cityInfo": {"city": "杭州市", "updateTime": "20:40"},
            "data": {"wendu": "7.4", "shidu": "95%", "quality": "优",
                     "forecast": [{"ymd": "2026-12-13", "week": "星期日", "high": "高温 13℃",
                                   "low": "低温 10℃", "type": "中雨", "sunrise": "06:46",
                                   "sunset": "16:59", "fx": "北风", "fl": "2级"},
                                  {"ymd": "2026-12-14", "week": "星期一", "high": "高温 10℃",
                                   "low": "低温 7℃", "type": "小雨"}]},
        }
        w = weather.parse(payload)
        self.assertEqual(w.city, "杭州市")
        self.assertEqual(w.temp, 7)
        self.assertEqual((w.high, w.low), (13, 10))
        self.assertEqual(w.sunrise, "06:46")
        self.assertEqual(w.days[0].text, "小雨")

    def test_city_lookup(self):
        code, name = weather.resolve_city("杭州")
        self.assertEqual(code, "101210101")
        self.assertIn("杭州", name)

    def test_moon_phase(self):
        age, illum, name, waxing = moon.phase(datetime(2026, 12, 4, tzinfo=timezone.utc))
        self.assertGreaterEqual(age, 0)
        self.assertLessEqual(age, moon.SYNODIC)
        self.assertGreaterEqual(illum, 0)
        self.assertLessEqual(illum, 1)

    def test_sun_times(self):
        rise, sett = moon.sun_times(date(2026, 12, 14), 30.29, 120.16)
        self.assertRegex(rise, r"^\d\d:\d\d$")
        self.assertLess(rise, sett)

    def test_countdown_events(self):
        items = scenes._events("春节,2027-02-17; 生日,09-14,每年", date(2026, 12, 14))
        self.assertEqual(len(items), 2)
        self.assertEqual(items[0][0], "春节")
        self.assertGreater(items[0][2], 0)


if __name__ == "__main__":
    unittest.main()
