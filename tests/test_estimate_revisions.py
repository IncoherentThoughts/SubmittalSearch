"""Revisions and change orders against Base (#103, DESIGN.md › Estimating › Several documents per job, E13 E18 E19):
the diff by stable id (estimating/revisions.py) on synthetic Base / revision / change-order workbooks built from
tests/fixtures.py, and the shared checklist through server.py's handler: one checklist for Base and its revisions,
carried over on a revision upload (changed rows unchecked and marked, what didn't match listed), change orders on their
own, documents moving between chains, and the Base deleted."""
import io, json, os, sys, unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from test_estimates_api import ApiBase  # noqa: E402
from estimating import revisions as R, workbook  # noqa: E402
from fixtures import make_new_estimate  # noqa: E402

JOB = 'a1b2c3d4e5f6'
SKID = 'pump skid'
SS, STATUS, SPEED, FLOW = (SKID + '::pump 1 s/s', SKID + '::pump 1 status', SKID + '::pump 1 speed',
                           SKID + '::loop flow')
FLOW_DEV, NEW_PT = SKID + '::device::flow meter', SKID + '::pump 2 status'
COIL = 'future coils::coil valve'
SWITCH = 'Current Switch (30-60-120A)'


def revision(row, clear, io):
    """R1 of the fixture: the skid goes to 3 units, a device changes, a point goes and one comes, Future Coils goes and
    a Booster Fan comes."""
    io['B3'] = 3
    row(5, 'Pump 1 Status', ai=1, qty=1, dev=SWITCH)
    clear(8)
    row(15, 'Pump 2 Status', ai=1)
    for r in (19, 20, 21):
        clear(r)
    row(27, 'Booster Fan', mark='x')
    io['B27'] = 1
    row(28, 'Fan Status', di=1, qty=1, dev=SWITCH)


def change_order(row, clear, io):
    """CO1: two more skid points, and a new Exhaust Fan."""
    for r in range(3, 60):
        clear(r)
    row(3, 'Pump Skid', mark='x')
    row(4, 'Pump 3 S/S', do=1, qty=1, dev='Relay In Box (SPDT) 120VAC')
    row(5, 'Pump 3 Status', ai=1, qty=1, dev=SWITCH)
    row(10, 'Exhaust Fan', mark='x')
    io['B10'] = 2
    row(11, 'EF Status', di=1, qty=1, dev=SWITCH)


def parse(edit=None):
    return workbook.parse(io.BytesIO(make_new_estimate(edit)))


class Diff(unittest.TestCase):
    def test_revision_against_base(self):
        d = R.diff(parse(), parse(revision))
        self.assertEqual(d['blocks']['added'], [dict(id='booster fan', name='Booster Fan', qty=1, pts=1)])
        self.assertEqual([b['id'] for b in d['blocks']['removed']], ['future coils'])
        self.assertEqual(d['blocks']['changed'], {SKID: {'qty': [2, 3]}})
        self.assertEqual(d['rows']['changed'], {STATUS: {'device': ['Current Transducer (30-60-120A', SWITCH]}})
        self.assertEqual(d['rows']['added'], {NEW_PT: dict(block=SKID, name='Pump 2 Status', pt=True)})
        self.assertEqual(sorted(d['rows']['removed']), [FLOW_DEV, FLOW])
        self.assertEqual(d['rows']['removed'][FLOW], dict(block=SKID, name='Loop Flow', pt=True))
        self.assertEqual(d['blocks']['pts'], {SKID: 8, 'booster fan': 1})

    def test_same_workbook_has_no_differences(self):
        d = R.diff(parse(), parse())
        self.assertEqual((d['blocks']['added'], d['blocks']['removed'], d['blocks']['changed']), ([], [], {}))
        self.assertEqual(d['rows'], dict(added={}, removed={}, changed={}))

    def test_ids_ignore_case_and_spacing_and_counts_compare_as_numbers(self):
        def edit(row, clear, io):
            row(4, 'PUMP 1   s/s', do='1', qty=1, dev='Relay In Box (SPDT) 120VAC')   # '1' typed as text
            row(9, 'chiller integration', tpi=1, rnet=2, ai=0)                       # a 0 where there was a blank
        d = R.diff(parse(), parse(edit))
        self.assertEqual(d['rows'], dict(added={}, removed={}, changed={}))

    def test_change_order_against_base(self):
        d = R.diff(parse(), parse(change_order))
        self.assertEqual(d['blocks']['pts'][SKID], 2)                       # one chip on the Base block: +2 pts
        self.assertNotIn(SKID, [b['id'] for b in d['blocks']['added']])
        self.assertEqual(d['blocks']['added'], [dict(id='exhaust fan', name='Exhaust Fan', qty=2, pts=1)])

    def test_current_documents_count_once(self):
        docs = [dict(id='b', type='base', uploaded='1'), dict(id='r1', type='revision', uploaded='2'),
                dict(id='co', type='change', uploaded='3')]
        self.assertEqual(R.current(docs), {'r1', 'co'})
        self.assertEqual(R.current(docs[:1]), {'b'})


class Carry(unittest.TestCase):
    def test_carry_unchecks_changed_rows_settles_overrides_and_lists_unmatched(self):
        base, rev = parse(), parse(revision)
        sh = dict(checks={SS: True, STATUS: True, FLOW: True, COIL: True},
                  overrides=dict(fields={STATUS: {'device': SWITCH}, SPEED: {'notes': 'n'}}, added=[], removed={}),
                  comments=[dict(id='c1', target=FLOW, text='t')])
        rep = R.carry(sh, base, rev, 'rev1')
        self.assertEqual(rep['rechecked'], [STATUS])
        self.assertEqual(sh['checks'], {SS: True, FLOW: True, COIL: True})   # unmatched ones are kept for Base
        self.assertEqual(sh['recheck'], {STATUS: 'rev1'})
        self.assertEqual(rep['settled'], 1)                                 # the revision now says what was overridden
        self.assertEqual(sh['overrides']['fields'], {SPEED: {'notes': 'n'}})
        self.assertEqual(rep['checks'], 1)
        self.assertEqual([(u['id'], u['name'], u['block'], u['what']) for u in rep['unmatched']],
                         [(FLOW, 'Loop Flow', 'Pump Skid', ['check', 'comment']),
                          (COIL, 'Coil Valve', 'Future Coils', ['check'])])

    def test_merge(self):
        into = dict(checks={SS: True}, overrides=dict(fields={SS: {'notes': 'a'}}, added=[], removed={}), comments=[])
        src = dict(checks={STATUS: True}, overrides=dict(fields={SS: {'notes': 'b', 'device': 'X'}}, added=[],
                                                         removed={FLOW: 't'}), comments=[dict(id='c1', target=SS)])
        R.merge(into, src)
        self.assertEqual(into['checks'], {SS: True, STATUS: True})
        self.assertEqual(into['overrides']['fields'], {SS: {'notes': 'a', 'device': 'X'}})   # the chain's wins
        self.assertEqual(into['overrides']['removed'], {FLOW: 't'})
        self.assertEqual(len(into['comments']), 1)
        self.assertEqual((src['checks'], src['comments']), ({}, []))


class Shared(ApiBase):
    def add(self, edit=None, name='est.xlsx', **kw):
        code, s = self.upload(name, make_new_estimate(edit), **kw)
        self.assertEqual(code, 201, s)
        return s

    def check(self, eid, checks):
        return self.req('PUT', '/api/estimating/estimates/%s/checks' % eid, json.dumps({'checks': checks}).encode(),
                        'application/json')

    def one(self, eid):
        code, out = self.req('GET', '/api/estimating/estimates/' + eid)
        self.assertEqual(code, 200, out)
        return out

    def stored(self, eid):
        with open(os.path.join(self.lib, 'estimating', 'estimates', eid, 'state.json'), encoding='utf-8') as f:
            return json.load(f)

    def base_with_state(self):
        b = self.add(job=JOB)['id']
        self.assertEqual(self.check(b, {SS: True, STATUS: True, FLOW: True, COIL: True})[0], 200)
        code, out = self.req('PUT', '/api/estimating/estimates/%s/overrides' % b,
                             json.dumps({'target': SPEED, 'set': {'notes': 'see M-3'}}).encode(), 'application/json')
        self.assertEqual(code, 200, out)
        code, out = self.req('POST', '/api/estimating/estimates/%s/comments' % b,
                             json.dumps({'target': FLOW, 'text': 'flow meter by others'}).encode(), 'application/json')
        self.assertEqual(code, 201, out)
        return b

    def test_revision_upload_carries_over_and_shares_one_checklist(self):
        b = self.base_with_state()
        r = self.add(revision, name='rev.xlsx', job=JOB)
        self.assertEqual((r['type'], r['of'], r['label']), ('revision', b, 'R1'))
        rep = r['carry']
        self.assertEqual((rep['from'], rep['rechecked'], rep['checks']), (b, [STATUS], 1))
        self.assertEqual([u['id'] for u in rep['unmatched']], [FLOW, COIL])
        # the revision reads Base's checklist; its own state.json keeps none of it
        one = self.one(r['id'])
        self.assertEqual(one['shared'], b)
        self.assertEqual(one['state']['checks'], {SS: True, FLOW: True, COIL: True})
        self.assertEqual(one['state']['recheck'], {STATUS: r['id']})
        self.assertEqual(one['state']['overrides']['fields'], {SPEED: {'notes': 'see M-3'}})
        self.assertEqual(len(one['state']['comments']), 1)
        self.assertEqual(one['state']['carry']['unmatched'][0]['what'], ['check', 'comment'])
        self.assertEqual(one['diff']['base'], b)
        self.assertEqual(one['diff']['rows']['changed'], {STATUS: {'device': ['Current Transducer (30-60-120A',
                                                                              SWITCH]}})
        self.assertEqual(one['progress']['checked'], 1)                    # only SS is in the revision and checked
        self.assertEqual(self.stored(r['id'])['checks'], {})
        # a check in the revision is Base's too; re-checking a changed row clears its mark
        code, out = self.check(r['id'], {NEW_PT: True, STATUS: True})
        self.assertEqual(code, 200, out)
        self.assertEqual(out['recheck'], {})
        self.assertEqual(self.stored(b)['checks'], {SS: True, FLOW: True, COIL: True, NEW_PT: True, STATUS: True})
        self.assertEqual(self.one(b)['state']['checks'], self.one(r['id'])['state']['checks'])
        # an override made in the revision is shared too, compared with the revision's own value
        code, out = self.req('PUT', '/api/estimating/estimates/%s/overrides' % r['id'],
                             json.dumps({'target': STATUS, 'set': {'device': SWITCH}}).encode(), 'application/json')
        self.assertEqual(code, 200, out)
        self.assertNotIn(STATUS, self.stored(b)['overrides']['fields'])     # equal to R1's value: no override
        code, out = self.req('PUT', '/api/estimating/estimates/%s/overrides' % r['id'],
                             json.dumps({'target': NEW_PT, 'set': {'notes': 'new in R1'}}).encode(), 'application/json')
        self.assertEqual(code, 200, out)
        self.assertEqual(self.stored(b)['overrides']['fields'][NEW_PT], {'notes': 'new in R1'})
        self.assertIsNone(self.one(b)['diff'])

    def test_a_later_revision_carries_from_the_one_it_revises(self):
        b = self.base_with_state()
        r1 = self.add(revision, name='r1.xlsx', job=JOB)['id']
        self.check(r1, {STATUS: True})

        def r2edit(row, clear, io):
            revision(row, clear, io)
            row(4, 'Pump 1 S/S', do=1, qty=2, dev='Relay In Box (SPDT) 120VAC')   # changed since R1
        r2 = self.add(r2edit, name='r2.xlsx', job=JOB)
        self.assertEqual((r2['of'], r2['label']), (r1, 'R2'))
        self.assertEqual(r2['carry']['rechecked'], [SS])                   # STATUS is as in R1: stays checked
        st = self.stored(b)
        self.assertEqual(st['recheck'], {SS: r2['id']})
        self.assertTrue(st['checks'][STATUS])
        self.assertEqual(self.one(r2['id'])['diff']['base'], b)            # differences are always from Base

    def test_change_orders_keep_their_own_checks(self):
        b = self.base_with_state()
        co = self.add(change_order, name='co.xlsx', job=JOB, type='change')
        self.assertEqual((co['label'], co.get('carry')), ('CO1', None))
        one = self.one(co['id'])
        self.assertEqual((one['shared'], one['state']['checks']), (co['id'], {}))
        self.assertEqual(one['diff']['blocks']['pts'][SKID], 2)
        self.assertEqual([x['id'] for x in one['diff']['blocks']['added']], ['exhaust fan'])
        self.check(co['id'], {SKID + '::pump 3 s/s': True})
        self.assertEqual(self.stored(co['id'])['checks'], {SKID + '::pump 3 s/s': True})
        self.assertNotIn(SKID + '::pump 3 s/s', self.stored(b)['checks'])
        # the job's progress: the newest of Base and its revisions once, plus the change order
        r = self.add(revision, name='rev.xlsx', job=JOB)['id']
        code, home = self.req('GET', '/api/estimating/estimates')
        g = home[0]
        docs = {d['id']: d for d in g['docs']}
        self.assertEqual(g['checked'], docs[r]['checked'] + docs[co['id']]['checked'])
        self.assertEqual(g['rows'], docs[r]['rows'] + docs[co['id']]['rows'])

    def test_filing_a_document_as_a_revision_later_merges_its_checks(self):
        b = self.base_with_state()
        x = self.add(revision, name='x.xlsx', job=JOB, type='change')['id']
        self.check(x, {NEW_PT: True, STATUS: True})
        code, s = self.put(x, {'type': 'revision', 'of': b})
        self.assertEqual(code, 200, s)
        st = self.stored(b)
        self.assertTrue(st['checks'][NEW_PT])
        self.assertNotIn(STATUS, st['checks'])                             # changed from Base: re-check it
        self.assertEqual(st['recheck'], {STATUS: x})
        own = self.stored(x)
        self.assertEqual((own['checks'], own['carry']['from']), ({}, b))
        # and back out of the chain: it starts with a copy
        code, s = self.put(x, {'type': 'change'})
        self.assertEqual(code, 200, s)
        self.assertTrue(self.stored(x)['checks'][NEW_PT])
        self.assertEqual(self.one(x)['shared'], x)

    def test_deleting_the_base_leaves_the_checklist_with_the_revision(self):
        b = self.base_with_state()
        r = self.add(revision, name='rev.xlsx', job=JOB)['id']
        self.assertEqual(self.req('DELETE', '/api/estimating/estimates/' + b)[0], 200)
        one = self.one(r)
        self.assertEqual(one['shared'], r)
        self.assertTrue(one['state']['checks'][SS])
        self.assertEqual(len(one['state']['comments']), 1)

    def test_cross_origin_check_on_a_revision_refused(self):
        b = self.base_with_state()
        r = self.add(revision, name='rev.xlsx', job=JOB)['id']
        before = self.stored(b)
        code, _ = self.req('PUT', '/api/estimating/estimates/%s/checks' % r, json.dumps({'checks': {SS: False}}).encode(),
                           'application/json', {'Origin': 'http://evil.example'})
        self.assertEqual(code, 403)
        self.assertEqual(self.stored(b), before)


if __name__ == '__main__':
    unittest.main()
