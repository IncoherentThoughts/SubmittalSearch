"""Estimates upload, storage and home list (#100, DESIGN.md › Estimating › Getting estimates in): the API through
server.py's handler on a scratch data folder, with synthetic workbooks from tests/fixtures.py, plus the rules
(default type, job match, labels)."""
import http.client, io, json, os, shutil, sys, tempfile, threading, unittest, uuid, zipfile
from http.server import ThreadingHTTPServer

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import server  # noqa: E402
from estimating import estimates, routes  # noqa: E402
from estimating.estimates import default_type, labels, match_job  # noqa: E402
from fixtures import make_new_estimate, make_old_estimate  # noqa: E402

LIB = [
    dict(id='a1b2c3d4e5f6', name='Sample Tower Retrofit', number='2401-00017', first_issued='2024-03'),
    dict(id='0f0f0f0f0f0f', name='Harbor Lab Phase 2', number='2502-00123', first_issued='2025-02'),
    dict(id='abcdefabcdef', name='Harbor Lab', number='2310-00009', first_issued='2023-10'),
    dict(id='123123123123', name='Depot', number='', first_issued='2022-01'),
]


def multipart(fields=(), files=()):
    b = uuid.uuid4().hex
    out = io.BytesIO()
    for k, v in fields:
        out.write(('--%s\r\nContent-Disposition: form-data; name="%s"\r\n\r\n%s\r\n' % (b, k, v)).encode('utf-8'))
    for k, name, data in files:
        out.write(('--%s\r\nContent-Disposition: form-data; name="%s"; filename="%s"\r\n'
                   'Content-Type: application/octet-stream\r\n\r\n' % (b, k, name)).encode('utf-8'))
        out.write(data + b'\r\n')
    out.write(('--%s--\r\n' % b).encode())
    return 'multipart/form-data; boundary=' + b, out.getvalue()


class Rules(unittest.TestCase):
    def test_default_type(self):
        self.assertEqual(default_type([]), ('base', None))
        docs = [dict(id='b', type='base', uploaded='2026-01-01T00:00:00'),
                dict(id='r1', type='revision', of='b', uploaded='2026-02-01T00:00:00'),
                dict(id='co', type='change', uploaded='2026-03-01T00:00:00')]
        self.assertEqual(default_type(docs), ('revision', 'r1'))          # the newest of Base and its revisions
        self.assertEqual(default_type(docs[:1]), ('revision', 'b'))
        self.assertEqual(default_type(docs[2:]), ('base', None))          # a change order alone: no Base yet

    def test_labels(self):
        docs = [dict(id='co2', type='change', uploaded='4'), dict(id='r2', type='revision', uploaded='3'),
                dict(id='b', type='base', uploaded='1'), dict(id='r1', type='revision', uploaded='2'),
                dict(id='co1', type='change', uploaded='2')]
        self.assertEqual(labels(docs), {'b': 'Base', 'r1': 'R1', 'r2': 'R2', 'co1': 'CO1', 'co2': 'CO2'})

    def test_match_job(self):
        self.assertEqual(match_job(LIB, '2502-00123 estimate.xlsx')['id'], '0f0f0f0f0f0f')
        self.assertEqual(match_job(LIB, 'whatever.xlsm', 'SAMPLE tower retrofit - rev')['id'], 'a1b2c3d4e5f6')
        # the longest name the text holds wins: "Harbor Lab Phase 2" over "Harbor Lab"
        self.assertEqual(match_job(LIB, '04 - Harbor Lab Phase 2 controls.xlsx')['id'], '0f0f0f0f0f0f')
        self.assertEqual(match_job(LIB, 'Harbor Lab.xlsx')['id'], 'abcdefabcdef')
        self.assertIsNone(match_job(LIB, 'Depot north.xlsx'))              # one-word names only match exactly
        self.assertEqual(match_job(LIB, 'depot.xlsx')['id'], '123123123123')
        self.assertIsNone(match_job(LIB, 'estimate.xlsx', None))
        self.assertIsNone(match_job(LIB, 'Tower.xlsx', 'Sample Tower'))    # part of a name is not the job


class ApiBase(unittest.TestCase):
    """A scratch library and server.py on a free port (no tests of its own; test_estimate_checks.py uses it too)."""
    def setUp(self):
        self.lib = tempfile.mkdtemp()
        os.makedirs(os.path.join(self.lib, 'jobs'))
        with open(os.path.join(self.lib, 'jobs', 'index.json'), 'w', encoding='utf-8') as f:
            json.dump([dict(j, design_engineer='', sheets=1) for j in LIB], f)

        class Quiet(server.Handler):
            def log_message(self, *a):
                pass
        self.srv = ThreadingHTTPServer(('127.0.0.1', 0), Quiet)
        self.port = self.srv.server_address[1]
        self.saved = server.CFG
        server.CFG = dict(data_dir=self.lib, port=self.port, parts_tool=self.lib)
        routes.STORES.clear()
        threading.Thread(target=self.srv.serve_forever, daemon=True).start()

    def tearDown(self):
        self.srv.shutdown()
        self.srv.server_close()
        server.CFG = self.saved
        routes.STORES.clear()
        shutil.rmtree(self.lib, ignore_errors=True)

    def req(self, method, path, body=None, ctype=None, headers=None):
        c = http.client.HTTPConnection('127.0.0.1', self.port, timeout=10)
        hd = {'Host': f'localhost:{self.port}'}
        if ctype:
            hd['Content-Type'] = ctype
        hd.update(headers or {})
        c.request(method, path, body=body, headers=hd)
        r = c.getresponse()
        data = r.read()
        c.close()
        try:
            return r.status, json.loads(data)
        except ValueError:
            return r.status, data

    def upload(self, name, data, path='/api/estimating/estimates', **fields):
        ct, body = multipart(fields.items(), [('file', name, data)])
        return self.req('POST', path, body, ct)

    def put(self, eid, obj):
        return self.req('PUT', '/api/estimating/estimates/' + eid, json.dumps(obj).encode(), 'application/json')

    def folders(self, *sub):
        d = os.path.join(self.lib, 'estimating', *sub)
        return sorted(os.listdir(d)) if os.path.isdir(d) else []


class Api(ApiBase):
    # ---- upload ----
    def test_preview_prefills_job_and_stores_nothing(self):
        code, p = self.upload('anything.xlsm', make_old_estimate(), path='/api/estimating/estimates/preview')
        self.assertEqual(code, 200)
        self.assertEqual((p['template'], p['project'], p['estimator']), ('old', 'Sample Tower Retrofit', 'Q. Estimator'))
        self.assertEqual(p['job']['id'], 'a1b2c3d4e5f6')            # from the workbook's project name
        self.assertEqual((p['type'], p['of']), ('base', None))
        self.assertEqual(self.folders('estimates'), [])

    def test_upload_stores_source_parsed_and_state(self):
        data = make_old_estimate()
        code, s = self.upload('C:/fake/dir/old one.xlsm', data, job='a1b2c3d4e5f6')
        self.assertEqual(code, 201, s)
        eid = s['id']
        self.assertRegex(eid, r'^[0-9a-f]{16}$')
        self.assertEqual(self.folders('estimates'), [eid])
        d = os.path.join(self.lib, 'estimating', 'estimates', eid)
        self.assertEqual(sorted(os.listdir(d)), ['parsed.json', 'source.xlsm', 'state.json'])
        with open(os.path.join(d, 'source.xlsm'), 'rb') as f:
            self.assertEqual(f.read(), data)                          # an untouched copy
        with open(os.path.join(d, 'state.json'), encoding='utf-8') as f:
            st = json.load(f)
        self.assertEqual(st['file'], 'old one.xlsm')                  # base name only
        self.assertEqual((st['type'], st['of'], st['estimator']), ('base', None, 'Q. Estimator'))
        self.assertEqual(st['job'], dict(id='a1b2c3d4e5f6', number='2401-00017', name='Sample Tower Retrofit'))
        self.assertEqual(s['label'], 'Base')

    def test_client_cannot_choose_the_id(self):
        code, s = self.upload('x.xlsx', make_new_estimate(), id='0000000000000000')
        self.assertEqual(code, 201)
        self.assertNotEqual(s['id'], '0000000000000000')

    def test_second_document_defaults_to_revision_of_the_newest(self):
        b = self.upload('a.xlsm', make_old_estimate(), job='a1b2c3d4e5f6')[1]
        r1 = self.upload('b.xlsx', make_new_estimate(), job='a1b2c3d4e5f6')[1]
        self.assertEqual((r1['type'], r1['of'], r1['label']), ('revision', b['id'], 'R1'))
        r2 = self.upload('c.xlsx', make_new_estimate(), job='a1b2c3d4e5f6')[1]
        self.assertEqual((r2['type'], r2['of'], r2['label']), ('revision', r1['id'], 'R2'))
        co = self.upload('d.xlsx', make_new_estimate(), job='a1b2c3d4e5f6', type='change')[1]
        self.assertEqual((co['type'], co['of'], co['label']), ('change', None, 'CO1'))
        p = self.upload('e.xlsx', make_new_estimate(), path='/api/estimating/estimates/preview')[1]
        self.assertIsNone(p['job'])                                    # the 2026 template names no project
        code, err = self.upload('f.xlsx', make_new_estimate(), job='a1b2c3d4e5f6', type='revision', of=co['id'])
        self.assertEqual((code, err['error']), (400, 'bad-of'))         # a change order is not revised

    def test_rejects_non_workbooks(self):
        code, err = self.upload('notes.txt', b'hello')
        self.assertEqual((code, err['ok'], err['error']), (415, False, 'not-a-workbook'))
        code, err = self.upload('fake.xlsx', b'this is not a zip file')
        self.assertEqual((code, err['error']), (422, 'unreadable'))
        self.assertIn('estimate workbook', err['message'])
        o = io.BytesIO()
        with zipfile.ZipFile(o, 'w') as z:
            z.writestr('hello.txt', 'a zip, not a workbook')
        self.assertEqual(self.upload('zip.xlsm', o.getvalue())[0], 422)
        self.assertEqual(self.req('POST', '/api/estimating/estimates', b'{}', 'application/json')[0], 415)
        self.assertEqual(self.upload('a.xlsm', make_old_estimate(), job='nope')[1]['error'], 'unknown-job')
        self.assertEqual(self.folders('estimates'), [])

    def test_size_cap(self):
        ct, _ = multipart()
        hd = {'Content-Length': str(estimates.MAX_BYTES + 10 ** 6)}
        c = http.client.HTTPConnection('127.0.0.1', self.port, timeout=10)
        c.putrequest('POST', '/api/estimating/estimates', skip_host=True)
        c.putheader('Host', f'localhost:{self.port}')
        c.putheader('Content-Type', ct)
        c.putheader('Content-Length', hd['Content-Length'])
        c.endheaders()
        r = c.getresponse()
        self.assertEqual(r.status, 413)
        c.close()

    def test_cross_origin_writes_refused(self):
        ct, body = multipart((), [('file', 'a.xlsm', make_old_estimate())])
        code, _ = self.req('POST', '/api/estimating/estimates', body, ct, {'Origin': 'http://evil.example'})
        self.assertEqual(code, 403)
        eid = self.upload('a.xlsm', make_old_estimate())[1]['id']
        code, _ = self.req('DELETE', '/api/estimating/estimates/' + eid, headers={'Origin': 'http://evil.example'})
        self.assertEqual(code, 403)
        code, _ = self.req('PUT', '/api/estimating/estimates/' + eid, b'{}', 'application/json',
                           {'Origin': 'http://evil.example'})
        self.assertEqual(code, 403)
        self.assertEqual(self.folders('estimates'), [eid])

    # ---- list, one, re-open ----
    def test_home_list_newest_first_and_survives_restart(self):
        a = self.upload('a.xlsm', make_old_estimate(), job='a1b2c3d4e5f6')[1]
        self.upload('b.xlsx', make_new_estimate(), job='a1b2c3d4e5f6')
        nj = self.upload('Loose estimate.xlsx', make_new_estimate())[1]
        # make the job-less one older than the job's documents
        p = os.path.join(self.lib, 'estimating', 'estimates', nj['id'], 'state.json')
        with open(p, encoding='utf-8') as f:
            st = json.load(f)
        st['uploaded'] = '2000-01-01T00:00:00'
        with open(p, 'w', encoding='utf-8') as f:
            json.dump(st, f)
        routes.STORES.clear()                                          # a server restart: nothing kept in memory
        code, home = self.req('GET', '/api/estimating/estimates')
        self.assertEqual(code, 200)
        self.assertEqual([g['name'] for g in home], ['Sample Tower Retrofit', 'Loose estimate'])
        g = home[0]
        self.assertEqual((g['number'], g['estimator'], [d['label'] for d in g['docs']]),
                         ('2401-00017', 'Q. Estimator', ['Base', 'R1']))
        self.assertGreater(g['rows'], 0)
        self.assertEqual(g['checked'], 0)
        self.assertIsNone(home[1]['job'])
        code, one = self.req('GET', '/api/estimating/estimates/' + a['id'])
        self.assertEqual(code, 200)
        self.assertEqual(one['parsed']['template'], 'old')
        self.assertEqual(one['state']['id'], a['id'])
        self.assertEqual(self.req('GET', '/api/estimating/library')[1][0]['number'], '2401-00017')

    # ---- set job / type / estimator ----
    def test_attach_no_job_estimate_to_a_job(self):
        b = self.upload('a.xlsm', make_old_estimate(), job='a1b2c3d4e5f6')[1]
        nj = self.upload('later.xlsx', make_new_estimate())[1]
        self.assertEqual((nj['job'], nj['type']), (None, 'base'))
        code, s = self.put(nj['id'], {'job': 'a1b2c3d4e5f6'})
        self.assertEqual(code, 200, s)
        self.assertEqual((s['job']['number'], s['type'], s['of'], s['label']), ('2401-00017', 'revision', b['id'], 'R1'))
        code, s = self.put(nj['id'], {'type': 'change'})
        self.assertEqual((s['type'], s['of'], s['label']), ('change', None, 'CO1'))
        code, s = self.put(nj['id'], {'estimator': '  Someone Else '})
        self.assertEqual(s['estimator'], 'Someone Else')
        self.assertEqual(self.put(nj['id'], {'job': None})[1]['job'], None)
        self.assertEqual(self.put(nj['id'], {'id': 'x'})[0], 400)
        self.assertEqual(self.put(nj['id'], {'job': '../../etc'})[1]['error'], 'unknown-job')
        code, _ = self.req('PUT', '/api/estimating/estimates/' + nj['id'], b'{"job":null}', 'text/plain')
        self.assertEqual(code, 415)

    # ---- delete ----
    def test_delete_moves_to_trash(self):
        eid = self.upload('a.xlsm', make_old_estimate())[1]['id']
        code, out = self.req('DELETE', '/api/estimating/estimates/' + eid)
        self.assertEqual((code, out['ok']), (200, True))
        self.assertEqual(self.folders('estimates'), [])
        trash = self.folders('trash')
        self.assertEqual(len(trash), 1)
        self.assertTrue(trash[0].startswith(eid + '-'))
        self.assertTrue(os.path.isfile(os.path.join(self.lib, 'estimating', 'trash', trash[0], 'source.xlsm')))
        self.assertEqual(self.req('GET', '/api/estimating/estimates')[1], [])
        self.assertEqual(self.req('DELETE', '/api/estimating/estimates/' + eid)[0], 404)

    # ---- paths stay inside the data folder ----
    def test_path_escape_attempts(self):
        outside = os.path.join(self.lib, 'victim')
        os.makedirs(outside)
        with open(os.path.join(outside, 'state.json'), 'w') as f:
            json.dump({'id': 'victim'}, f)
        eid = self.upload('a.xlsm', make_old_estimate())[1]['id']
        for bad in ('..', '..%2F..%2Fvictim', '..%5C..%5Cvictim', '%2E%2E', 'C:%5Cwindows', eid.upper(),
                    eid + '%2F..', eid[:-1], '.new-' + eid):
            for method in ('GET', 'DELETE'):
                code, _ = self.req(method, '/api/estimating/estimates/' + bad)
                self.assertIn(code, (400, 404), (method, bad))
            self.assertIn(self.put(bad, {'estimator': 'x'})[0], (400, 404), bad)
        for bad in ('/api/estimating/estimates/../../victim', '/api/estimating/estimates/%2e%2e/%2e%2e/victim'):
            self.assertIn(self.req('DELETE', bad)[0], (400, 404), bad)
        self.assertTrue(os.path.isdir(outside))
        self.assertEqual(self.folders('estimates'), [eid])
        self.assertEqual(self.folders('trash'), [])
        # a file name with folders in it is stored as source.<ext>, its base name kept for display only
        s = self.upload('../../../evil.xlsm', make_old_estimate())[1]
        self.assertEqual(s['file'], 'evil.xlsm')
        self.assertFalse(os.path.exists(os.path.join(self.lib, 'evil.xlsm')))
        self.assertIsNone(estimates.Store(self.lib).folder('../' + eid))


if __name__ == '__main__':
    unittest.main()
