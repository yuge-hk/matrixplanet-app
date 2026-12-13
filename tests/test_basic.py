import unittest

from matrixplanet import core, scenes
from matrixplanet.todoist import Task


class FrameTests(unittest.TestCase):
    def test_buffer_size(self):
        img = scenes.render_clock()
        self.assertEqual(img.size, (480, 320))
        self.assertEqual(core.to_buffer(img).size, (320, 480))

    def test_diff_detects_change(self):
        a = scenes.render_todo([Task("A", "项目", "今天", 1)], "同步")
        b = scenes.render_todo([Task("B", "项目", "今天", 1)], "同步")
        box = core.diff_box(core.to_buffer(a), core.to_buffer(b))
        self.assertIsNotNone(box)
        x, y, w, h = box
        self.assertGreater(w * h, 0)
        self.assertLessEqual(w * h, 320 * 480)

    def test_no_change(self):
        a = scenes.render_todo([Task("A", "项目", "今天", 1)], "同步")
        self.assertIsNone(core.diff_box(core.to_buffer(a), core.to_buffer(a)))

    def test_dirty_rects(self):
        a = core.to_buffer(scenes.render_clock())
        self.assertEqual(core.dirty_rects(a, a), [])
        b = core.to_buffer(scenes.render_todo([], "同步"))
        rects = core.dirty_rects(a, b)
        self.assertTrue(rects)
        area = sum(w * h for _, _, w, h in rects)
        self.assertLess(area, a.width * a.height)
        for x, y, w, h in rects:
            self.assertGreaterEqual(x, 0)
            self.assertGreaterEqual(y, 0)
            self.assertLessEqual(x + w, a.width)
            self.assertLessEqual(y + h, a.height)

    def test_dim(self):
        img = scenes.render_clock()
        full = sum(img.convert("L").getdata())
        dark = sum(scenes.dim(img, 30).convert("L").getdata())
        self.assertLess(dark, full * 0.45)
        self.assertEqual(scenes.dim(img, 100).tobytes(), img.tobytes())

    def test_frame_bytes(self):
        self.assertEqual(len(core.to565(scenes.render_clock())), 320 * 480 * 2)


if __name__ == "__main__":
    unittest.main()
