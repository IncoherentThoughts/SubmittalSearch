"""The Estimates home's landing numbers (GET /api/estimating/stats, estimating/stats.py) on a scratch library with
synthetic workbooks: what counts as a job, a document and a point, progress buckets, and the month counts."""
import datetime, json, os, sys, unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from test_estimates_api import ApiBase  # noqa: E402
from estimating import stats  # noqa: E402
from fixtures import make_new_estimate, make_old_estimate  # noqa: E402

# the fixtures' priced blocks (Not priced ones are left out): new template AI 3 DO 1 AO 1 RNET 2 TPI 1, old AI 5 DO 5
JOB = 'a1b2c3d4e5f6'


class Stats(ApiBase):
    def get(self):
        code, s = self.req('GET', '/api/estimating/stats')
        self.assertEqual(code, 200, s)
        return s

    def add(self, name, data, **kw):
        code, s = self.upload(name, data, **kw)
        self.assertEqual(code, 201, s)
        return s['id']

    def test_empty(self):
        s = self.get()
        self.assertEqual((s['jobs'], s['points'], s['rows'], s['checked'], s['completed'], s['month']), (0, 0, 0, 0, 0, 0))
        self.assertEqual(s['docs'], {'base': 0, 'revision': 0, 'change': 0})
        self.assertIsNone(s['latest'])
        self.assertEqual(s['last'], '')
        self.assertEqual([n for _, n in s['per_month']], [0] * 6)

    def test_counts(self):
        base = self.add('base.xlsx', make_new_estimate(), job=JOB)
        rev = self.add('rev.xlsx', make_new_estimate(), job=JOB, type='revision', of=base)
        self.add('co.xlsx', make_new_estimate(), job=JOB, type='change')
        loose = self.add('loose.xlsm', make_old_estimate())           # No job yet: an entry of its own
        s = self.get()
        self.assertEqual((s['jobs'], s['no_job']), (2, 1))
        self.assertEqual(s['docs'], {'base': 2, 'revision': 1, 'change': 1})
        # Base and its revision share a checklist and are counted once (the revision), plus the change order and the
        # loose estimate; Not priced blocks are out
        self.assertEqual(dict(s['io']), {'AI': 3 + 3 + 5, 'DI': 0, 'DO': 1 + 1 + 5, 'AO': 2, 'RNET': 4, 'TPI': 2})
        self.assertEqual([t for t, _ in s['io']], ['AI', 'DI', 'DO', 'AO', 'RNET', 'TPI'])
        self.assertEqual(s['points'], 26)
        self.assertEqual(s['blocks'], 3)
        self.assertEqual(s['latest']['id'], loose)                     # the newest entry
        self.assertEqual(s['estimators'], 1)                           # the old template's ESTIMATOR cell
        self.assertEqual(s['month'], 4)
        self.assertEqual(s['per_month'][-1][1], 4)
        self.assertEqual(s['last'], datetime.date.today().isoformat())
        self.assertEqual((s['completed'], s['started'], s['not_started']), (0, 0, 2))
        self.assertNotEqual(rev, base)

        # progress buckets follow the home list's numbers
        code, out = self.req('PUT', '/api/estimating/estimates/%s/progress' % loose, json.dumps({'done': True}).encode(),
                             'application/json')
        self.assertEqual(code, 200, out)
        s = self.get()
        self.assertEqual((s['completed'], s['started'], s['not_started']), (1, 0, 1))
        code, home = self.req('GET', '/api/estimating/estimates')
        self.assertEqual((s['rows'], s['checked']), (sum(g['rows'] for g in home), sum(g['checked'] for g in home)))

    def test_removed_rows_leave_the_points(self):
        eid = self.add('base.xlsx', make_new_estimate(), job=JOB)
        code, one = self.req('GET', '/api/estimating/estimates/' + eid)
        b = next(b for b in one['parsed']['blocks'] if not b.get('not_priced'))
        p = next(p for p in b['points'] if p['io'].get('RNET'))
        code, out = self.req('PUT', '/api/estimating/estimates/%s/overrides' % eid,
                             json.dumps({'target': p['id'], 'removed': True}).encode(), 'application/json')
        self.assertEqual(code, 200, out)
        self.assertEqual(dict(self.get()['io'])['RNET'], 0)


class Months(unittest.TestCase):
    def test_six_months_back_across_a_year(self):
        self.assertEqual(stats._months(datetime.date(2026, 2, 14)),
                         ['2025-09', '2025-10', '2025-11', '2025-12', '2026-01', '2026-02'])


if __name__ == '__main__':
    unittest.main()
