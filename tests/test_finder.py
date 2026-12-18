"""Finder page split (#26): Shapes, Parts and Field examples are tab scripts on the shell (ui/finder/), Field examples is no
longer an iframe, tags exist once, and nothing of the shell's palette, header, theme or copy code is repeated."""
import os
import re
import sys
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
import server  # noqa: E402
import submittals.routes  # noqa: E402

UI = os.path.join(ROOT, 'ui')
FINDER = os.path.join(UI, 'finder')
SCRIPTS = ['catalog.js', 'tags.js', 'shapes.js', 'parts.js', 'fx.js', 'app.js']
STYLES = ['finder.css', 'tags.css', 'shapes.css', 'parts.css', 'fx.css']


def read(*parts):
    with open(os.path.join(UI, *parts), encoding='utf-8') as f:
        return f.read()


def finder(name):
    return read('finder', name)


def norm(p):
    return os.path.normcase(os.path.abspath(p))


class Served(unittest.TestCase):
    def setUp(self):
        self.h = server.Handler.__new__(server.Handler)
        self.saved, server.CFG = server.CFG, dict(data_dir=ROOT, parts_tool=ROOT)

    def tearDown(self):
        server.CFG = self.saved

    def test_page_and_its_files(self):
        self.assertEqual(norm(self.h.route('/')), norm(os.path.join(UI, 'index.html')))
        for name in SCRIPTS + STYLES:
            got = self.h.route('/finder/' + name)
            self.assertEqual(norm(got), norm(os.path.join(FINDER, name)), name)
            self.assertTrue(os.path.isfile(got), name)

    def test_finder_route_stays_inside_the_folder(self):
        self.assertIsNone(self.h.route('/finder/../../server.py'))

    def test_fx_data_still_from_the_data_folder(self):
        self.assertEqual(norm(self.h.route('/fx/data.json')), norm(os.path.join(ROOT, 'fx', 'data.json')))

    def test_old_fx_page_redirects_to_the_tab(self):
        self.assertFalse(os.path.exists(os.path.join(UI, 'fx', 'index.html')))
        for p in ('/fx/', '/fx/index.html'):
            self.assertIn(p, submittals.routes.FX_PAGE)
        sent = []
        h = server.Handler.__new__(server.Handler)
        h.path = '/fx/index.html'
        h.headers = {'Host': '127.0.0.1:%d' % server.CFG.get('port', 8790)}
        h.host_ok = lambda: True
        h.send_response = lambda code: sent.append(code)
        h.send_header = lambda k, v: sent.append((k, v))
        h.end_headers = lambda: None
        h.do_GET()
        self.assertEqual(sent[0], 302)
        self.assertIn(('Location', '/#fx'), sent)


class Page(unittest.TestCase):
    def test_loads_shell_then_data_then_tabs(self):
        html = read('index.html')
        head = html.split('</head>')[0]
        self.assertIn('<script src="/shell/shell.js">', head)       # sets the theme before first paint
        self.assertNotIn('<script>', html)                          # no inline code: it all lives in files
        self.assertNotIn('<style', html)
        scripts = re.findall(r'<script src="([^"]+)"', html)
        self.assertEqual(scripts, ['/shell/shell.js', '/data/site.js', '/data/shapes.js', '/shell/trace.js'] + ['/finder/' + s for s in SCRIPTS])
        css = re.findall(r'<link rel="stylesheet" href="([^"]+)"', html)
        self.assertEqual(css, ['/fonts/fonts.css', '/shell/shell.css', '/shell/trace.css'] + ['/finder/' + s for s in STYLES])

    def test_no_iframe_or_bridge_for_field_examples(self):
        for name in SCRIPTS:
            src = finder(name)
            self.assertFalse('fx/index.html' in src, name)
            self.assertNotRegex(src, r'addEventListener\(\s*"message"', name)
            self.assertNotRegex(src, r'fxTags|fxOpen|tagSet|qset', name)
        self.assertIn('"/fx/data.json"', finder('fx.js'))
        self.assertFalse('<iframe' in finder('fx.js'))

    def test_one_file_per_tab(self):
        for name, glob in (('catalog.js', 'Catalog'), ('tags.js', 'Tags'), ('shapes.js', 'Shapes'), ('parts.js', 'Parts'),
                           ('fx.js', 'Fx'), ('app.js', 'App')):
            for other in SCRIPTS:
                n = len(re.findall(r'window\.%s\s*=' % glob, finder(other)))
                self.assertEqual(n, 1 if other == name else 0, (glob, other))


class Routes(unittest.TestCase):
    """Old deep links keep working: /#parts, /#fx/<slug>, /#/<Folder>/<Stencil>, #guide, #st-<n>; Field examples opens Jobs."""

    def test_hash_routes(self):
        app, shapes, fx = finder('app.js'), finder('shapes.js'), finder('fx.js')
        self.assertIn('h === "#parts"', app)
        self.assertIn('h === "#fx" || h.startsWith("#fx/")', app)
        self.assertIn('h === "#guide"', shapes)
        self.assertIn('h.startsWith("#/")', shapes)
        self.assertIn('#st-', shapes)
        self.assertIn('"#fx/" + slug(m)', fx)
        self.assertIn('"/jobs/#fx/"', fx)

    def test_header_tabs_reach_each_tab(self):
        tabs = dict(re.findall(r'\["([^"]+)", "([^"]+)"\]', read('shell', 'shell.js').split('const TABS')[1].split(';')[0]))
        self.assertEqual(tabs, {'Jobs': '/jobs/', 'Shapes': '/', 'Parts': '/#parts', 'Field examples': '/#fx'})


class NothingDuplicated(unittest.TestCase):
    def test_no_palette_theme_or_frame_outside_the_shell(self):
        for name in STYLES:
            css = finder(name)
            self.assertNotRegex(css, r':root(\.dark)?\s*\{', name)        # no palette blocks; theme-dependent rules are scoped below
            self.assertNotRegex(css, r'--[\w-]+\s*:', name)               # colours come from the shell's roles
            self.assertNotIn('prefers-color-scheme', css, name)
            self.assertNotIn('data-theme', css, name)
            for sel in ('.top{', '.tab{', '.tabs{', '.cp{', '.ico{', '.cell{'):
                self.assertNotIn(sel, css, (name, sel))

    def test_no_header_theme_or_copy_code_outside_the_shell(self):
        for name in SCRIPTS:
            js = finder(name)
            for code in ('<header', 'sf-theme', '/brand/mark.svg', 'execCommand', 'clipboard', 'prefers-color-scheme',
                         'data-theme', 'dataset.theme', 'const esc', 'data-pcopy'):
                self.assertNotIn(code, js, (name, code))
        self.assertIn('Shell.header(', finder('app.js'))
        self.assertIn('Shell.init(', finder('app.js'))

    def test_tags_exist_once(self):
        for name in SCRIPTS:
            js = finder(name)
            own = name == 'tags.js'
            self.assertEqual('fetch("/api/tags"' in js, own, name)
            self.assertEqual('function thash' in js, own, name)
            self.assertEqual('"sf-tags"' in js, own, name)
        for name in STYLES:
            self.assertEqual(('\n' + finder(name)).count('\n.utag{'), 1 if name == 'tags.css' else 0, name)

    def test_fx_rules_are_scoped(self):
        """Shapes / Parts and Field examples share class names (.grid, .card, .path, .note): each side is scoped."""
        scopes = {'fx.css': ('.fx',), 'shapes.css': ('.finder', ':root.dark .finder'), 'parts.css': ('.finder',)}
        for name, scope in scopes.items():
            css = re.sub(r'/\*.*?\*/', '', finder(name), flags=re.S)
            css = re.sub(r'@media[^{]*\{', '', css)
            for sel in re.findall(r'(?:^|\})\s*([^{}]+)\{', css):
                for s in sel.split(','):
                    s = re.sub(r'^html(?:\.dark|:not\(\.dark\))\s+', '', s.strip())   # theme-qualified rules (thumbnail rule)
                    self.assertTrue(s.startswith(scope), (name, s))

    def test_filter_checkboxes_sit_in_the_search_box(self):
        """Each tab's filter checkbox is inside the search pill (search HTML), not in the header tools."""
        app = finder('app.js')
        search = re.search(r'search: (.*?)\n\s*tools:', app, re.S).group(1)
        for t in ('id="sdToggle"', 'id="stdToggle"'):
            self.assertIn(t, search)
        tools = re.search(r'\n\s*tools: ([^\n]*)', app).group(1)
        self.assertNotIn('toggle', tools)
        fx = finder('fx.js')
        self.assertIn('$("#sdToggle").insertAdjacentHTML("afterend", `<label class="toggle" id="fxToggle"', fx)
        self.assertIn('$("#q").insertAdjacentHTML("afterend", `<span class="lab" id="fxcnt"', fx)


class ShapesLook(unittest.TestCase):
    """Shapes on the Jobs look (#27): tree | cards | right details panel, no landing scene, no in-card path drawer."""

    def test_three_cells_and_details_panel(self):
        js, css = finder('shapes.js'), finder('shapes.css')
        self.assertIn('id="shSide"', js)
        self.assertIn('class="ch"', js)
        self.assertIn('.finder.shp{grid-template-columns:', css)
        self.assertIn('data-part=', js)                 # Part details link
        self.assertIn('Tags.row(Tags.shapeKey(name), true)', js)
        self.assertIn('cp(', js)                        # paths copy through the shell (no toast)

    def test_no_landing_scene_or_path_drawer(self):
        js = finder('shapes.js')
        self.assertNotIn('<iframe', js)
        self.assertNotIn('aurora-scene', js)
        self.assertNotIn('Path (', js)
        self.assertIn('Common stencils', js)

    def test_tags_use_the_part_colour_roles(self):
        css = finder('tags.css')
        for i in range(5):
            self.assertIn('var(--p%d)' % i, css)
        self.assertNotRegex(css, r'#[0-9a-fA-F]{6}')


if __name__ == '__main__':
    unittest.main()
