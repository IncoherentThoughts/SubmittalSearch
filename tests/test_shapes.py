"""Shape names for the Jobs Shape panel: engine/build_shapes.job_shapes and jobsapi.Jobs.shapes. Synthetic data only."""
import json, os, sys, tempfile, unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
import jobsapi  # noqa: E402
from engine import build_shapes, sheets  # noqa: E402

IDX = {'files': {
    '02 - Plant.vsdx': {'pages': [
        {'id': '0', 'background': True, 'shapes': [{'id': '1', 'master': 'Title Block'}]},
        {'id': '4', 'background': False, 'shapes': [
            {'id': '10', 'master': 'Zone Sensor'}, {'id': '11', 'master': ''}, {'id': '12', 'master': '  '},
            {'id': '13'}, {'id': 14, 'master': 'Damper Vert '}]},
        {'id': '5', 'background': False, 'shapes': 0},
        {'id': '6', 'background': False, 'shapes': [{'id': '20', 'master': 'Pump'}]}]}}}


class JobShapes(unittest.TestCase):
    def test_foreground_masters_by_sheet(self):
        k4, k6 = sheets.sheet_key('Job A', '02 - Plant.vsdx', '4'), sheets.sheet_key('Job A', '02 - Plant.vsdx', '6')
        out = build_shapes.job_shapes('Job A', IDX)
        self.assertEqual(out, {k4: {'10': 'Zone Sensor', '14': 'Damper Vert '}, k6: {'20': 'Pump'}})

    def test_only_kept_sheets(self):
        k6 = sheets.sheet_key('Job A', '02 - Plant.vsdx', '6')
        self.assertEqual(list(build_shapes.job_shapes('Job A', IDX, keep={k6})), [k6])


JID = 'abc1234567'


class ShapesApi(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        d = self.tmp.name
        for p, obj in ((('shapes', JID + '.json'), {'job': 'Job A', 'id': JID, 'sheets': {'aaaa000001': {'10': 'Zone Sensor', '11': 'Pump'}}}),
                       (('fx', 'data.json'), {'types': [{'m': 'Zone Sensor'}, {'m': 'Fan'}]})):
            os.makedirs(os.path.join(d, p[0]), exist_ok=True)
            with open(os.path.join(d, *p), 'w', encoding='utf-8') as f:
                json.dump(obj, f)
        self.j = jobsapi.Jobs(d)

    def tearDown(self):
        self.tmp.cleanup()

    def test_names_and_field_example_types(self):
        r = self.j.shapes(JID)
        self.assertEqual(r['sheets']['aaaa000001']['10'], 'Zone Sensor')
        self.assertEqual(r['fx'], ['Zone Sensor'])      # only this job's names that have a card

    def test_unknown_or_bad_ids(self):
        for bad in ('ffffffffff', '../shapes', 'ABC', ''):
            self.assertIsNone(self.j.shapes(bad), bad)


if __name__ == '__main__':
    unittest.main()
