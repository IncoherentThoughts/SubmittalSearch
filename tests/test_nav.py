"""Navigation polish: a shown search survives going up and back, and a field example stays on the Field examples tab."""
import os
import unittest

UI = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'ui')


def read(*parts):
    with open(os.path.join(UI, *parts), encoding='utf-8') as f:
        return f.read()


class KeepSearch(unittest.TestCase):
    def test_esc_in_box_goes_up_on_shown_search(self):
        app = read('jobs', 'app.js')
        self.assertIn('S.view !== "list" && Search.shown(e.target.value)', app)
        self.assertIn('shown: v => active() && String(v).trim() === R.q', read('jobs', 'search.js'))

    def test_esc_on_list_clears(self):
        self.assertIn('if (e.key === "Escape" && q && q.value)', read('jobs', 'app.js'))

    def test_fx_query_kept_for_the_tab(self):
        fx = read('finder', 'fx.js')
        self.assertIn('sessionStorage.getItem(QK)', fx)
        self.assertIn('sessionStorage.setItem(QK, v)', fx)


class FieldExampleTab(unittest.TestCase):
    def test_one_slug(self):
        self.assertIn('const fxSlug = m =>', read('shell', 'shell.js'))
        self.assertIn('const slug = Shell.fxSlug;', read('finder', 'fx.js'))

    def test_jobs_shows_fx_tab_and_returns(self):
        app = read('jobs', 'app.js')
        self.assertIn('tab: S.fx && S.view === "sheet" ? "Field examples" : "Jobs"', app)
        self.assertIn('location.href = "/#fx/" + Shell.fxSlug(S.fx.m)', app)
        self.assertIn('case "jobtoc": up(); break;', app)


if __name__ == '__main__':
    unittest.main()
