"""homeapi: the Jobs home panel's numbers from a synthetic library (made-up jobs only)."""
import json, os, sys, tempfile, time, unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from submittals import homeapi  # noqa: E402

INDEX = [
    {'id': 'aaaa000001', 'name': 'Job A', 'number': '0001-00001', 'first_issued': '2024-03-02', 'sheets': 4, 'sections': 2},
    {'id': 'aaaa000002', 'name': 'Job B', 'number': '0001-00002', 'first_issued': '2025-11-20', 'sheets': 3, 'sections': 2,
     'in_progress': True},
    {'id': 'aaaa000003', 'name': 'Job C', 'number': '0001-00003', 'first_issued': '2025-01-15', 'sheets': 2, 'sections': 1},
    {'id': 'aaaa000004', 'name': 'Job D', 'sheets': 1, 'sections': 1},          # never issued: no date
]


def sec(label, n, submittal=False):
    return {'label': label, 'submittal': submittal, 'sheets': [{'key': f'k{i}'} for i in range(n)]}


MANIFESTS = {
    'aaaa000001': [sec('01 - Submittal Drawing', 1, True), sec('02 - Plant', 3)],
    'aaaa000002': [sec('01 - Submittal Drawing', 1, True), sec('02.1 - AHU (rev 2)', 2)],
    'aaaa000003': [sec('03 - Plant', 1), sec('04 - Blank Page', 1)],
    'aaaa000004': [sec('01 - Riser', 1), sec('02 - Lighting', 1), sec('03 - Misc', 1), sec('04 - VAV', 1)],
}
MATES = {'job': 'x', 'id': 'aaaa000001', 'counts': {}, 'sheets': {
    'k0': {'1': {'cls': 'Cable', 'status': 'same-page'}, '2': {'cls': 'Cable', 'status': 'cross-page'},
           '3': {'cls': 'Cable', 'status': 'cross-page'}, '4': {'cls': 'Device'}},
    'k1': {'5': {'cls': 'Cable', 'status': 'not-found'}, '6': {'cls': 'Cable'}}}}
CATALOG = 'window.SF_DATA = ' + json.dumps({'st': {'A': {'s': [1, 2, 3]}, 'B': {'s': [4]}}}) + ';\n'


def write(path, obj):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, 'w', encoding='utf-8') as f:
        f.write(obj if isinstance(obj, str) else json.dumps(obj))


class HomeStatsTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        d = self.d = self.tmp.name
        write(os.path.join(d, 'jobs', 'index.json'), INDEX)
        for jid, secs in MANIFESTS.items():
            write(os.path.join(d, 'jobs', jid, 'manifest.json'), {'id': jid, 'sections': secs})
        write(os.path.join(d, 'mates', 'aaaa000001.json'), MATES)
        write(os.path.join(d, 'mates', 'report.json'), {'jobs': {}})
        write(os.path.join(d, 'search', 'index.json'), {'stats': {'shapes': 1234}})
        write(os.path.join(d, 'shapefinder', 'data.js'), CATALOG)
        write(os.path.join(d, 'tags.json'), [{'t': 1}, {'t': 2}])
        write(os.path.join(d, 'synonyms', 'candidates.json'),
              {'candidates': [{'status': 'pending'}, {'status': 'pending'}, {'status': 'accepted'}]})
        write(os.path.join(d, 'report.json'), {'built': '2026-12-01T10:00:00'})
        homeapi._cache.clear()

    def tearDown(self):
        self.tmp.cleanup()

    def test_counts(self):
        s = homeapi.stats(self.d)
        self.assertEqual((s['jobs'], s['in_progress'], s['sheets'], s['drawings']), (4, 1, 10, 6))
        self.assertEqual(s['span'], ['2024-03', '2025-11'])
        self.assertEqual(s['per_year'], [['2024', 1], ['2025', 2]])
        self.assertEqual((s['searchable'], s['stencil_shapes'], s['tags'], s['syn_pending']), (1234, 4, 2, 2))
        self.assertEqual(s['refreshed'], '2026-12-01')

    def test_latest_is_newest_issued(self):
        self.assertEqual(homeapi.stats(self.d)['latest'], {'id': 'aaaa000002', 'name': 'Job B', 'number': '0001-00002'})

    def test_mates_by_status(self):
        # same-page / cross-page; any other status or none is unknown; non-cables are not counted
        self.assertEqual(homeapi.stats(self.d)['mates'], {'same': 1, 'other': 2, 'unknown': 2})

    def test_kinds(self):
        # number prefix and (...) dropped, submittal drawings grouped, blank pages skipped, top five then Other
        k = dict(homeapi.stats(self.d)['kinds'])
        self.assertEqual(k['Plant'], 4)
        self.assertEqual(k['Submittal'], 2)
        self.assertEqual(k['AHU'], 2)
        self.assertNotIn('Blank Page', k)
        self.assertEqual(len(k), 6)
        self.assertEqual(k['Other'], 2)
        self.assertEqual(sum(k.values()), 12)

    def test_kind_of(self):
        self.assertEqual(homeapi.kind_of({'label': '12.3 - Chiller Plant (old)'}), 'Chiller Plant')
        self.assertEqual(homeapi.kind_of({'label': '01 - Anything', 'submittal': True}), 'Submittal')
        self.assertIsNone(homeapi.kind_of({'label': '05 - Blank page'}))
        self.assertEqual(homeapi.kind_of({'label': '07'}), 'Other')

    def test_missing_files_count_zero(self):
        with tempfile.TemporaryDirectory() as d:
            s = homeapi.stats(d)
        self.assertEqual((s['jobs'], s['sheets'], s['searchable'], s['stencil_shapes'], s['tags']), (0, 0, 0, 0, 0))
        self.assertIsNone(s['latest'])
        self.assertIsNone(s['span'])
        self.assertEqual(s['kinds'], [])
        self.assertEqual(s['refreshed'], '')

    def test_cached_until_a_file_changes(self):
        a = homeapi.stats(self.d)
        self.assertIs(homeapi.stats(self.d), a)
        p = os.path.join(self.d, 'tags.json')
        write(p, [1, 2, 3])
        t = time.time() + 5
        os.utime(p, (t, t))
        self.assertEqual(homeapi.stats(self.d)['tags'], 3)


if __name__ == '__main__':
    unittest.main()
