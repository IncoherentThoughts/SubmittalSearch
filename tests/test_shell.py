"""Shared shell (#25): server.py serves ui/shell/, the Jobs page loads it before its own files, and the palette and
header code live only in the shell (nothing left behind in jobs.css / app.js)."""
import os
import re
import sys
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
import server  # noqa: E402

UI = os.path.join(ROOT, 'ui')
SHELL = os.path.join(UI, 'shell')


def read(*parts):
    with open(os.path.join(UI, *parts), encoding='utf-8') as f:
        return f.read()


class ShellServed(unittest.TestCase):
    def setUp(self):
        self.h = server.Handler.__new__(server.Handler)
        self.saved, server.CFG = server.CFG, dict(data_dir=ROOT, parts_tool=ROOT)

    def tearDown(self):
        server.CFG = self.saved

    def test_server_routes_the_shell_files(self):
        for name in ('shell.css', 'shell.js'):
            got = self.h.route('/shell/' + name)
            self.assertEqual(os.path.normcase(os.path.abspath(got)), os.path.normcase(os.path.join(SHELL, name)))
            self.assertTrue(os.path.isfile(got))

    def test_shell_route_stays_inside_the_folder(self):
        self.assertIsNone(self.h.route('/shell/../../server.py'))


class JobsLoadsShell(unittest.TestCase):
    def test_page_loads_shell_first(self):
        html = read('jobs', 'index.html')
        head = html.split('</head>')[0]
        scripts = re.findall(r'<script src="([^"]+)"', html)
        self.assertEqual(scripts[0], '/shell/shell.js')
        self.assertIn('<script src="/shell/shell.js">', head)   # in <head>, not deferred: sets the theme before first paint
        self.assertNotRegex(html, r'<script>')                  # the pre-paint snippet lives in the shell now
        css = re.findall(r'<link rel="stylesheet" href="([^"]+)"', html)
        self.assertLess(css.index('/shell/shell.css'), css.index('/jobs/jobs.css'))

    def test_app_uses_the_shell(self):
        app = read('jobs', 'app.js')
        self.assertIn('= Shell;', app)
        self.assertIn('Shell.header(', app)
        self.assertIn('Shell.init(', app)


class NothingDuplicated(unittest.TestCase):
    def test_palette_and_frame_only_in_shell(self):
        shell, jobs = read('shell', 'shell.css'), read('jobs', 'jobs.css')
        for sel in (':root{', ':root.dark{', '#app{', '.cell{', '.top{', '.tab{', '.sbox{', '.ico{', '.pill{', '.sortsel{',
                    '.kbd{', '.kv{', '.cp{', '.scroll{', '.empty{', '.band{', '.hd{', '.lab{'):
            self.assertIn(sel, shell, sel)
            self.assertNotIn('\n' + sel, '\n' + jobs, sel)
        self.assertNotRegex(jobs, r'--(page|panel|ink|accent):')

    def test_header_and_helpers_only_in_shell(self):
        shell, app = read('shell', 'shell.js'), read('jobs', 'app.js')
        for code in ('<header class="top">', 'const TABS', 'sf-theme', '/brand/logo.svg', 'const I = {',
                     'const esc = ', 'const store = ', 'execCommand("copy")', 'prefers-color-scheme'):
            self.assertIn(code, shell, code)
            self.assertNotIn(code, app, code)


if __name__ == '__main__':
    unittest.main()
