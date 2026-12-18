"""Guide (#8): the page loads it, every key the Jobs UI binds is on it, and every key it shows is bound somewhere;
every query operator of the engine has an example."""
import os
import re
import sys
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
import server  # noqa: E402

UI = os.path.join(ROOT, 'ui', 'jobs')
# every file with a keydown handler (the shell's, relative to ui/jobs, binds / for every tab)
KEYED = ('app.js', 'search.js', 'mates.js', 'select.js', 'guide.js', 'review.js', os.path.join('..', 'shell', 'shell.js'))
# keys bound only to activate a focused click-to-copy / re-roll control, like a button (not a shortcut)
NOT_SHORTCUTS = {' '}
SHOWN = {'ArrowLeft': '←', 'ArrowRight': '→', 'ArrowUp': '↑', 'ArrowDown': '↓', 'Escape': 'Esc', '-': '−',
         'PageUp': 'PgUp', 'PageDown': 'PgDn'}


def read(name):
    with open(os.path.join(UI, name), encoding='utf-8') as f:
        return f.read()


def bound_keys():
    """{key as shown in the guide} for every `e.key === "…"` in the UI's JS. A letter shows as one capital when its
    file binds both cases once each, as a pair (f/F, t/T, m/M); n and N do different things, so they stay apart."""
    keys = set()
    for name in KEYED:
        js = read(name)
        found = re.findall(r'e\.key [!=]== "([^"]+)"', js)
        for k in found:
            if k in NOT_SHORTCUTS:
                continue
            if len(k) == 1 and k.isalpha():
                lo, up = k.lower(), k.upper()
                pair = 'e.key === "%s" || e.key === "%s"' % (lo, up)
                if pair in js and found.count(lo) == found.count(up) == 1:
                    k = up
            keys.add(SHOWN.get(k, k))
    return keys


def guide_combos():
    """every key the guide shows: k("…") calls and literal <kbd>…</kbd>"""
    g = read('guide.js')
    return set(re.findall(r'\bk\("([^"]+)"\)', g)) | {k for k in re.findall(r'<kbd>([^<]+)</kbd>', g) if '${' not in k}


def guide_keys():
    """{base key} of every key in the guide, modifiers (Shift+, Alt+, Ctrl+, Ctrl+Shift+) stripped."""
    return {re.sub(r'^((Shift|Alt|Ctrl)\+)+', '', k) for k in guide_combos()}


class Guide(unittest.TestCase):
    def test_page_loads_guide_before_app(self):
        html = read('index.html')
        scripts = re.findall(r'<script src="([^"]+)"', html)
        self.assertIn('/jobs/guide.js', scripts)
        self.assertLess(scripts.index('/jobs/guide.js'), scripts.index('/jobs/app.js'))
        self.assertIn('href="/jobs/guide.css"', html)

    def test_server_routes_the_files(self):
        h = server.Handler.__new__(server.Handler)
        saved, server.CFG = server.CFG, dict(data_dir=ROOT, parts_tool=ROOT)
        try:
            for name in ('guide.js', 'guide.css'):
                got = h.route('/jobs/' + name)
                self.assertEqual(os.path.normcase(os.path.abspath(got)), os.path.normcase(os.path.join(UI, name)))
        finally:
            server.CFG = saved

    def test_every_bound_key_is_in_the_guide(self):
        missing = bound_keys() - guide_keys()
        self.assertFalse(missing, 'keys bound in the JS but not in the guide: %s' % sorted(missing))

    def test_every_key_in_the_guide_is_bound(self):
        extra = guide_keys() - bound_keys()
        self.assertFalse(extra, 'keys in the guide that no handler binds: %s' % sorted(extra))

    def test_modifier_combos_are_bound(self):
        combos = guide_combos()
        self.assertIn('Shift+Enter', combos)
        self.assertIn('e.shiftKey', read('search.js'))
        self.assertIn('Alt+←', combos)
        self.assertRegex(read('mates.js'), r'e\.altKey && .*e\.key === "ArrowLeft"')
        self.assertIn('Ctrl+F', combos)
        for c in ('Ctrl+A', 'Ctrl+C'):
            self.assertIn(c, combos)
        self.assertIn('(e.ctrlKey || e.metaKey)', read('select.js'))
        self.assertIn('(e.ctrlKey || e.metaKey)', read('search.js'))
        for c in ('Ctrl+PgUp', 'Ctrl+PgDn', 'Ctrl+Shift+W'):   # the browser keeps these: never bound
            self.assertNotIn(c, combos)
        app = read('app.js')
        self.assertIn('if (e.key === "ArrowRight" || e.key === "PageDown") { e.preventDefault(); step(1); }', app)
        self.assertIn('else if (e.key === "ArrowLeft" || e.key === "PageUp") { e.preventDefault(); step(-1); }', app)

    def test_one_example_per_operator(self):
        g = read('guide.js')
        examples = re.findall(r'row\("([^"]+)"', g)
        ex = [e.replace('&quot;', '"') for e in examples]
        self.assertTrue(any(re.fullmatch(r'\w+ \w+', e) for e in ex), 'plain words / prefix')
        self.assertTrue(any(re.fullmatch(r'[A-Z]+', e) for e in ex), 'tag head')
        self.assertTrue(any(re.fullmatch(r'[A-Z]+-\d+', e) for e in ex), 'tag boundary')
        self.assertTrue(any(re.fullmatch(r'"[^"]+ [^"]+"', e) for e in ex), 'quoted phrase')
        self.assertTrue(any(e.startswith('="') for e in ex), 'literal =')
        self.assertTrue(any(' + ' in e for e in ex), '+ part')
        self.assertTrue(any(' - ' in e for e in ex), '- part')
        for word in ('typo', 'Together in', 'Scope', 'synonyms', 'No OR, no regex'):
            self.assertIn(word, g)
        # the operators the engine documents are the ones the guide shows
        doc = read(os.path.join('..', '..', 'engine', 'search.py'))
        for op in ('"a b"', '="a b"', 'p1 + p2', '- p'):
            self.assertIn(op, doc)

    def test_openers(self):
        app = read('app.js')
        self.assertEqual(app.count('data-act="guide"'), 2)   # header link and the ? button by the box
        self.assertIn('case "guide": Guide.toggle()', app)
        self.assertIn('Guide.key(e)', app)
        self.assertEqual(app.count('Guide.cell()'), 3)       # list, contents and sheet asides


class SlashKey(unittest.TestCase):
    """/ focuses the header search box on every tab (#98, DESIGN.md › Estimating › Keys): one handler, in the shell."""
    def test_shell_binds_it_once_with_the_guards(self):
        js = read(os.path.join('..', 'shell', 'shell.js'))
        self.assertEqual(len(re.findall(r'e\.key [!=]== "/"', js)), 1)
        for guard in ('e.ctrlKey', 'e.altKey', 'e.metaKey', 'isContentEditable', 'input,textarea,select', 'e.preventDefault()'):
            self.assertIn(guard, js)
        self.assertIn('.top .sbox input[type=search]', js)

    def test_no_page_binds_it_itself(self):
        ui = os.path.dirname(UI)
        for d, _, files in os.walk(ui):
            for name in files:
                path = os.path.join(d, name)
                if not name.endswith('.js') or os.path.normcase(path) == os.path.normcase(os.path.join(ui, 'shell', 'shell.js')):
                    continue
                with open(path, encoding='utf-8') as f:
                    self.assertNotRegex(f.read(), r'e\.key [!=]== "/"', path)

    def test_every_header_search_box_is_type_search(self):
        ui = os.path.dirname(UI)
        for rel in (('jobs', 'app.js'), ('finder', 'app.js'), ('estimating', 'estimates', 'app.js')):
            with open(os.path.join(ui, *rel), encoding='utf-8') as f:
                self.assertIn('<input id="q" type="search"', f.read(), rel)


if __name__ == '__main__':
    unittest.main()
