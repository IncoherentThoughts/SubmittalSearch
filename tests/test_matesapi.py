"""matesapi: jump targets only when the build found them; hints kept for "mate unknown". Synthetic data only."""
import json, os, sys, tempfile, unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from submittals import matesapi  # noqa: E402

JID = 'abc1234567'
DATA = {'job': 'Job A', 'id': JID, 'counts': {}, 'sheets': {'aaaa000001': {
    '10': {'cls': 'Cable', 'tag': 'C-01', 'status': 'same-page',
           'mate': {'sheet': 'aaaa000001', 'page_id': '1', 'shape': '11', 'in_library': True, 'found': True}},
    '12': {'cls': 'Cable', 'status': 'cross-page', 'mate_grid': '2.0,B3',
           'mate': {'sheet': 'aaaa000002', 'page_id': '2', 'shape': '20', 'in_library': True, 'found': False}},
    '13': {'cls': 'Cable', 'status': 'cross-page',
           'mate': {'sheet': 'aaaa000003', 'page_id': '3', 'shape': '30', 'in_library': False, 'found': False}},
    '21': {'cls': 'Cable Dup', 'status': 'dangling', 'mate_grid': '4.2,D2', 'mate_device': 'TT-1'},
    '22': {'cls': 'Cable', 'status': 'stale-cross-file', 'stale': {'file': 'x.vsdx', 'page_id': '1', 'shape': '9'}},
}}}


class MatesApiTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        os.makedirs(os.path.join(self.tmp.name, 'mates'))
        with open(os.path.join(self.tmp.name, 'mates', JID + '.json'), 'w', encoding='utf-8') as f:
            json.dump(DATA, f)
        self.m = matesapi.Mates(self.tmp.name)

    def tearDown(self):
        self.tmp.cleanup()

    def test_found_target_is_a_jump(self):
        r = self.m.job(JID)['sheets']['aaaa000001']['10']
        self.assertEqual(r['mate'], {'sheet': 'aaaa000001', 'shape': '11'})
        self.assertEqual(r['tag'], 'C-01')

    def test_unfound_or_unrendered_targets_are_not_jumps(self):
        s = self.m.job(JID)['sheets']['aaaa000001']
        for sid in ('12', '13', '21', '22'):
            self.assertNotIn('mate', s[sid], sid)
        self.assertEqual(s['12']['mate_grid'], '2.0,B3')
        self.assertEqual((s['21']['mate_grid'], s['21']['mate_device']), ('4.2,D2', 'TT-1'))
        self.assertNotIn('stale', s['22'])

    def test_unknown_or_bad_ids(self):
        for bad in ('ffffffffff', '../mates', '', 'abc1234567/..'):
            self.assertIsNone(self.m.job(bad), bad)


if __name__ == '__main__':
    unittest.main()
