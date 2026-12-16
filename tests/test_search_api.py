import http.client
import json
import os
import shutil
import sys
import tempfile
import threading
import time
import unittest
from http.server import ThreadingHTTPServer
from urllib.parse import urlencode

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import server  # noqa: E402
from engine import search_api  # noqa: E402
from fixtures import SPEC, make_index  # noqa: E402


def write_library(lib, spec=SPEC, synonyms=None):
    os.makedirs(os.path.join(lib, 'search'), exist_ok=True)
    with open(os.path.join(lib, 'search', 'index.json'), 'w', encoding='utf-8') as f:
        json.dump(make_index(spec), f)
    if synonyms is not None:
        os.makedirs(os.path.join(lib, 'synonyms'), exist_ok=True)
        with open(os.path.join(lib, 'synonyms', 'synonyms.json'), 'w', encoding='utf-8') as f:
            json.dump({'groups': synonyms}, f)


def keys(r):
    return [sh['key'] for j in r['jobs'] for s in j['sections'] for sh in s['sheets']]


class Handle(unittest.TestCase):
    def setUp(self):
        self.lib = tempfile.mkdtemp()
        write_library(self.lib)

    def tearDown(self):
        shutil.rmtree(self.lib, ignore_errors=True)

    def get(self, **params):
        return search_api.handle(self.lib, urlencode(params))

    def test_plain_search_all_jobs(self):
        r, code = self.get(q='chiller')
        self.assertEqual(code, 200)
        self.assertEqual(r['scope'], 'all')
        self.assertEqual(len(r['jobs']), 3)

    def test_scope_params(self):
        r, _ = self.get(q='pump', scope='page', job='job0', sheet='a2')
        self.assertEqual(keys(r), ['a2'])
        r, _ = self.get(q='temp', scope='section', job='job0', section='02 - Misc.vsdx')
        self.assertEqual(keys(r), ['a3'])
        r, _ = self.get(q='chiller', scope='job', job='job1')
        self.assertEqual([j['id'] for j in r['jobs']], ['job1'])
        r, _ = self.get(q='chiller', scope='job:job1')                  # the engine's string form also works
        self.assertEqual([j['id'] for j in r['jobs']], ['job1'])

    def test_together(self):
        r, _ = self.get(q='"VFD" + "zone sensor"', together='section')
        self.assertEqual(r['jobs'], [])
        r, _ = self.get(q='"VFD" + "zone sensor"')
        self.assertEqual(r['together'], 'job')
        self.assertEqual(keys(r), ['a2', 'a3'])

    def test_limit_keeps_counts(self):
        r, _ = self.get(q='chiller', limit='1')
        self.assertTrue(r['truncated'])
        self.assertEqual(sum(len(sh['items']) for j in r['jobs'] for s in j['sections'] for sh in s['sheets']), 1)
        self.assertGreater(r['total'], 1)

    def test_bad_requests(self):
        for params in (dict(), dict(q='  '), dict(q='"open'), dict(q='- vfd'), dict(q='x', together='page'),
                       dict(q='x', scope='planet'), dict(q='x', scope='job', job='nope'), dict(q='x', limit='many'),
                       dict(q='x' * 501)):
            r, code = self.get(**params)
            self.assertEqual(code, 400, params)
            self.assertIn('error', r)

    def test_no_index_yet(self):
        empty = tempfile.mkdtemp()
        try:
            r, code = search_api.handle(empty, 'q=chiller')
            self.assertEqual(code, 503)
        finally:
            shutil.rmtree(empty)

    def test_without_synonym_file(self):
        r, _ = self.get(q='"heat pump chiller"')
        snippets = [it['snippet'] for j in r['jobs'] for s in j['sections'] for sh in s['sheets'] for it in sh['items']]
        self.assertNotIn('HPC-2A', snippets)
        self.assertEqual(r['parts'][0]['forms'], ['heat pump chiller'])

    def test_reloads_when_synonyms_or_index_change(self):
        r, _ = self.get(q='"heat pump chiller"')
        self.assertEqual(len(r['parts'][0]['forms']), 1)
        time.sleep(0.02)
        write_library(self.lib, synonyms=[dict(forms=['HPC', 'heat pump chiller'], approved=True)])
        r, _ = self.get(q='"heat pump chiller"')
        self.assertEqual(r['parts'][0]['forms'], ['heat pump chiller', 'hpc'])
        write_library(self.lib, spec=[('Job Z', [('01 - Z.vsdx', [('z1', ['Zone Sensor'])])])], synonyms=[])
        r, _ = self.get(q='zone')
        self.assertEqual(keys(r), ['z1'])


class Route(unittest.TestCase):
    """/api/search through server.py's handler"""

    @classmethod
    def setUpClass(cls):
        cls.lib = tempfile.mkdtemp()
        write_library(cls.lib)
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

    def fetch(self, qs):
        c = http.client.HTTPConnection('127.0.0.1', self.port, timeout=10)
        c.request('GET', '/api/search?' + qs, headers={'Host': f'localhost:{self.port}'})
        r = c.getresponse()
        body = json.loads(r.read())
        c.close()
        return r.status, body

    def test_search(self):
        code, r = self.fetch(urlencode(dict(q='"HPC" + RIB - VFD', together='sheet')))
        self.assertEqual(code, 200)
        self.assertEqual(keys(r), ['a1'])
        self.assertEqual([p['sign'] for p in r['parts']], ['+', '+', '-'])

    def test_error(self):
        code, r = self.fetch('q=')
        self.assertEqual(code, 400)
        self.assertIn('error', r)


if __name__ == '__main__':
    unittest.main()
