"""Shapes a part is attached to in past jobs (engine/build_attached). Synthetic data only."""
import os, sys, unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
from engine import build_attached as ba, sheets  # noqa: E402

LINE = {'PinX': '0', 'PinY': '0', 'BeginX': '0', 'EndX': '1'}


def shp(sid, master='', pn=None, cls=None, line=False):
    c = dict(LINE) if line else {'PinX': '0', 'PinY': '0'}
    if pn:
        c['Prop.PartNumber'] = pn
    if cls:
        c['User.ShapeClass'] = cls
    return {'id': sid, 'master': master, 'cells': c}


def glue(a, b, a_top=None, b_top=None):
    return {'frm': a, 'frm_top': a_top or a, 'to': b, 'to_top': b_top or b}


PAGE = {'id': '4', 'shapes': [
    shp('1', 'Relay', pn='RIB-U1C'),             # the part
    shp('2', 'Supply Fan'),                      # glued straight to it
    shp('3', 'Cable', cls='Cable', line=True),   # a cable from the part ...
    shp('4', 'Generic VFD'),                     # ... to a VFD
    shp('5', 'Relay'),                           # the part's own master: never a result
    shp('6', 'Cable', cls='Cable', line=True),   # a cable end glued to nothing else
    shp('7', 'Panel'),                           # a group holding a part on a sub-shape
    shp('8', 'Sensor'), shp('9', 'Duct'),        # not attached to the part
], 'subs': [{'id': '70', 'top': '7', 'master': '', 'cells': {'Prop.PartNumber': 'TR50VA'}}],
    'glue': [glue('1', '2'), glue('3', '1'), glue('3', '4'), glue('5', '1'), glue('6', '1'), glue('8', '9'),
             glue('71', '9', '7', '9')]}


class PageLinks(unittest.TestCase):
    def test_glued_and_one_hop_through_a_cable(self):
        out = ba.page_links(PAGE)
        self.assertEqual(out['ribu1c'], {'Supply Fan', 'Generic VFD'})

    def test_part_on_a_sub_shape_is_attached_to_its_group_and_the_groups_neighbours(self):
        self.assertEqual(ba.page_links(PAGE)['tr50va'], {'Panel', 'Duct'})

    def test_no_glue_no_links(self):
        self.assertEqual(dict(ba.page_links({'shapes': [shp('1', 'Relay', pn='X1'), shp('2', 'Fan')]})), {})

    def test_cables_and_zones_are_never_results(self):
        page = {'shapes': [shp('1', 'Relay', pn='X1'), shp('2', '', cls='Zone'), shp('3', 'Cable Dup', cls='Cable Dup')],
                'glue': [glue('1', '2'), glue('3', '1')]}
        self.assertEqual(dict(ba.page_links(page)), {})

    def test_part_key_matches_the_catalog(self):
        self.assertEqual(ba.pkey(' RIB-U1C '), 'ribu1c')
        self.assertEqual(ba.pkey('BA/T1K+'), 'bat1k+')


class Ranking(unittest.TestCase):
    IDX = {'files': {'02 - Plant.vsdx': {'pages': [
        dict(PAGE, id='4'), dict(PAGE, id='5'), dict(PAGE, id='0', background=True)]}}}

    def test_job_counts_one_per_page(self):
        out = ba.job_links('Job A', self.IDX)
        self.assertEqual(dict(out['ribu1c']), {'Supply Fan': 2, 'Generic VFD': 2})

    def test_only_kept_sheets(self):
        k4 = sheets.sheet_key('Job A', '02 - Plant.vsdx', '4')
        self.assertEqual(dict(ba.job_links('Job A', self.IDX, keep={k4})['ribu1c']), {'Supply Fan': 1, 'Generic VFD': 1})

    def test_rank_by_jobs_then_placements_then_name(self):
        per_job = [{'p': {'Fan': 5, 'VFD': 1, 'Pump': 1}}, {'p': {'VFD': 1, 'Pump': 1}}, {'p': {'Pump': 1}}]
        self.assertEqual(ba.rank(per_job)['p'], [dict(m='Pump', jobs=3, n=3), dict(m='VFD', jobs=2, n=2),
                                                 dict(m='Fan', jobs=1, n=5)])
        self.assertEqual(len(ba.rank([{'p': {str(i): 1 for i in range(20)}}], top=4)['p']), 4)


if __name__ == '__main__':
    unittest.main()
