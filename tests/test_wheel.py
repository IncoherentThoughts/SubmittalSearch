"""Sheet view wheel. Wheel zoom on (default): the wheel zooms, Shift+wheel scrolls sideways. Off, as in Visio: the wheel
scrolls, Shift+wheel scrolls sideways. Ctrl+wheel zooms either way; a drag still pans; Z and a toolbar button toggle it."""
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
        # Ctrl+wheel always zooms; the plain wheel zooms only with wheel zoom on, never with Shift
        self.assertLess(h.index('if (e.ctrlKey || e.metaKey || (WZ && !e.shiftKey && Math.abs(dy) >= Math.abs(dx)))'), zoom)
        self.assertEqual(h.count('this.zoomAt('), 1)
        rest = h[zoom:]
        self.assertIn('this.y -= dy', rest)      # wheel zoom off: up / down
        self.assertIn('if (e.shiftKey && !dx) { this.x -= dy; }', rest)   # Shift+wheel: sideways

    def test_wheel_zoom_is_one_saved_setting_on_by_default(self):
        js, _ = wheel_handler()
        self.assertIn('const WZ_KEY = "sj-wheelzoom";', js)
        self.assertIn('JSON.parse(localStorage.getItem(WZ_KEY)) !== false', js)   # on unless turned off

    def test_toggle_button_and_z_key(self):
        with open(os.path.join(ROOT, 'ui', 'jobs', 'app.js'), encoding='utf-8') as f:
            app = f.read()
        self.assertIn('ib("wheel", "wzoom"', app)
        self.assertIn('case "wzoom": SheetView.setWheelZoom(!SheetView.wheelZoom());', app)
        self.assertIn('e.key === "z" || e.key === "Z") SheetView.setWheelZoom(!SheetView.wheelZoom())', app)
        self.assertLess(app.index('"vgrid", "Grid lines (G)"'), app.index('ib("wheel", "wzoom"'))   # next to the grid button

    def test_left_drag_still_pans(self):
        js, _ = wheel_handler()
        self.assertIn('if (d.moved) { this.x = d.ox + dx; this.y = d.oy + dy; this._apply(); }', js)


if __name__ == '__main__':
    unittest.main()
