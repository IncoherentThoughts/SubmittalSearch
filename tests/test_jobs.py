"""jobsapi: job list, manifests with source paths, data file guard, field examples. Synthetic library only."""
import json, os, sys, tempfile, time, unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import jobsapi  # noqa: E402

JID = 'abc1234567'
MANIFEST = {
    'id': JID, 'name': 'Job A', 'number': '0001-00001', 'first_issued': '2026-01-02', 'sheets': 3,
    'thumb': {'key': 'aaaa000002', 'file': 'thumb.webp', 'roll': 0},
    'sections': [
        {'file': '01 - Submittal Drawing.vsdx', 'label': '01 - Submittal Drawing', 'submittal': True,
         'sheets': [{'key': 'aaaa000001', 'name': 'Coversheet', 'number': '1.0', 'label': '1.0 Coversheet',
                     'svg': 'svg/aaaa000001.svg'}]},
        {'file': '02 - Plant.vsdx', 'label': '02 - Plant', 'submittal': False,
         'sheets': [{'key': 'aaaa000002', 'name': 'Plant', 'number': '2.0', 'label': '2.0 Plant',
                     'svg': 'svg/aaaa000002.svg'},
                    {'key': 'aaaa000003', 'name': 'Pumps', 'number': '2.1', 'label': '2.1 Pumps',
                     'svg': 'svg/aaaa000003.svg'}]},
    ],
}
FX = {'types': [{'m': 'Zone Sensor', 'ex': [
    {'job': 'Job A', 'tag': 'ZS-1', 'page': 'Plant', 'file': '02 - Plant.vsdx', 'path': 'x',
     'views': [{'key': 'aaaa000002', 'page': 'Plant', 'hl': [{'id': '7', 'k': 'dev', 'b': [1, 2, 3, 4]}],
                'focus': [0, 0, 10, 10]}],
     'paths': [{'pt': 'Temp', 'io': 'AI-1', 'steps': [{'k': 'dev', 't': 'Zone Sensor'}]}]}],
    'cites': [{'job': 'Job A', 'date': '2025-01', 'by': 'XX', 'sheets': [
        {'file': '02 - Plant.vsdx', 'page': 'Pumps', 'n': 2, 'key': 'aaaa000003',
         'hl': [{'id': '4', 'b': [10, 20, 5, 5]}, {'id': '9', 'b': [30, 10, 5, 5]}]},
        {'file': '02 - Plant.vsdx', 'page': 'Gone', 'n': 1}]}]}]}


def write(path, obj):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, 'w', encoding='utf-8') as f:
        json.dump(obj, f)


class JobsApiTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        d = self.tmp.name
        write(os.path.join(d, 'jobs', 'index.json'), [{'id': JID, 'name': 'Job A', 'sheets': 3}])
        write(os.path.join(d, 'jobs', JID, 'manifest.json'), MANIFEST)
        write(os.path.join(d, 'fx', 'data.json'), FX)
        self.j = jobsapi.Jobs(d, 'C:\\Drawings\\Projects')

    def tearDown(self):
        self.tmp.cleanup()

    def test_index(self):
        self.assertEqual([x['id'] for x in self.j.index()], [JID])

    def test_manifest_source_paths(self):
        m = self.j.manifest(JID)
        self.assertEqual(m['sections'][1]['source'], 'C:\\Drawings\\Projects\\Job A\\02 - Plant.vsdx')
        self.assertNotIn('source', MANIFEST['sections'][1])          # cache is not mutated

    def test_no_source_root(self):
        j = jobsapi.Jobs(self.tmp.name)
        self.assertEqual(j.manifest(JID)['sections'][0]['source'], '')

    def test_unknown_or_bad_ids(self):
        for bad in ('ffffffffff', '../jobs', 'ABC', '', 'abc1234567/..'):
            self.assertIsNone(self.j.manifest(bad), bad)

    def test_manifest_reloads_when_changed(self):
        self.assertEqual(self.j.manifest(JID)['name'], 'Job A')
        p = os.path.join(self.tmp.name, 'jobs', JID, 'manifest.json')
        write(p, dict(MANIFEST, name='Job A2'))
        t = time.time() + 5
        os.utime(p, (t, t))
        self.assertEqual(self.j.manifest(JID)['name'], 'Job A2')

    def test_data_file_guard(self):
        self.assertTrue(self.j.data_file(f'{JID}/svg/aaaa000001.svg').endswith('aaaa000001.svg'))
        self.assertTrue(self.j.data_file(f'{JID}/thumb.webp').endswith('thumb.webp'))
        for bad in (f'{JID}/manifest.json', f'{JID}/svg/../manifest.json', f'../{JID}/thumb.webp',
                    f'{JID}/svg/x.svg', 'index.json', f'{JID}/svg/aaaa000001.svg/x'):
            self.assertIsNone(self.j.data_file(bad), bad)

    def test_fx_example(self):
        e = self.j.fx_example('Zone Sensor', '0')
        self.assertEqual(e['job_id'], JID)
        self.assertEqual(e['views'][0]['key'], 'aaaa000002')
        self.assertEqual(e['views'][0]['hl'][0]['b'], [1, 2, 3, 4])
        self.assertNotIn('path', e)
        self.assertEqual(e['paths'][0]['io'], 'AI-1')
        self.assertEqual(e['kind'], 'example')
        self.assertEqual(e['cites'][0]['sheets'][0]['open'], True)
        self.assertEqual(e['cites'][0]['sheets'][1]['open'], False)

    def test_fx_cite(self):
        e = self.j.fx_example('Zone Sensor', 'c0.0')
        self.assertEqual((e['kind'], e['job_id'], e['page']), ('cite', JID, 'Pumps'))
        v = e['views'][0]
        self.assertEqual(v['key'], 'aaaa000003')
        self.assertEqual([h['id'] for h in v['hl']], ['4', '9'])
        self.assertEqual(v['focus'], [10, 10, 25, 15])
        self.assertEqual(e['paths'], [])

    def test_fx_unknown(self):
        self.assertIsNone(self.j.fx_example('Nope', 0))
        self.assertIsNone(self.j.fx_example('Zone Sensor', 5))
        self.assertIsNone(self.j.fx_example('Zone Sensor', 'x'))
        self.assertIsNone(self.j.fx_example('Zone Sensor', 'c0.1'))   # sheet without a key
        self.assertIsNone(self.j.fx_example('Zone Sensor', 'c3.0'))


if __name__ == '__main__':
    unittest.main()
