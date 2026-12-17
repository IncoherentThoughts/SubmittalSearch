"""Sheet view wheel, as in Visio: the wheel scrolls, Shift+wheel scrolls sideways, Ctrl+wheel zooms; a drag still pans."""
import os
import re
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def wheel_handler():
    with open(os.path.join(ROOT, 'ui', 'jobs', 'sheetview.js'), encoding='utf-8') as f:
        js = f.read()
    m = re.search(r'el\.addEventListener\("wheel", e => \{(.*?)\n      \}, \{ passive: false \}\);', js, re.S)
    assert m, 'wheel handler not found'
    return js, m.group(1)


class Wheel(unittest.TestCase):
    def test_ctrl_wheel_zooms_and_plain_wheel_scrolls(self):
        _, h = wheel_handler()
        self.assertIn('e.preventDefault()', h)   # never the browser's own page zoom / scroll
        zoom = h.index('this.zoomAt(')
        self.assertLess(h.index('if (e.ctrlKey || e.metaKey)'), zoom)
        self.assertEqual(h.count('this.zoomAt('), 1, 'only Ctrl+wheel zooms')
        rest = h[zoom:]
        self.assertIn('this.y -= dy', rest)      # plain wheel: up / down
        self.assertIn('if (e.shiftKey && !dx) { this.x -= dy; }', rest)   # Shift+wheel: sideways

    def test_left_drag_still_pans(self):
        js, _ = wheel_handler()
        self.assertIn('if (d.moved) { this.x = d.ox + dx; this.y = d.oy + dy; this._apply(); }', js)


if __name__ == '__main__':
    unittest.main()
