"""Page background (DESIGN.md › UI › Page background): the dot grid is a shared shell module (ui/shell/dots.js, dots.css)
that the Jobs and Estimates pages both load, after their own styles and before their app script."""
import os
import re
import sys
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
import server  # noqa: E402

PAGES = {'jobs': ('jobs', 'index.html'), 'estimates': ('estimating', 'estimates', 'index.html')}
APP = {'jobs': '/jobs/app.js', 'estimates': '/estimating/estimates/app.js'}


def read(*parts):
    with open(os.path.join(ROOT, 'ui', *parts), encoding='utf-8') as f:
        return f.read()


class Dots(unittest.TestCase):
    def test_pages_load_the_shared_module(self):
        for page, parts in PAGES.items():
            with self.subTest(page=page):
                html = read(*parts)
                scripts = re.findall(r'<script src="([^"]+)"', html)
                css = re.findall(r'<link rel="stylesheet" href="([^"]+)"', html)
                self.assertIn('/shell/dots.js', scripts)
                self.assertLess(scripts.index('/shell/dots.js'), scripts.index(APP[page]))
                self.assertEqual(css[-1], '/shell/dots.css')     # last, so its shadows and halos win
                self.assertNotIn('/jobs/dots', html)

    def test_served_from_the_shell(self):
        h = server.Handler.__new__(server.Handler)
        saved, server.CFG = server.CFG, dict(data_dir=ROOT, parts_tool=ROOT)
        try:
            for name in ('dots.js', 'dots.css'):
                p = h.route('/shell/' + name)
                self.assertTrue(p and os.path.isfile(p), name)
                self.assertFalse(os.path.exists(os.path.join(ROOT, 'ui', 'jobs', name)))
        finally:
            server.CFG = saved

    def test_reduced_motion_is_honoured(self):
        js = read('shell', 'dots.js')
        self.assertIn('prefers-reduced-motion: reduce', js)
        self.assertIn('if (!calm) trace(now);', js)


if __name__ == '__main__':
    unittest.main()
