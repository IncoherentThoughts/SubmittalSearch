"""The Jobs panel's Estimator row (#105, DESIGN.md › Estimating › Estimator, E17): GET /api/estimating/jobs/<job>
through server.py's handler on a scratch data folder. <job> is a library id or a job number."""
import json, os, sys, unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from test_estimates_api import LIB, ApiBase  # noqa: E402
from fixtures import make_new_estimate, make_old_estimate  # noqa: E402

JOBS = '/api/estimating/jobs/'
TOWER, DEPOT = LIB[0], LIB[3]          # Depot has no job number


class JobEstimator(ApiBase):
    def get(self, key):
        return self.req('GET', JOBS + key)

    def test_found_by_number_and_by_id(self):
        _, base = self.upload('old.xlsm', make_old_estimate(), job=TOWER['id'])
        _, rev = self.upload('new.xlsx', make_new_estimate(), job=TOWER['id'], estimator='R. Reviser')
        for key in (TOWER['number'], TOWER['id']):
            code, j = self.get(key)
            self.assertEqual(code, 200, j)
            self.assertEqual(j['job'], dict(id=TOWER['id'], number=TOWER['number'], name=TOWER['name']))
            self.assertEqual(j['estimator'], 'Q. Estimator')           # the Base's, not the revision's
            self.assertEqual((j['estimate'], j['label'], j['docs']), (base['id'], 'Base', 2))
            self.assertEqual(j['href'], '/estimating/estimates/#' + base['id'])   # the viewer's deep link
        self.assertNotEqual(rev['id'], base['id'])

    def test_follows_an_estimator_set_in_estimating(self):
        _, s = self.upload('old.xlsm', make_old_estimate(), job=TOWER['id'])
        self.assertEqual(self.put(s['id'], {'estimator': 'New Name'})[0], 200)
        self.assertEqual(self.get(TOWER['number'])[1]['estimator'], 'New Name')

    def test_job_with_no_number_by_id(self):
        self.upload('old.xlsm', make_old_estimate(), job=DEPOT['id'])
        code, j = self.get(DEPOT['id'])
        self.assertEqual(code, 200, j)
        self.assertEqual(j['job']['number'], '')

    def test_job_with_no_estimator(self):
        _, s = self.upload('new.xlsx', make_new_estimate(), job=TOWER['id'])   # the 2026 template has no ESTIMATOR cell
        code, j = self.get(TOWER['number'])
        self.assertEqual(code, 200, j)
        self.assertEqual((j['estimator'], j['estimate']), ('', s['id']))

    def test_not_found(self):
        self.upload('old.xlsm', make_old_estimate())                   # No job yet: matches no job
        for key in (TOWER['number'], TOWER['id'], LIB[1]['number'], '9999-99999', 'ffffffffffff'):
            code, j = self.get(key)
            self.assertEqual((code, j['error']), (404, 'not-found'), key)
        self.assertEqual(self.req('GET', '/api/estimating/jobs')[0], 404)

    def test_bad_input_and_path_escape(self):
        self.upload('old.xlsm', make_old_estimate(), job=TOWER['id'])
        for key in ('..', '%2e%2e', '..%2F..%2Fjobs', '%2E%2E%5Cindex.json', TOWER['id'] + '%2F..', 'a%00b',
                    '-' + TOWER['number'], 'x' * 41, 'C:%5Cjobs', '%20' + TOWER['number']):
            code, j = self.get(key)
            self.assertEqual(code, 400, key)
            self.assertEqual(j['error'], 'bad-job', key)
        self.assertEqual(self.req('GET', JOBS + TOWER['number'] + '/x')[0], 400)
        self.assertEqual(self.req('GET', JOBS)[0], 400)                 # no job at all


class SharedNumber(ApiBase):
    """Two library jobs can carry the same job number: the number is then ambiguous, the library id is not."""
    def setUp(self):
        super().setUp()
        with open(os.path.join(self.lib, 'jobs', 'index.json'), 'w', encoding='utf-8') as f:
            json.dump(LIB + [dict(id='feedfacecafe', name='Sample Tower Annex', number=TOWER['number'])], f)

    def test_shared_number(self):
        self.upload('a.xlsm', make_old_estimate(), job=TOWER['id'])
        self.assertEqual(self.req('GET', JOBS + TOWER['number'])[0], 200)     # only one of the two has an estimate
        self.upload('b.xlsx', make_new_estimate(), job='feedfacecafe')
        code, j = self.req('GET', JOBS + TOWER['number'])
        self.assertEqual((code, j['error']), (409, 'ambiguous'))
        self.assertEqual(self.req('GET', JOBS + 'feedfacecafe')[1]['job']['name'], 'Sample Tower Annex')
        self.assertEqual(self.req('GET', JOBS + TOWER['id'])[1]['estimator'], 'Q. Estimator')


if __name__ == '__main__':
    unittest.main()
