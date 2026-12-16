import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from engine import sheets  # noqa: E402
import tempfile  # noqa: E402
from engine.build_mates import job_mates, check_targets, summary, svg_shape_ids  # noqa: E402


def cable(sid, uid, mate, cls='Cable', **extra):
    cells = {'User.ShapeClass': cls, 'User.ShapeMateID': mate}
    cells.update(extra)
    return dict(id=sid, uid=uid, master='Cable', text='', cells=cells)


def page(pid, shapes, background=False):
    return dict(id=pid, name='P' + pid, background=background, shapes=shapes, subs=[], glue=[])


IDX = {'files': {
    '01 - Plant.vsdx': {'pages': [
        page('1', [cable('10', '{A}', '{B}', **{'User.Tag': 'C-01'}), cable('11', '{B}', '{A}', 'Cable Dup'),
                   cable('12', '{C}', '{D}', **{'User.MateGridLocation': '2.0,B3'})]),
        page('2', [cable('20', '{D}', '{C}', 'Cable Dup'),
                   cable('21', '{E}', '{GONE}', **{'User.MateGridLocation': '4.2,D2', 'User.MateConnectedDeviceTag': 'TT-1'}),
                   cable('22', '{F}', '{X}'),
                   cable('23', '{G}', ''),
                   dict(id='24', uid='{H}', master='Sensor', text='', cells={'User.ShapeClass': 'Device'})]),
        page('9', [cable('90', '{Z}', '{A}')], background=True),
    ]},
    '02 - Old copy.vsdx': {'pages': [page('1', [cable('30', '{X}', '{F}', 'Cable Dup')])]},
}}

JOB = 'Job A'


class Mates(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.m, cls.c = job_mates(JOB, IDX, excluded={'02 - Old copy.vsdx'})
        cls.p1 = sheets.sheet_key(JOB, '01 - Plant.vsdx', '1')
        cls.p2 = sheets.sheet_key(JOB, '01 - Plant.vsdx', '2')

    def test_same_page(self):
        r = self.m[self.p1]['10']
        self.assertEqual(r['status'], 'same-page')
        self.assertEqual(r['mate'], dict(sheet=self.p1, page_id='1', shape='11'))
        self.assertEqual(r['tag'], 'C-01')

    def test_cross_page(self):
        r = self.m[self.p1]['12']
        self.assertEqual((r['status'], r['mate']['sheet'], r['mate']['shape']), ('cross-page', self.p2, '20'))
        self.assertEqual(self.m[self.p2]['20']['mate']['sheet'], self.p1)

    def test_dangling_keeps_hints_and_no_target(self):
        r = self.m[self.p2]['21']
        self.assertEqual(r['status'], 'dangling')
        self.assertNotIn('mate', r)
        self.assertEqual((r['mate_grid'], r['mate_device']), ('4.2,D2', 'TT-1'))

    def test_stale_cross_file_has_no_jump_target(self):
        r = self.m[self.p2]['22']
        self.assertEqual(r['status'], 'stale-cross-file')
        self.assertNotIn('mate', r)
        self.assertEqual(r['stale']['file'], '02 - Old copy.vsdx')

    def test_no_mate_id_and_non_cables(self):
        self.assertEqual(self.m[self.p2]['23']['status'], 'no-mate-id')
        self.assertNotIn('24', self.m[self.p2])

    def test_background_pages_and_excluded_files_skipped(self):
        keys = set(self.m)
        self.assertEqual(keys, {self.p1, self.p2})
        self.assertEqual(sum(self.c.values()), 7)

    def test_library_flag(self):
        m, _ = job_mates(JOB, IDX, in_library={self.p1})
        self.assertFalse(m[self.p1]['12']['mate']['in_library'])
        self.assertTrue(m[self.p1]['10']['mate']['in_library'])


class Targets(unittest.TestCase):
    def setUp(self):
        self.m, self.c = job_mates(JOB, IDX, excluded={'02 - Old copy.vsdx'})
        self.p1 = sheets.sheet_key(JOB, '01 - Plant.vsdx', '1')
        self.p2 = sheets.sheet_key(JOB, '01 - Plant.vsdx', '2')

    def test_found_only_when_sheet_has_the_shape(self):
        ids = {self.p1: {'10', '11', '12'}, self.p2: {'21'}}          # page 2's render lacks shape 20 (stale)
        t = check_targets(self.m, ids.get)
        self.assertTrue(self.m[self.p1]['10']['mate']['found'])
        self.assertFalse(self.m[self.p1]['12']['mate']['found'])
        self.assertEqual(t, {'resolved': 3, 'target-missing': 1})

    def test_sheet_not_in_library_is_missing(self):
        m, _ = job_mates(JOB, IDX, excluded={'02 - Old copy.vsdx'}, in_library={self.p2})
        t = check_targets(m, lambda k: {'10', '11', '12', '20'})
        self.assertFalse(m[self.p1]['10']['mate']['found'])
        self.assertTrue(m[self.p1]['12']['mate']['found'])
        self.assertEqual(t['resolved'], 1)

    def test_summary(self):
        c = self.c + check_targets(self.m, lambda k: {'10', '11', '12', '20'})
        r = summary(c)
        self.assertEqual((r['cables'], r['resolved'], r['unresolved'], r['dangling'], r['stale'], r['no_mate_id']),
                         (7, 4, 3, 1, 1, 1))

    def test_svg_shape_ids(self):
        with tempfile.TemporaryDirectory() as d:
            p = os.path.join(d, 'a.svg')
            with open(p, 'w', encoding='utf-8') as f:
                f.write('<svg><g data-s="5"><g data-s="6"/></g><g data-m="7"/></svg>')
            self.assertEqual(svg_shape_ids(p), {'5', '6'})
            self.assertIsNone(svg_shape_ids(os.path.join(d, 'none.svg')))


if __name__ == '__main__':
    unittest.main()
