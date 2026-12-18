"""Copy to Visio viewer (#66): the page loads the selection module, it posts to the server's route, Esc reaches it
before the app's own keys, and the Selection colour role exists in both themes."""
import os
import re
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
UI = os.path.join(ROOT, 'ui')


def read(*p):
    with open(os.path.join(UI, *p), encoding='utf-8') as f:
        return f.read()


class SelectUI(unittest.TestCase):
    def test_page_loads_select_after_viewer_and_mates_before_app(self):
        html = read('jobs', 'index.html')
        s = re.findall(r'<script src="([^"]+)"', html)
        for a, b in (('/jobs/sheetview.js', '/jobs/select.js'), ('/jobs/mates.js', '/jobs/select.js'),
                     ('/jobs/select.js', '/jobs/app.js')):
            self.assertLess(s.index(a), s.index(b))
        self.assertIn('href="/jobs/select.css"', html)

    def test_posts_to_the_copy_route(self):
        with open(os.path.join(ROOT, 'submittals', 'routes.py'), encoding='utf-8') as f:
            self.assertIn("'/api/copy-shapes'", f.read())
        self.assertIn('fetch("/api/copy-shapes", { method: "POST"', read('jobs', 'select.js'))

    def test_attached_before_the_apps_keys(self):
        # Esc clears a selection before the app's Esc goes up a level: Select's keydown listener must come first
        app = read('jobs', 'app.js')
        self.assertLess(app.index('Select.attach('), app.index('document.addEventListener("keydown"'))
        self.assertIn('stopImmediatePropagation', read('jobs', 'select.js'))

    def test_selection_role_in_both_themes(self):
        css = read('shell', 'shell.css')
        light, dark = css.split(':root.dark', 1)
        self.assertRegex(light, r'--select:#[0-9a-f]{6}')
        self.assertRegex(dark.split('}', 1)[0], r'--select:#[0-9a-f]{6}')

    def test_bars_share_the_dock(self):
        for name in ('mates.js', 'select.js', 'search.js'):
            self.assertIn('.dock', read('jobs', name), name)
        self.assertIn('this.dock', read('jobs', 'sheetview.js'))


if __name__ == '__main__':
    unittest.main()
