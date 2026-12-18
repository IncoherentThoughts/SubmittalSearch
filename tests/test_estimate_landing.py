"""The Estimates home landing panel (DESIGN.md › Estimating › Layout): the fetch pieces moved to the shell and are
loaded by both the Jobs and Estimates pages before the scripts using them; the landing reads the stats route and has
its review switch; a click off a row clears the selection. The look is checked in the browser; the numbers in
test_estimate_stats."""
import os, unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def read(*p):
    with open(os.path.join(ROOT, *p), encoding='utf-8') as f:
        return f.read()


class Landing(unittest.TestCase):
    def test_shared_fetch_module_loaded_before_its_users(self):
        for page, user in ((('jobs', 'index.html'), '/jobs/home.js'),
                           (('estimating', 'estimates', 'index.html'), '/estimating/estimates/landing.js')):
            html = read('ui', *page)
            self.assertIn('<link rel="stylesheet" href="/shell/fetch.css">', html)
            self.assertLess(html.index('/shell/fetch.js'), html.index(user))
        self.assertIn('window.Fetch', read('ui', 'shell', 'fetch.js'))
        self.assertNotIn('.hm-kv', read('ui', 'jobs', 'home.css'))      # the panel's look lives in the shell now
        self.assertIn('.hm-kv', read('ui', 'shell', 'fetch.css'))

    def test_landing_reads_stats_and_has_the_review_switch(self):
        js = read('ui', 'estimating', 'estimates', 'landing.js')
        for want in ('/api/estimating/stats', 'landing=', 'REVIEW SWITCH', 'Fetch.panel'):
            self.assertIn(want, js)
        app = read('ui', 'estimating', 'estimates', 'app.js')
        self.assertIn('Landing.where', app)
        self.assertIn('function clickOff', app)


if __name__ == '__main__':
    unittest.main()
