import plistlib
import unittest

from matrixplanet import autostart
from matrixplanet.config import Config


class AutostartTests(unittest.TestCase):
    def test_plist(self):
        text = autostart.plist_text(["/usr/bin/python3", "-m", "matrixplanet"])
        data = plistlib.loads(text.encode())
        self.assertEqual(data["Label"], autostart.LABEL)
        self.assertTrue(data["RunAtLoad"])
        self.assertEqual(data["ProgramArguments"][1:], ["-m", "matrixplanet"])

    def test_desktop(self):
        text = autostart.desktop_text(["/usr/bin/python3", "-m", "matrixplanet"])
        self.assertIn("[Desktop Entry]", text)
        self.assertIn("matrixplanet", text)

    def test_config_defaults(self):
        cfg = Config()
        self.assertFalse(cfg.onboarded)
        self.assertTrue(cfg.rotation)
        self.assertGreaterEqual(len(cfg.playlist), 1)


if __name__ == "__main__":
    unittest.main()
