"""Navigation polish: a shown search survives going up and back, and a field example stays on the Field examples tab."""
import os
import unittest

UI = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'ui')


def read(*parts):
    with open(os.path.join(UI, *parts), encoding='utf-8') as f:
        return f.read()


class KeepSearch(unittest.TestCase):
    def test_all_jobs_result_kept_behind_a_job_search(self):
        js = read('jobs', 'search.js')
        self.assertIn('else if (R.scope === "all" && R.res) R.cat = snap();', js)
        self.assertIn('if (!active() && R.cat) { Object.assign(R, R.cat);', js)

    def test_esc_on_list_clears(self):
        self.assertIn('if (e.key === "Escape" && q && q.value)', read('jobs', 'app.js'))

    def test_fx_query_kept_for_the_tab(self):
        fx = read('finder', 'fx.js')
        self.assertIn('q0 = Shell.sq(); App.setTab("fx")', fx)


class SharedSearch(unittest.TestCase):
    """the header text is one for every tab (Shell.sq), and a tab switched to searches it"""
    def test_shell_keeps_it_for_the_browser_tab(self):
        self.assertIn('sessionStorage.getItem("sf-q")', read('shell', 'shell.js'))

    def test_every_box_keeps_it(self):
        self.assertIn('Shell.sq(e.target.value);', read('finder', 'app.js'))
        self.assertIn('Shell.sq(v);   // shared with the other tabs', read('jobs', 'app.js'))

    def test_tabs_search_it_when_shown(self):
        fapp = read('finder', 'app.js')
        self.assertIn('if (other) App.q.value = Shell.sq();', fapp)
        self.assertIn('if (!h && v.length >= 2) Shapes.search(v);', fapp)
        self.assertIn('q0 = Shell.sq(); App.setTab("parts")', read('finder', 'parts.js'))
        self.assertIn('await route(); Search.carry();', read('jobs', 'app.js'))


class HitsPanel(unittest.TestCase):
    """the header box searches the catalog; a job is searched in the hits panel, hidden until Ctrl+F"""
    def test_header_box_in_a_job_leaves_for_the_catalog(self):
        app, js = read('jobs', 'app.js'), read('jobs', 'search.js')
        self.assertIn('if (e.key === "Enter") { e.preventDefault(); Search.catalog(e.target.value); }', app)
        self.assertIn('if (S.view !== "list") A.go("#");', js)
        self.assertIn('if (S.fx && S.view === "sheet") { location.href = "/#fx"; return; }', js)

    def test_panel_hidden_until_summoned(self):
        js = read('jobs', 'search.js')
        self.assertIn('if (A.S.view === "list" || !R.open) return "";', js)
        self.assertIn('if (!R.open) { v.clear("veil"); v.clear("hits"); return; }', js)
        self.assertIn('if (Search.find(e)) return;', read('jobs', 'app.js'))

    def test_panel_has_its_own_box_under_the_hits_row(self):
        js = read('jobs', 'search.js')
        self.assertIn('${headHTML()}${barHTML()}', js)
        self.assertIn('<input id="sq"', js)


class FieldExampleTab(unittest.TestCase):
    def test_one_slug(self):
        self.assertIn('const fxSlug = m =>', read('shell', 'shell.js'))
        self.assertIn('const slug = Shell.fxSlug;', read('finder', 'fx.js'))

    def test_jobs_shows_fx_tab_and_returns(self):
        app = read('jobs', 'app.js')
        self.assertIn('tab: S.fx && S.view === "sheet" ? "Field examples" : S.sh && S.view === "sheet" ? "Shapes" : "Jobs"', app)
        self.assertIn('location.href = "/#fx/" + Shell.fxSlug(S.fx.m)', app)
        self.assertIn('case "jobtoc": up(); break;', app)


class ShapePlacements(unittest.TestCase):
    def test_shapes_panel_links_placements_into_jobs(self):
        js = read('finder', 'shapes.js')
        self.assertIn('fetch("/api/jobs/placed?m=" + encodeURIComponent(name))', js)
        self.assertIn('/jobs/#${r.job_id}/${encodeURIComponent(r.tok)}/${r.key}/shape/${encodeURIComponent(name)}', js)
        self.assertIn('#svgView(viewBox(${crop(r).join(",")}))', js)

    def test_jobs_boxes_the_shape_and_returns_to_shapes(self):
        app = read('jobs', 'app.js')
        self.assertIn('S.sh = p[3] === "shape" && p[4] && p[2] ? p[4] : null;', app)
        self.assertIn('view.boxes(bx, "placed", true);', app)
        self.assertIn('location.href = "/#shape/" + encodeURIComponent(S.sh.trim())', app)


if __name__ == '__main__':
    unittest.main()
