"""Right-click menus of the Estimates tab (2026-12-18, DESIGN.md › Estimating › Layout, Overrides and comments): the
shared menu / confirm module is served and loaded, the home list's Delete and Open buttons moved to the row menu and
the selected row's Open button, and the row card's + point / + device links gave way to Insert row above / below.
The behaviour itself is checked in the browser; the server side in test_estimate_checks (progress) and
test_estimate_overrides (insert)."""
import os, sys, unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
import server  # noqa: E402


def read(*p):
    with open(os.path.join(ROOT, *p), encoding='utf-8') as f:
        return f.read()


class Menus(unittest.TestCase):
    def test_module_is_served_and_loaded_before_the_tab(self):
        h = server.Handler.__new__(server.Handler)
        saved, server.CFG = server.CFG, dict(data_dir=ROOT, parts_tool=ROOT)
        try:
            for name in ('menu.js', 'menu.css'):
                self.assertTrue(os.path.isfile(h.route('/shell/' + name)), name)
        finally:
            server.CFG = saved
        html = read('ui', 'estimating', 'estimates', 'index.html')
        self.assertIn('<link rel="stylesheet" href="/shell/menu.css">', html)
        self.assertLess(html.index('/shell/menu.js'), html.index('/estimating/estimates/overrides.js'))
        js = read('ui', 'shell', 'menu.js')
        for want in ('window.Menu', 'showModal', '"Escape"', '"ArrowDown"', 'addEventListener("scroll"'):
            self.assertIn(want, js)

    def test_home_list_row_menu(self):
        app = read('ui', 'estimating', 'estimates', 'app.js')
        for gone in ('data-act="del"', 'del-yes', 'class="btn primary" href'):
            self.assertNotIn(gone, app)
        for want in ('"Mark completed"', '"Reset"', '"Delete…"', 'danger: true', '/progress`', 'class="eopen', 'function clickOff'):
            self.assertIn(want, app)

    def test_viewer_row_menu(self):
        ov = read('ui', 'estimating', 'estimates', 'overrides.js')
        self.assertNotIn('+ point', ov)
        self.assertNotIn('+ device', ov)
        for want in ('"Insert row above"', '"Insert row below"', 'before', 'after'):
            self.assertIn(want, ov)


if __name__ == '__main__':
    unittest.main()
