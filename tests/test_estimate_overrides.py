"""Overrides and comments (#102, DESIGN.md › Estimating › Overrides and comments): the state model
(estimating/overrides.py: apply, revert, add, remove, comments) on the synthetic workbooks, and the API through
server.py's handler: saved to state.json, surviving a restart, reverting cleanly, cross-origin and path-escape writes
refused, and the workbook never touched."""
import hashlib, io, json, os, sys, unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from test_estimates_api import ApiBase  # noqa: E402
from estimating import overrides as O, routes, workbook  # noqa: E402
from estimating.estimates import progress  # noqa: E402
from fixtures import make_new_estimate, make_old_estimate  # noqa: E402

BLOCK = 'pump skid'
P1 = 'pump skid::pump 1 s/s'                 # a point with a device (Relay…, qty 1), DO 1
SPEED = 'pump skid::pump 1 speed'
DEV = 'pump skid::device::ofx48'
FAN = 'widget fans::fan enable'


def new():
    return workbook.parse(io.BytesIO(make_new_estimate()))


def rows(view, bid):
    b = next(b for b in view['blocks'] if b['id'] == bid)
    return {r['id']: r for r in b['points'] + b['devices']}, b


class Model(unittest.TestCase):
    def setUp(self):
        self.p = new()
        self.ov = O.empty()

    def test_apply_overrides_fields_and_leaves_parsed_alone(self):
        before = json.dumps(self.p, sort_keys=True)
        O.set_fields(self.p, self.ov, P1, {'device': 'Relay DPDT', 'io.DO': 0, 'io.AO': 1, 'notes': 'moved'})
        O.set_fields(self.p, self.ov, BLOCK, {'name': 'Pump Skid A', 'qty': 3})
        v = O.apply(self.p, self.ov)
        r, b = rows(v, BLOCK)
        self.assertEqual((r[P1]['device'], r[P1]['io']['DO'], r[P1]['io']['AO'], r[P1]['notes']),
                         ('Relay DPDT', 0, 1, 'moved'))
        self.assertEqual((b['name'], b['qty']), ('Pump Skid A', 3))
        orig = rows(self.p, BLOCK)[1]
        self.assertEqual(b['io']['DO'], orig['io']['DO'] - 1)               # block totals recounted
        self.assertEqual(b['io']['AO'], orig['io']['AO'] + 1)
        self.assertEqual(json.dumps(self.p, sort_keys=True), before)       # the parsed workbook is untouched
        self.assertEqual(self.ov['fields'][P1], {'device': 'Relay DPDT', 'io.DO': 0, 'io.AO': 1, 'notes': 'moved'})

    def test_setting_the_estimate_value_drops_the_override(self):
        O.set_fields(self.p, self.ov, P1, {'device_qty': 2, 'name': 'Pump One S/S'})
        O.set_fields(self.p, self.ov, P1, {'device_qty': '1'})             # the estimate's 1: no longer overridden
        self.assertEqual(self.ov['fields'][P1], {'name': 'Pump One S/S'})
        O.set_fields(self.p, self.ov, P1, {'name': ' Pump 1 S/S '})
        self.assertNotIn(P1, self.ov['fields'])
        O.set_fields(self.p, self.ov, SPEED, {'device': ''})               # no device, as in the estimate
        self.assertEqual(self.ov['fields'], {})

    def test_revert_fields_and_all(self):
        O.set_fields(self.p, self.ov, P1, {'device': 'X', 'notes': 'n'})
        O.revert(self.p, self.ov, P1, ['device'])
        self.assertEqual(self.ov['fields'][P1], {'notes': 'n'})
        O.remove_row(self.p, self.ov, P1)
        O.revert(self.p, self.ov, P1)                                      # all: fields and the Removed mark
        self.assertEqual(self.ov, O.empty())
        self.assertEqual(O.apply(self.p, self.ov), O.apply(self.p, O.empty()))

    def test_add_row(self):
        rid = O.add_row(self.p, self.ov, BLOCK, 'point', {'name': 'Pump 2 Speed', 'io.AO': 1, 'device': 'VFD card'})
        self.assertTrue(rid.startswith(BLOCK + '::added::'))
        r, b = rows(O.apply(self.p, self.ov), BLOCK)
        self.assertTrue(r[rid]['added'])
        self.assertEqual((r[rid]['name'], r[rid]['io']['AO'], r[rid]['device']), ('Pump 2 Speed', 1, 'VFD card'))
        self.assertEqual(b['points'][-1]['id'], rid)                       # appended to the block's points
        self.assertEqual(b['io']['AO'], rows(self.p, BLOCK)[1]['io']['AO'] + 1)
        # an added row edits in place (no estimate value), and its whole revert deletes it, comments and check too
        O.set_fields(self.p, self.ov, rid, {'name': 'Pump 2 VFD'})
        self.assertEqual(self.ov['added'][0]['name'], 'Pump 2 VFD')
        self.assertNotIn(rid, self.ov['fields'])
        comments, checks = [], {rid: True}
        O.add_comment(self.p, self.ov, comments, rid, 'on the M-2 schedule')
        with self.assertRaises(O.Bad):
            O.revert(self.p, self.ov, rid, ['name'])
        O.revert(self.p, self.ov, rid, None, comments, checks)
        self.assertEqual((self.ov['added'], comments, checks), ([], [], {}))
        d = O.add_row(self.p, self.ov, BLOCK, 'device', {'name': 'Spare relay', 'qty': 2})
        self.assertEqual(rows(O.apply(self.p, self.ov), BLOCK)[0][d]['qty'], 2)
        self.assertEqual(rows(O.apply(self.p, self.ov), BLOCK)[1]['devices'][-1]['id'], d)

    def test_remove_and_restore(self):
        O.remove_row(self.p, self.ov, P1)
        v = O.apply(self.p, self.ov)
        r, b = rows(v, BLOCK)
        self.assertTrue(r[P1]['removed'])                                  # kept in place, flagged
        self.assertEqual(b['io']['DO'], rows(self.p, BLOCK)[1]['io']['DO'] - 1)
        n = progress(O.apply(self.p, O.empty()), {})['rows']
        self.assertEqual(progress(v, {P1: True})['rows'], n - 1)          # not counted, even if checked
        self.assertEqual(progress(v, {P1: True})['checked'], 0)
        O.restore_row(self.p, self.ov, P1)
        self.assertEqual(self.ov['removed'], {})
        rid = O.add_row(self.p, self.ov, BLOCK, 'device')
        O.remove_row(self.p, self.ov, rid)                                 # an added row is deleted outright
        self.assertEqual(self.ov['added'], [])
        with self.assertRaises(O.Bad):
            O.remove_row(self.p, self.ov, BLOCK)

    def test_refusals(self):
        for target, vals in ((P1, {'qty': 1}), (DEV, {'device': 'x'}), (BLOCK, {'notes': 'x'}), ('nope', {'name': 'x'}),
                             (P1, {'name': ''}), (P1, {'io.AI': -1}), (P1, {'io.AI': 'lots'}), (P1, {'io.XX': 1}),
                             (P1, {'notes': 'x' * 600}), (P1, {}), (P1, {'device': 3})):
            with self.assertRaises(O.Bad, msg=(target, vals)):
                O.set_fields(self.p, self.ov, target, vals)
        with self.assertRaises(O.Bad):
            O.add_row(self.p, self.ov, P1, 'point')                        # rows go in blocks
        with self.assertRaises(O.Bad):
            O.add_row(self.p, self.ov, BLOCK, 'gizmo')
        self.assertEqual(self.ov, O.empty())

    def test_insert_rows_above_and_below(self):
        """Insert row above / below (the viewer's row menu, 2026-12-18): a blank row right where it was asked for."""
        pts = lambda: [r['id'] for r in rows(O.apply(self.p, self.ov), BLOCK)[1]['points']]
        devs = lambda: [r['id'] for r in rows(O.apply(self.p, self.ov), BLOCK)[1]['devices']]
        P0 = pts()
        below = O.add_row(self.p, self.ov, BLOCK, after=P1)            # kind from the row: a point
        self.assertEqual(pts().index(below), P0.index(P1) + 1)
        a = self.ov['added'][0]
        self.assertEqual((a['kind'], a['name'], a['device'], a['io.AI']), ('point', '', None, None))   # blank
        top = O.add_row(self.p, self.ov, BLOCK, before=P0[0])          # above the first row: the top
        self.assertEqual(pts()[0], top)
        above = O.add_row(self.p, self.ov, BLOCK, before=below)        # above an added row
        self.assertEqual(pts()[pts().index(below) - 1], above)
        end = O.add_row(self.p, self.ov, BLOCK, 'point')               # no position: the end
        self.assertEqual(pts()[-1], end)
        self.assertEqual([r for r in pts() if '::added::' not in r], P0)   # the estimate's rows keep their order
        d = O.add_row(self.p, self.ov, BLOCK, before=DEV)              # a device row goes in the device list
        self.assertEqual((self.ov['added'][-1]['kind'], devs().index(d)), ('device', devs().index(DEV) - 1))
        # the blank name can be set, and stays allowed on an added row; not on an estimate row
        O.set_fields(self.p, self.ov, below, {'name': 'Pump 1 Alarm'})
        O.set_fields(self.p, self.ov, below, {'name': ''})
        with self.assertRaises(O.Bad):
            O.set_fields(self.p, self.ov, P1, {'name': ''})
        # deleting an added row: the rows placed after it keep their place
        mid = O.add_row(self.p, self.ov, BLOCK, after=below)
        nxt = O.add_row(self.p, self.ov, BLOCK, after=mid)
        before_del = pts()
        O.remove_row(self.p, self.ov, mid)
        self.assertEqual(pts(), [r for r in before_del if r != mid])
        self.assertEqual(pts().index(nxt), pts().index(below) + 1)
        # refused: a block or another block's row as the anchor, a kind that isn't the row's, both after and before
        for kw in (dict(after=BLOCK), dict(after=FAN), dict(after='nope'), dict(kind='device', after=P1),
                   dict(after=P1, before=SPEED)):
            with self.assertRaises(O.Bad, msg=kw):
                O.add_row(self.p, self.ov, BLOCK, **kw)

    def test_old_template_fields(self):
        p = workbook.parse(io.BytesIO(make_old_estimate()))
        self.assertNotIn('io.RNET', O.fields('point', p['io_types']))
        with self.assertRaises(O.Bad):
            O.set_fields(p, O.empty(), FAN, {'io.RNET': 1})

    def test_comments(self):
        comments = []
        c = O.add_comment(self.p, self.ov, comments, P1, '  DO is really an AO ', 'Mech sheet M-2', '2026-12-01')
        self.assertEqual((c['text'], c['source'], c['date'], c['target']), ('DO is really an AO', 'Mech sheet M-2',
                                                                          '2026-12-01', P1))
        b = O.add_comment(self.p, self.ov, comments, BLOCK, 'whole skid by others')
        self.assertRegex(b['date'], r'^\d{4}-\d{2}-\d{2}$')                # today
        O.edit_comment(comments, c['id'], {'source': ''})
        self.assertEqual(comments[0]['source'], '')
        for bad in (dict(target='nope', text='x'), dict(target=P1, text=' '), dict(target=P1, text='x', date='12/1/26'),
                    dict(target=P1, text='x', date='2026-02-30')):
            with self.assertRaises(O.Bad, msg=bad):
                O.add_comment(self.p, self.ov, comments, bad['target'], bad['text'], None, bad.get('date'))
        O.delete_comment(comments, c['id'])
        self.assertEqual([x['id'] for x in comments], [b['id']])
        with self.assertRaises(O.Bad):
            O.delete_comment(comments, c['id'])


class Api(ApiBase):
    def add_new(self):
        code, s = self.upload('new.xlsx', make_new_estimate(), job='a1b2c3d4e5f6')
        self.assertEqual(code, 201, s)
        return s['id']

    def send(self, method, eid, sub, obj=None, headers=None):
        body = json.dumps(obj).encode() if obj is not None else None
        return self.req(method, '/api/estimating/estimates/%s/%s' % (eid, sub), body,
                        'application/json' if body is not None else None, headers)

    def stored(self, eid):
        with open(os.path.join(self.lib, 'estimating', 'estimates', eid, 'state.json'), encoding='utf-8') as f:
            return json.load(f)

    def source_hash(self, eid):
        with open(os.path.join(self.lib, 'estimating', 'estimates', eid, 'source.xlsx'), 'rb') as f:
            return hashlib.sha256(f.read()).hexdigest()

    def test_override_add_remove_comment_survive_restart_and_revert(self):
        eid = self.add_new()
        src = self.source_hash(eid)
        rows0 = self.req('GET', '/api/estimating/estimates/' + eid)[1]['progress']['rows']
        code, out = self.send('PUT', eid, 'overrides', {'target': P1, 'set': {'device': 'Relay DPDT', 'io.DO': 2}})
        self.assertEqual(code, 200, out)
        self.assertEqual(out['overrides']['fields'][P1], {'device': 'Relay DPDT', 'io.DO': 2})
        code, out = self.send('PUT', eid, 'overrides', {'target': BLOCK, 'set': {'qty': 4}})
        self.assertEqual(code, 200, out)
        code, out = self.send('POST', eid, 'overrides', {'block': BLOCK, 'kind': 'point', 'set': {'name': 'Pump 3 S/S'}})
        self.assertEqual(code, 201, out)
        rid = out['row']
        self.assertEqual(out['progress']['rows'], rows0 + 1)
        code, out = self.send('PUT', eid, 'overrides', {'target': SPEED, 'removed': True})
        self.assertEqual((code, out['progress']['rows']), (200, rows0))
        code, out = self.send('POST', eid, 'comments', {'target': P1, 'text': 'per M-2', 'source': 'Mech M-2 p4'})
        self.assertEqual(code, 201, out)
        cid = out['comment']['id']
        code, out = self.send('POST', eid, 'comments', {'target': rid, 'text': 'new on the schedule'})
        self.assertEqual(code, 201, out)
        # the added row is checkable like any other
        code, out = self.req('PUT', '/api/estimating/estimates/%s/checks' % eid,
                             json.dumps({'checks': {rid: True}}).encode(), 'application/json')
        self.assertEqual(code, 200, out)

        routes.STORES.clear()                                          # a server restart: nothing kept in memory
        st = self.req('GET', '/api/estimating/estimates/' + eid)[1]['state']
        self.assertEqual(st, self.stored(eid))
        self.assertEqual(st['overrides']['fields'], {P1: {'device': 'Relay DPDT', 'io.DO': 2}, BLOCK: {'qty': 4}})
        self.assertEqual([a['id'] for a in st['overrides']['added']], [rid])
        self.assertEqual(list(st['overrides']['removed']), [SPEED])
        self.assertEqual(len(st['comments']), 2)
        self.assertEqual(st['checks'], {rid: True})

        code, out = self.send('PUT', eid, 'comments/' + cid, {'text': 'per M-2, rev B'})
        self.assertEqual((code, out['comment']['text']), (200, 'per M-2, rev B'))
        # revert everything: one field, then whole targets; the added row goes with its comment and check
        self.assertEqual(self.send('PUT', eid, 'overrides', {'target': P1, 'revert': ['io.DO']})[1]['overrides']
                         ['fields'][P1], {'device': 'Relay DPDT'})
        for t in (P1, BLOCK, SPEED, rid):
            code, out = self.send('PUT', eid, 'overrides', {'target': t, 'revert': 'all'})
            self.assertEqual(code, 200, (t, out))
        self.assertEqual(self.send('DELETE', eid, 'comments/' + cid)[0], 200)
        st = self.stored(eid)
        self.assertEqual((st['overrides'], st['comments'], st['checks']), (O.empty(), [], {}))
        self.assertEqual(self.req('GET', '/api/estimating/estimates/' + eid)[1]['progress']['rows'], rows0)
        self.assertEqual(self.source_hash(eid), src)                   # the workbook is never edited

    def test_insert_a_row_below_through_the_api(self):
        eid = self.add_new()
        code, out = self.send('POST', eid, 'overrides', {'block': BLOCK, 'after': P1})
        self.assertEqual(code, 201, out)
        rid = out['row']
        one = self.req('GET', '/api/estimating/estimates/' + eid)[1]
        a = one['state']['overrides']['added'][0]
        self.assertEqual((a['id'], a['after'], a['kind'], a['name']), (rid, P1, 'point', ''))
        code, out = self.send('POST', eid, 'overrides', {'block': BLOCK, 'before': DEV})
        self.assertEqual(code, 201, out)
        self.assertEqual(self.stored(eid)['overrides']['added'][1]['kind'], 'device')

    def test_bad_requests(self):
        eid = self.add_new()
        for method, sub, body, want in (
                ('PUT', 'overrides', {'target': 'nope', 'set': {'name': 'x'}}, 400),
                ('PUT', 'overrides', {'target': P1, 'set': {'qty': 1}}, 400),
                ('PUT', 'overrides', {'target': P1, 'set': {'name': 'x'}, 'removed': True}, 400),
                ('PUT', 'overrides', {'target': P1, 'removed': 'yes'}, 400),
                ('PUT', 'overrides', [P1], 400),
                ('POST', 'overrides', {'block': P1, 'kind': 'point'}, 400),
                ('POST', 'overrides', {'block': BLOCK, 'after': FAN}, 400),
                ('POST', 'overrides', {'block': BLOCK, 'kind': 'point', 'at': 2}, 400),
                ('POST', 'comments', {'target': P1, 'text': ''}, 400),
                ('POST', 'comments', {'target': P1, 'text': 'x', 'by': 'me'}, 400),
                ('PUT', 'comments/0123abcd', {'text': 'x'}, 404),
                ('DELETE', 'comments/0123abcd', None, 404),
                ('PUT', 'comments', {'text': 'x'}, 404),
                ('DELETE', 'overrides', None, 404)):
            code, out = self.send(method, eid, sub, body)
            self.assertEqual(code, want, (method, sub, body, out))
        code, _ = self.req('PUT', '/api/estimating/estimates/%s/overrides' % eid,
                           json.dumps({'target': P1, 'set': {'name': 'x'}}).encode(), 'text/plain')
        self.assertEqual(code, 415)
        self.assertEqual(self.send('PUT', '0123456789abcdef', 'overrides', {'target': P1, 'set': {'name': 'x'}})[0], 404)
        st = self.stored(eid)
        self.assertEqual((st['overrides'], st['comments']), ({}, []))   # nothing written (an older state's {} kept)

    def test_cross_origin_refused(self):
        eid = self.add_new()
        cid = self.send('POST', eid, 'comments', {'target': P1, 'text': 'mine'})[1]['comment']['id']
        before = self.stored(eid)
        for origin in ('http://evil.example', 'http://localhost:1', 'null'):
            hd = {'Origin': origin}
            self.assertEqual(self.send('PUT', eid, 'overrides', {'target': P1, 'set': {'name': 'x'}}, hd)[0], 403)
            self.assertEqual(self.send('POST', eid, 'overrides', {'block': BLOCK, 'kind': 'point'}, hd)[0], 403)
            self.assertEqual(self.send('POST', eid, 'comments', {'target': P1, 'text': 'x'}, hd)[0], 403)
            self.assertEqual(self.send('PUT', eid, 'comments/' + cid, {'text': 'x'}, hd)[0], 403)
            self.assertEqual(self.send('DELETE', eid, 'comments/' + cid, None, hd)[0], 403)
        self.assertEqual(self.send('PUT', eid, 'overrides', {'target': P1, 'set': {'name': 'x'}},
                                   {'Host': 'evil.example'})[0], 403)
        self.assertEqual(self.stored(eid), before)
        code, _ = self.send('PUT', eid, 'overrides', {'target': P1, 'set': {'name': 'x'}},
                            {'Origin': 'http://localhost:%d' % self.port})
        self.assertEqual(code, 200)

    def test_path_escape_attempts(self):
        outside = os.path.join(self.lib, 'victim')
        os.makedirs(outside)
        victim = os.path.join(outside, 'state.json')
        with open(victim, 'w') as f:
            json.dump({'id': 'victim', 'overrides': {}, 'comments': []}, f)
        eid = self.add_new()
        cid = self.send('POST', eid, 'comments', {'target': P1, 'text': 'mine'})[1]['comment']['id']
        before = self.stored(eid)
        bads = ('..', '..%2F..%2Fvictim', '..%5C..%5Cvictim', '%2E%2E', 'C:%5Cwindows', eid.upper(), eid[:-1],
                '.new-' + eid, '../victim', '..\\victim', eid + '/..', eid + '%2F..%2F..%2Fvictim')
        for bad in bads:
            self.assertIn(self.send('PUT', bad, 'overrides', {'target': P1, 'set': {'name': 'x'}})[0], (400, 404), bad)
            self.assertIn(self.send('POST', bad, 'comments', {'target': P1, 'text': 'x'})[0], (400, 404), bad)
            self.assertIn(self.send('DELETE', bad, 'comments/' + cid)[0], (400, 404), bad)
        for sub in ('comments/..', 'comments/..%2F..%2Fstate', 'comments/%2e%2e', 'comments/' + cid + '/..',
                    'comments/../../victim', 'overrides/..', 'overrides/../../victim'):
            for method in ('PUT', 'DELETE'):
                code, _ = self.send(method, eid, sub, {'text': 'x'} if method == 'PUT' else None)
                self.assertIn(code, (400, 404), (method, sub))
        for path in ('/api/estimating/estimates/../../victim/overrides', '/api/estimating/estimates/%2e%2e/victim/comments'):
            code, _ = self.req('POST', path, json.dumps({'target': P1, 'text': 'x'}).encode(), 'application/json')
            self.assertIn(code, (400, 404), path)
        with open(victim) as f:
            self.assertEqual(json.load(f), {'id': 'victim', 'overrides': {}, 'comments': []})
        self.assertEqual(self.stored(eid), before)


if __name__ == '__main__':
    unittest.main()
