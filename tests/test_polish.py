"""Polish after the tab overhaul: job cards live once in the shell, the finder's left cell has one header panel button
(Shapes and Parts alike), and the page title follows the tab."""
import os
import re
import unittest

UI = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'ui')


def read(*parts):
    with open(os.path.join(UI, *parts), encoding='utf-8') as f:
        return f.read()


class Cards(unittest.TestCase):
    def test_job_card_in_shell_only(self):
        self.assertIn('.jcard{display:flex', read('shell', 'shell.css'))
        self.assertIn(':root:not(.dark) .jcard .th img{filter:invert(1)', read('shell', 'shell.css'))
        for path in [('jobs', 'jobs.css'), ('finder', 'fx.css'), ('finder', 'shapes.css')]:
            css = read(*path)
            self.assertNotRegex(css, r'::after\{content:"";position:absolute;inset:0;border:3px', path)
            self.assertNotIn('.jcard{', css, path)

    def test_tabs_use_it(self):
        self.assertIn('class="jcard fcard"', read('finder', 'fx.js'))
        self.assertIn('`<div class="jcard card${', read('finder', 'shapes.js'))


class Finder(unittest.TestCase):
    def test_one_panel_button(self):
        app, shapes = read('finder', 'app.js'), read('finder', 'shapes.js')
        self.assertIn('id="navBtn"', app)
        self.assertIn('$("#navBtn").hidden = t === "fx"', app)
        for gone in ('menuBtn', 'shNavBtn', 'sidehead', 'Hide menu'):
            self.assertNotIn(gone, app + shapes + read('finder', 'finder.css') + read('finder', 'shapes.css'))

    def test_title_follows_tab(self):
        self.assertIn('document.title = `SubmittalSearch · ${LABEL[t]}`', read('finder', 'app.js'))


if __name__ == '__main__':
    unittest.main()
