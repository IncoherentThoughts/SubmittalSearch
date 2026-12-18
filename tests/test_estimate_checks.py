"""The estimate viewer's checklist (#101, DESIGN.md › Estimating › Layout): PUT /api/estimating/estimates/<id>/checks
through server.py's handler on a scratch data folder, the progress rule (Not priced blocks), and that checks survive a
server restart and show on the home list."""
import json, os, sys, unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from test_estimates_api import ApiBase  # noqa: E402
from estimating import routes  # noqa: E402
from estimating.estimates import block_rows, progress  # noqa: E402
from fixtures import make_new_estimate, make_old_estimate  # noqa: E402

FANS = 'widget fans::fan enable', 'widget fans::fan status', 'widget fans::additional points'
FAN_DEVS = ('widget fans::device::disconnect controls', 'widget fans::device::current switch (30-60-120a)',
            'widget fans::device::of253a-e2', 'widget fans::device::area comm run')
GIZMO = 'spare gizmos::gizmo status'          # a row of the old fixture's Not priced block


class Rule(unittest.TestCase):
    def test_not_priced_blocks_count_only_once_checked(self):
        parsed = dict(blocks=[dict(id='a', points=[dict(id='a::1'), dict(id='a::2')], devices=[dict(id='a::d')]),
                              dict(id='np', not_priced=True, points=[dict(id='np::1')], devices=[dict(id='np::d')])])
        self.assertEqual(block_rows(parsed['blocks'][0]), ['a::1', 'a::2', 'a::d'])
        p = progress(parsed, {})
        self.assertEqual((p['checked'], p['rows']), (0, 3))
        self.assertEqual(p['blocks'], {'a': [0, 3, True], 'np': [0, 2, False]})
        p = progress(parsed, {'a::1': True, 'np::1': True, 'gone::row': True})
        self.assertEqual((p['checked'], p['rows']), (2, 5))          # np now counts; a row that's gone doesn't
        self.assertEqual(p['blocks']['np'], [1, 2, True])


class Checks(ApiBase):
    def check(self, eid, checks, headers=None, ctype='application/json'):
        body = json.dumps({'checks': checks}).encode()
        return self.req('PUT', '/api/estimating/estimates/%s/checks' % eid, body, ctype, headers)

    def add_old(self, **kw):
        code, s = self.upload('old.xlsm', make_old_estimate(), **kw)
        self.assertEqual(code, 201, s)
        return s['id']

    def test_check_and_uncheck_rows(self):
        eid = self.add_old(job='a1b2c3d4e5f6')
        code, out = self.check(eid, {FANS[0]: True, FANS[1]: True, FAN_DEVS[0]: True})
        self.assertEqual(code, 200, out)
        self.assertEqual(out['checks'], {FANS[0]: True, FANS[1]: True, FAN_DEVS[0]: True})
        self.assertEqual(out['progress']['blocks']['widget fans'], [3, 7, True])
        self.assertEqual((out['progress']['checked'], out['progress']['rows']), (3, 7))
        # unchecking drops the row; the rest stay
        code, out = self.check(eid, {FANS[1]: False})
        self.assertEqual(code, 200, out)
        self.assertEqual(sorted(out['checks']), [FAN_DEVS[0], FANS[0]])
        # the stored state and GET agree
        code, one = self.req('GET', '/api/estimating/estimates/' + eid)
        self.assertEqual(one['state']['checks'], out['checks'])
        self.assertEqual(one['progress'], out['progress'])
        self.assertEqual((one['summary']['checked'], one['summary']['rows']), (2, 7))

    def test_a_whole_block_at_once_and_not_priced(self):
        eid = self.add_old()
        code, out = self.check(eid, {i: True for i in FANS + FAN_DEVS})
        self.assertEqual(out['progress']['blocks']['widget fans'], [7, 7, True])
        self.assertEqual((out['progress']['checked'], out['progress']['rows']), (7, 7))
        # checking a row of the Not priced block brings that block into progress
        code, out = self.check(eid, {GIZMO: True})
        self.assertEqual(code, 200, out)
        self.assertEqual(out['progress']['blocks']['spare gizmos'], [1, 3, True])
        self.assertEqual((out['progress']['checked'], out['progress']['rows']), (8, 10))

    def test_home_list_and_restart_keep_the_checks(self):
        eid = self.add_old(job='a1b2c3d4e5f6')
        self.check(eid, {FANS[0]: True, FANS[2]: True})
        # a change order keeps its own checks (a revision would share Base's: tests/test_estimate_revisions.py)
        new = self.upload('new.xlsx', make_new_estimate(), job='a1b2c3d4e5f6', type='change')[1]['id']
        code, out = self.check(new, {'pump skid::pump 1 s/s': True, 'pump skid::device::ofx48': True})
        self.assertEqual(code, 200, out)
        routes.STORES.clear()                                         # a server restart: nothing kept in memory
        code, home = self.req('GET', '/api/estimating/estimates')
        g = home[0]
        docs = {d['id']: d for d in g['docs']}
        self.assertEqual((docs[eid]['checked'], docs[eid]['rows']), (2, 7))
        self.assertEqual(docs[new]['checked'], 2)
        self.assertEqual((g['checked'], g['rows']), (4, 7 + docs[new]['rows']))   # the job's progress: both documents
        with open(os.path.join(self.lib, 'estimating', 'estimates', eid, 'state.json'), encoding='utf-8') as f:
            self.assertEqual(json.load(f)['checks'], {FANS[0]: True, FANS[2]: True})

    def test_bad_bodies_refused_and_nothing_written(self):
        eid = self.add_old()
        for body in ({'checks': {'widget fans::nope': True}}, {'checks': {FANS[0]: 1}}, {'checks': {}},
                     {'checks': [FANS[0]]}, {'checks': {FANS[0]: True}, 'estimator': 'x'}, [FANS[0]]):
            code, out = self.req('PUT', '/api/estimating/estimates/%s/checks' % eid, json.dumps(body).encode(),
                                 'application/json')
            self.assertEqual(code, 400, body)
            self.assertFalse(out['ok'])
        self.assertEqual(self.check(eid, {FANS[0]: True}, ctype='text/plain')[0], 415)
        code, _ = self.req('PUT', '/api/estimating/estimates/%s/checks' % eid, b'{not json', 'application/json')
        self.assertEqual(code, 400)
        self.assertEqual(self.req('GET', '/api/estimating/estimates/' + eid)[1]['state']['checks'], {})
        self.assertEqual(self.check('0123456789abcdef', {FANS[0]: True})[0], 404)
        self.assertEqual(self.req('PUT', '/api/estimating/estimates/%s/nothing' % eid, b'{}', 'application/json')[0], 404)

    def test_cross_origin_refused(self):
        eid = self.add_old()
        for origin in ('http://evil.example', 'http://localhost:1', 'null'):
            code, _ = self.check(eid, {FANS[0]: True}, {'Origin': origin})
            self.assertEqual(code, 403, origin)
        code, _ = self.check(eid, {FANS[0]: True}, {'Host': 'evil.example'})
        self.assertEqual(code, 403)
        self.assertEqual(self.req('GET', '/api/estimating/estimates/' + eid)[1]['state']['checks'], {})
        # the page's own origin is fine
        code, _ = self.check(eid, {FANS[0]: True}, {'Origin': 'http://localhost:%d' % self.port})
        self.assertEqual(code, 200)

    def test_path_escape_attempts(self):
        outside = os.path.join(self.lib, 'victim')
        os.makedirs(outside)
        victim = os.path.join(outside, 'state.json')
        with open(victim, 'w') as f:
            json.dump({'id': 'victim', 'checks': {}}, f)
        eid = self.add_old()
        for bad in ('..', '..%2F..%2Fvictim', '..%5C..%5Cvictim', '%2E%2E', 'C:%5Cwindows', eid.upper(), eid[:-1],
                    '.new-' + eid, '../victim', '..\\victim', eid + '/..', eid + '%2F..%2F..%2Fvictim'):
            code, _ = self.check(bad, {FANS[0]: True})
            self.assertIn(code, (400, 404), bad)
        for path in ('/api/estimating/estimates/../../victim/checks', '/api/estimating/estimates/%2e%2e/victim/checks',
                     '/api/estimating/estimates/%s/../checks' % eid):
            code, _ = self.req('PUT', path, json.dumps({'checks': {FANS[0]: True}}).encode(), 'application/json')
            self.assertIn(code, (400, 404), path)
        with open(victim) as f:
            self.assertEqual(json.load(f), {'id': 'victim', 'checks': {}})
        self.assertEqual(self.req('GET', '/api/estimating/estimates/' + eid)[1]['state']['checks'], {})


class Complete(ApiBase):
    """The home list's Mark completed / Reset (2026-12-18): PUT /api/estimating/estimates/<id>/progress {done}."""
    check, add_old = Checks.check, Checks.add_old

    def done(self, eid, done, headers=None, body=None):
        body = json.dumps({'done': done} if body is None else body).encode()
        return self.req('PUT', '/api/estimating/estimates/%s/progress' % eid, body, 'application/json', headers)

    def test_mark_completed_then_reset_the_whole_job(self):
        eid = self.add_old(job='a1b2c3d4e5f6')
        co = self.upload('new.xlsx', make_new_estimate(), job='a1b2c3d4e5f6', type='change')[1]['id']
        self.check(eid, {FANS[0]: True})
        code, out = self.done(co, True)                                # any document of the job marks all of it
        self.assertEqual(code, 200, out)
        self.assertEqual(sorted(d['id'] for d in out['docs']), sorted([eid, co]))
        self.assertTrue(all(d['checked'] == d['rows'] > 0 for d in out['docs']), out)
        g = self.req('GET', '/api/estimating/estimates')[1][0]
        self.assertEqual(g['checked'], g['rows'])                      # 100%
        st = self.req('GET', '/api/estimating/estimates/' + eid)[1]['state']
        self.assertNotIn(GIZMO, st['checks'])                          # a Not priced block stays out
        self.assertEqual(set(st['checks']), set(FANS + FAN_DEVS))
        code, out = self.done(eid, False)
        self.assertEqual(code, 200, out)
        self.assertTrue(all(d['checked'] == 0 for d in out['docs']), out)
        routes.STORES.clear()
        g = self.req('GET', '/api/estimating/estimates')[1][0]
        self.assertEqual(g['checked'], 0)
        for i in (eid, co):
            self.assertEqual(self.req('GET', '/api/estimating/estimates/' + i)[1]['state']['checks'], {})

    def test_a_not_priced_block_already_started_is_completed_too(self):
        eid = self.add_old()                                           # no job: this estimate alone
        self.check(eid, {GIZMO: True})
        out = self.done(eid, True)[1]
        self.assertEqual(out['docs'], [dict(id=eid, checked=10, rows=10)])

    def test_only_the_job_of_the_estimate(self):
        a = self.add_old(job='a1b2c3d4e5f6')
        b = self.add_old()
        self.done(a, True)
        self.assertEqual(self.req('GET', '/api/estimating/estimates/' + b)[1]['state']['checks'], {})

    def test_bad_requests(self):
        eid = self.add_old()
        for body in ({'done': 'yes'}, {}, {'done': True, 'x': 1}, [True]):
            code, out = self.done(eid, None, body=body)
            self.assertEqual(code, 400, body)
        self.assertEqual(self.done('0123456789abcdef', True)[0], 404)
        self.assertEqual(self.done('..', True)[0], 404)
        for origin in ('http://evil.example', 'null'):
            self.assertEqual(self.done(eid, True, {'Origin': origin})[0], 403)
        self.assertEqual(self.req('GET', '/api/estimating/estimates/' + eid)[1]['state']['checks'], {})


if __name__ == '__main__':
    unittest.main()
