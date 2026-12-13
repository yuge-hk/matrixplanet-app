import unittest
from pathlib import Path

from matrixplanet import scenes


class SceneTests(unittest.TestCase):
    def test_builtins_registered(self):
        keys = [s.key for s in scenes.all_scenes()]
        self.assertIn("todo", keys)
        self.assertIn("clock", keys)

    def test_unknown_key_falls_back(self):
        self.assertEqual(scenes.get("nope").key, "todo")

    def test_entries(self):
        a = scenes.make_entry("stock", 30)
        b = scenes.make_entry("stock", 20)
        self.assertNotEqual(a["id"], b["id"])
        self.assertEqual(scenes.display_titles([a, b]), ["行情 1", "行情 2"])
        self.assertNotEqual(a["settings"], b["settings"])  # independent dicts

    def test_secret_not_persisted(self):
        entry = scenes.normalize_entry({"scene": "todo", "settings": {"token": "x"}})
        self.assertNotIn("token", entry["settings"])

    def test_plugin_loading(self):
        tmp = Path(__file__).parent / "_plugin_tmp"
        tmp.mkdir(exist_ok=True)
        (tmp / "hello.py").write_text(
            "from matrixplanet.scenes import Scene, register\n"
            "@register\n"
            "class Hello(Scene):\n"
            "    key='hello'\n"
            "    title='Hello'\n"
            "    def render(self, ctx):\n"
            "        return None\n",
            "utf-8")
        try:
            loaded = scenes.load_plugins(tmp)
            self.assertIn("hello", loaded)
            self.assertEqual(scenes.get("hello").title, "Hello")
        finally:
            (tmp / "hello.py").unlink(missing_ok=True)
            tmp.rmdir()


if __name__ == "__main__":
    unittest.main()
