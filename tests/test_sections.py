"""Sections (#97, DESIGN.md › Estimating › Sections): server.py is a thin router, Submittals and Estimating each mount
their own routes, the header gets a Submittals | Estimating switch, and the Estimating data folder is made on first use."""
import http.client, json, os, re, shutil, sys, tempfile, threading, unittest
from http.server import ThreadingHTTPServer

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
import server  # noqa: E402
from estimating import routes as estimating  # noqa: E402
from submittals import routes as submittals  # noqa: E402

UI = os.path.join(ROOT, 'ui')


def read(*parts):
    with open(os.path.join(ROOT, *parts), encoding='utf-8') as f:
        return f.read()


def norm(p):
    return os.path.normcase(os.path.abspath(p))


class Layout(unittest.TestCase):
    def test_sections_are_mounted(self):
        self.assertEqual(server.SECTIONS, (submittals, estimating))
        for s in server.SECTIONS:
            for hook in ('mount', 'file', 'get', 'post', 'put', 'delete'):
                self.assertTrue(callable(getattr(s, hook)), (s.__name__, hook))

    def test_api_modules_moved_into_submittals(self):
        for m in ('jobsapi', 'homeapi', 'matesapi', 'copyapi', 'refreshapi'):
            self.assertFalse(os.path.exists(os.path.join(ROOT, m + '.py')), m)
            self.assertTrue(os.path.isfile(os.path.join(ROOT, 'submittals', m + '.py')), m)

    def test_estimating_package_init_is_empty(self):
        self.assertEqual(read('estimating', '__init__.py'), '')

    def test_sections_do_not_import_each_other(self):
        for a, b in (('submittals', 'estimating'), ('estimating', 'submittals')):
            for name in os.listdir(os.path.join(ROOT, a)):
                if name.endswith('.py'):
                    self.assertNotRegex(read(a, name), r'(?m)^\s*(from|import)\s+%s\b' % b, (a, name))


class Files(unittest.TestCase):
    def setUp(self):
        self.h = server.Handler.__new__(server.Handler)
        self.saved, server.CFG = server.CFG, dict(data_dir=ROOT, parts_tool=ROOT)

    def tearDown(self):
        server.CFG = self.saved

    def test_submittals_pages_unchanged(self):
        self.assertEqual(norm(self.h.route('/')), norm(os.path.join(UI, 'index.html')))
        self.assertEqual(norm(self.h.route('/jobs/')), norm(os.path.join(UI, 'jobs', 'index.html')))
        self.assertEqual(norm(self.h.route('/finder/app.js')), norm(os.path.join(UI, 'finder', 'app.js')))

    def test_estimates_page_and_files(self):
        for path, rel in (('/estimating/estimates/', 'index.html'), ('/estimating/estimates/app.js', 'app.js'),
                          ('/estimating/estimates/estimates.css', 'estimates.css')):
            got = self.h.route(path)
            self.assertEqual(norm(got), norm(os.path.join(UI, 'estimating', 'estimates', rel)), path)
            self.assertTrue(os.path.isfile(got), path)

    def test_estimating_route_stays_inside_its_folder(self):
        self.assertIsNone(self.h.route('/estimating/../../server.py'))
        self.assertIsNone(self.h.route('/estimating/estimates/../../../server.py'))


class Live(unittest.TestCase):
    """GET through server.py's handler, on a scratch data folder"""

    @classmethod
    def setUpClass(cls):
        cls.lib = tempfile.mkdtemp()
        class Quiet(server.Handler):
            def log_message(self, *a):
                pass
        cls.srv = ThreadingHTTPServer(('127.0.0.1', 0), Quiet)
        cls.port = cls.srv.server_address[1]
        cls.saved = server.CFG
        server.CFG = dict(data_dir=cls.lib, port=cls.port, parts_tool=cls.lib)
        threading.Thread(target=cls.srv.serve_forever, daemon=True).start()

    @classmethod
    def tearDownClass(cls):
        cls.srv.shutdown()
        cls.srv.server_close()
        server.CFG = cls.saved
        shutil.rmtree(cls.lib, ignore_errors=True)

    def req(self, method, path):
        c = http.client.HTTPConnection('127.0.0.1', self.port, timeout=10)
        c.request(method, path, headers={'Host': f'localhost:{self.port}'})
        r = c.getresponse()
        body = r.read()
        c.close()
        return r.status, r.getheader('Location'), body

    def test_estimating_data_folder_made_on_first_use(self):
        d = os.path.join(self.lib, 'estimating')
        self.assertFalse(os.path.isdir(d))
        code, _, body = self.req('GET', '/api/estimating/status')
        self.assertEqual(code, 200)
        self.assertEqual(json.loads(body), {'section': 'estimating'})
        self.assertTrue(os.path.isdir(d))

    def test_unknown_estimating_api_is_404(self):
        self.assertEqual(self.req('GET', '/api/estimating/nothing')[0], 404)
        self.assertEqual(self.req('POST', '/api/estimating/nothing')[0], 404)

    def test_section_root_opens_its_tab(self):
        for p in ('/estimating', '/estimating/'):
            code, loc, _ = self.req('GET', p)
            self.assertEqual((code, loc), (302, '/estimating/estimates/'), p)
        self.assertEqual(self.req('GET', '/estimating/estimates/')[0], 200)

    def test_submittals_routes_still_answer(self):
        self.assertEqual(self.req('GET', '/')[0], 200)
        self.assertEqual(self.req('GET', '/jobs/')[0], 200)
        self.assertEqual(self.req('GET', '/fx/')[:2], (302, '/#fx'))
        self.assertEqual(json.loads(self.req('GET', '/api/tags')[2]), [])
        self.assertEqual(self.req('POST', '/api/nothing')[0], 404)
        self.assertEqual(self.req('PUT', '/api/nothing')[0], 404)


class Header(unittest.TestCase):
    def test_switch_left_of_the_tabs(self):
        js = read('ui', 'shell', 'shell.js')
        self.assertIn('["Submittals", "/", TABS], ["Estimating", "/estimating/estimates/", [["Estimates", "/estimating/estimates/"]]]', js)
        self.assertIn('<nav class="cell">${sw}<div class="tabs">', js)
        self.assertIn('section = "Submittals"', js)              # pages that pass no section stay in Submittals
        # the switch's links are not .tab: the finder routes .tab clicks on its own page by hash
        self.assertIn('`<a class="sw" href="${h}"', js)

    def test_switch_styled_in_both_themes(self):
        css = read('ui', 'shell', 'shell.css')
        self.assertIn('.sw[aria-current]{background:var(--ink);color:var(--panel)', css)   # roles: both themes

    def test_estimates_page(self):
        html = read('ui', 'estimating', 'estimates', 'index.html')
        self.assertIn('<script src="/shell/shell.js">', html.split('</head>')[0])
        self.assertNotIn('<script>', html)
        self.assertEqual(re.findall(r'<script src="([^"]+)"', html), ['/shell/shell.js', '/shell/guide.js',
                         '/shell/menu.js', '/estimating/estimates/guide.js', '/estimating/estimates/parts.js',
                         '/estimating/estimates/overrides.js', '/estimating/estimates/revisions.js',
                         '/estimating/estimates/viewer.js', '/shell/dots.js',
                         '/estimating/estimates/jobpick.js', '/shell/fetch.js', '/estimating/estimates/landing.js',
                         '/estimating/estimates/app.js'])
        app = read('ui', 'estimating', 'estimates', 'app.js')
        self.assertIn('section: "Estimating", tab: "Estimates"', app)

    def test_job_picker_and_job_links(self):
        # the Job fields are the JobPick dropdown (no datalist); a linked job opens on the Jobs tab by library id
        app = read('ui', 'estimating', 'estimates', 'app.js')
        self.assertNotIn('<datalist', app)
        self.assertNotIn('list="jobs-dl"', app)
        self.assertIn('JobPick.field(\'data-f="job"', app)
        self.assertIn('JobPick.field(\'data-rf="job"', app)
        self.assertIn('"/jobs/#" + encodeURIComponent(j.id)', app)
        self.assertIn('href="/jobs/#${encodeURIComponent(s.job.id)}"', read('ui', 'estimating', 'estimates', 'viewer.js'))
        pick = read('ui', 'estimating', 'estimates', 'jobpick.js')
        for k in ('ArrowDown', 'ArrowUp', 'Enter', 'Tab', 'Escape'):
            self.assertIn('e.key === "%s"' % k, pick)
        self.assertIn('No matching jobs', pick)


if __name__ == '__main__':
    unittest.main()
