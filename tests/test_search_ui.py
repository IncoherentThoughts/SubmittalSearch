"""Search UI (#7): the Jobs page loads the search files, server.py serves them, and the part colours stay the
decided Parts 1-5 (DESIGN.md › UI › Look) in light and dark."""
import os
import re
import sys
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
import server  # noqa: E402

UI = os.path.join(ROOT, 'ui', 'jobs')


def read(name):
    with open(os.path.join(UI, name), encoding='utf-8') as f:
        return f.read()


class SearchUi(unittest.TestCase):
    def test_page_loads_search_between_sheetview_and_app(self):
        html = read('index.html')
        scripts = re.findall(r'<script src="([^"]+)"', html)
        # other modules (e.g. mates.js) may sit between them; only this order matters
        order = [s for s in scripts if s in ('/jobs/sheetview.js', '/jobs/search.js', '/jobs/app.js')]
        self.assertEqual(order, ['/jobs/sheetview.js', '/jobs/search.js', '/jobs/app.js'])
        self.assertEqual(scripts[-1], '/jobs/app.js')
        self.assertIn('href="/jobs/search.css"', html)

    def test_server_routes_the_files(self):
        h = server.Handler.__new__(server.Handler)
        saved, server.CFG = server.CFG, dict(data_dir=ROOT, parts_tool=ROOT)
        try:
            for name in ('search.js', 'search.css'):
                got = h.route('/jobs/' + name)
                self.assertEqual(os.path.normcase(os.path.abspath(got)), os.path.normcase(os.path.join(UI, name)))
        finally:
            server.CFG = saved

    def test_app_calls_every_hook_search_exports(self):
        js, app = read('search.js'), read('app.js')
        exported = re.search(r'window\.Search = \{(.*?)\};', js, re.S).group(1)
        for hook in ('init', 'before', 'after', 'value', 'rendered', 'listJobs', 'listBand', 'panel', 'tocBadge',
                     'paint', 'typing', 'qKey', 'key'):
            self.assertRegex(exported, r'\b%s\b' % hook)
            self.assertIn('Search.%s(' % hook, app)

    def test_part_colours_are_the_decided_ones(self):
        css = read(os.path.join('..', 'shell', 'shell.css'))   # the colour roles live in the shared shell (#25)
        light = re.search(r':root\{(.*?)\}', css, re.S).group(1)
        dark = re.search(r':root\.dark\{(.*?)\}', css, re.S).group(1)
        want = {'light': ['#c47455', '#8b933e', '#0fa196', '#618dce', '#b273ac'],
                'dark': ['#e19678', '#aab266', '#54bfb4', '#83adea', '#cf94c9']}
        for name, block in (('light', light), ('dark', dark)):
            got = [re.search(r'--p%d:(#[0-9a-f]{6})' % i, block).group(1) for i in range(5)]
            self.assertEqual(got, want[name])
        self.assertIn('var(--p${i % NPART})', read('search.js'))

    def test_hit_sheet_line_on_cards_and_rows(self):
        js, css = read('search.js'), read('search.css')
        app = read('app.js')
        self.assertIn('function whereHTML(j)', js)
        # the line goes in through the cards' and rows' own slots, never by matching their markup, which broke
        # silently when the card markup changed
        self.assertIn('A.jcard(A.JBY[j.id], false, { badge: badge(j), under: whereHTML(j) })', js)   # grid cards
        self.assertIn('A.jrow(A.JBY[j.id], { under: whereHTML(j),', js)                            # list rows
        self.assertNotRegex(js, r'A\.j(card|row)\([^)]*\)\)?\.replace\(')
        # cards: under the subtitle, inside .meta; rows: under the job name, in the Job column
        self.assertRegex(app, r'<span class="sub">.*?</span>\$\{o\.under \|\| ""\}</span></a>')
        self.assertIn('<span class="jnm">${nm}${o.under}</span>', app)
        self.assertNotIn('grid-column:1/-1', css)
        rule = re.search(r'\.sr-where\{(.*?)\}', css, re.S).group(1)
        self.assertIn('background:var(--panel)', rule)    # the Newest / Keys cell colour role, light and dark
        self.assertIn('white-space:nowrap', rule)
        self.assertRegex(rule, r'font:11\.5px')
        block = css[css.index('.sr-where{'):css.index('.band .sr-kbd')]
        self.assertNotRegex(block, r'#[0-9a-fA-F]{3,6}\b')   # colours only through the roles


class Highlights(unittest.TestCase):
    """Highlights are outlines only, kept fine at any zoom; the TOC shows where the hits are."""

    def test_no_highlight_restyles_the_drawing(self):
        for name in ('sheetview.js', 'mates.js', 'search.js', 'app.js'):
            js = read(name)
            self.assertNotIn('strokeShape', js, name)
            self.assertNotRegex(js, r'\.style\.stroke', name)

    def test_outline_widths_and_dashes_are_screen_pixels(self):
        for name in ('jobs.css', 'mates.css', 'search.css'):
            for line in read(name).splitlines():   # overlay rules and their keyframes are one line each
                if '.sv-box' not in line and '@keyframes' not in line:
                    continue
                for prop in re.findall(r'stroke-(?:width|dasharray):([^;}]*)', line):
                    self.assertIn('var(--zs', prop, '%s: %s' % (name, line))
        self.assertIn('var(--zs,1)', read('sheetview.js'))   # box padding and corners too

    def test_toc_badges_for_sheets_and_sections(self):
        app = read('app.js')
        self.assertIn('Search.tocBadge(s)', app)
        self.assertIn('Search.tocBadge(x.key)', app)


if __name__ == '__main__':
    unittest.main()
