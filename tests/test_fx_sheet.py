"""Field example on its sheet (#40): the wiring trace is in Jobs' right column (shared Trace), and every sheet in the type's
Every job list opens in Jobs as /jobs/#fx/<type>/c<job>.<sheet> with the type boxed."""
import os
import re
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
UI = os.path.join(ROOT, 'ui')


def read(*p):
    with open(os.path.join(UI, *p), encoding='utf-8') as f:
        return f.read()


class Trace(unittest.TestCase):
    def test_shared_by_both_pages(self):
        for page in (('index.html',), ('jobs', 'index.html')):
            h = read(*page)
            self.assertIn('<script src="/shell/trace.js">', h, page)
            self.assertIn('href="/shell/trace.css"', h, page)
            self.assertLess(h.index('/shell/shell.js'), h.index('/shell/trace.js'), page)
        self.assertIn('window.Trace = { html }', read('shell', 'trace.js'))

    def test_on_the_sheet_not_the_panel(self):
        app, fx = read('jobs', 'app.js'), read('finder', 'fx.js')
        self.assertIn('Trace.html(f.paths', app)
        self.assertNotIn('Trace.html', fx)
        self.assertNotIn('class="trace"', fx)

    def test_hop_text_on_the_rail(self):
        js = read('shell', 'trace.js')
        self.assertIn('class="tr-h', js)
        self.assertIn('class="tr-n', js)
        self.assertNotRegex(js, r'title="\$\{esc\(tip\)\}" role="img"')   # no longer only in a tooltip


class EveryJob(unittest.TestCase):
    def test_finder_links_each_sheet(self):
        fx = read('finder', 'fx.js')
        self.assertIn('href="/jobs/#fx/${encodeURIComponent(t.m)}/c${ci}.${si}"', fx)
        self.assertIn('s.key ?', fx)          # only sheets the index found in the library

    def test_jobs_keeps_the_token_as_text(self):
        app = read('jobs', 'app.js')
        self.assertIn('ex: p[2] || "0"', app)
        self.assertIn('const ex = p[5] || "0";', app)
        self.assertNotRegex(app, r'ex = \+\(p\[')
        self.assertIn('f.kind === "cite"', app)


class RightColumn(unittest.TestCase):
    def test_order_job_then_shape_then_wiring(self):
        app = read('jobs', 'app.js')
        # search results (when there is a search) sit on top, so their arrows keep their place from sheet to sheet
        self.assertIn('Search.panel() + detailsHTML(m, x) + shapeHTML() + fh', app)
        self.assertNotIn('fxband', app)          # the field example band became the Shape cell
        self.assertNotIn('class="fxl"', app)     # the example's sheets: the TOC marks them
        self.assertNotIn('class="fxs${', app)   # other examples / every job stay on Field examples

    def test_job_and_example_fold(self):
        app, css = read('jobs', 'app.js'), read('jobs', 'jobs.css')
        self.assertIn('store("sj-fold")', app)
        self.assertIn('foldHd("job", "Job")', app)
        self.assertIn('foldHd("shape", "Shape"', app)
        self.assertIn('case "fold":', app)
        self.assertRegex(css, r'\.folded \.kv[^{]*\{display:none\}')


class ShapePanel(unittest.TestCase):
    """Click a shape on a sheet: its master name in the Shape cell (click to copy), a link to its Shapes page."""
    def test_click_names_the_top_level_shape(self):
        app = read('jobs', 'app.js')
        self.assertIn('onShapeClick: pickShape', app)
        self.assertIn('hit.el.closest("[data-s]")', app)
        self.assertIn('`/api/jobs/${id}/shapes`', app)
        self.assertIn('<div class="shname">${cp(name.trim())}</div>', app)   # click to copy, no toast (shell)

    def test_links_to_the_shape_page(self):
        app, shapes = read('jobs', 'app.js'), read('finder', 'shapes.js')
        self.assertIn('href="/#shape/${encodeURIComponent(name.trim())}"', app)
        self.assertIn('href="/#fx/${Shell.fxSlug(name)}"', app)
        self.assertIn('h.startsWith("#shape/")', shapes)
        self.assertIn('function showShape(name)', shapes)

    def test_picked_shape_boxed_and_cleared_on_sheet_change(self):
        app, css = read('jobs', 'app.js'), read('jobs', 'jobs.css')
        self.assertIn('view.boxes([{ b, color', app)
        self.assertIn('"pick")', app)
        self.assertIn('S.key !== (p[2] || null)) PICK = null', app)
        self.assertIn('.sv-box.pick{', css)
        self.assertRegex(css, r'\.folded [^{]*\.shbody\{display:none\}')


class TypicalParts(unittest.TestCase):
    def test_list_not_table(self):
        fx, css = read('finder', 'fx.js'), read('finder', 'fx.css')
        self.assertIn('<ul class="pl">', fx)
        self.assertNotIn('<table>', fx)
        self.assertRegex(css, r'\.fx \.pl li\{')


if __name__ == '__main__':
    unittest.main()
