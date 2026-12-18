"""Shape names and boxes (engine/build_shapes), jobsapi.Jobs.shapes and .placed (the Shapes tab's placements). Synthetic data only."""
import json, math, os, sys, tempfile, unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
from submittals import jobsapi  # noqa: E402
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


class ShapeBoxes(unittest.TestCase):
    def test_box_in_svg_points_y_down(self):
        # 2 x 1 in shape pinned at its centre (3, 8) on an 11 in tall page: top left (2, 7.5) from the page top -> (2, 2.5) in
        c = {'PinX': '3', 'PinY': '8', 'Width': '2', 'Height': '1', 'LocPinX': '1', 'LocPinY': '0.5', 'Angle': '0'}
        self.assertEqual(build_shapes.shape_box(c, '11'), [144.0, 180.0, 144.0, 72.0])

    def test_rotated_quarter_turn_swaps_width_and_height(self):
        c = {'PinX': '3', 'PinY': '8', 'Width': '2', 'Height': '1', 'LocPinX': '1', 'LocPinY': '0.5', 'Angle': str(math.pi / 2)}
        self.assertEqual(build_shapes.shape_box(c, 11), [180.0, 144.0, 72.0, 144.0])

    def test_missing_cells(self):
        self.assertIsNone(build_shapes.shape_box({'PinX': '1'}, 11))
        self.assertIsNone(build_shapes.shape_box({'PinX': 'x', 'PinY': '1', 'Width': '1', 'Height': '1'}, 11))

    def test_job_boxes_every_shape_with_cells(self):
        cells = {'PinX': '1', 'PinY': '1', 'Width': '1', 'Height': '1', 'LocPinX': '0.5', 'LocPinY': '0.5'}
        idx = {'files': {'02 - Plant.vsdx': {'pages': [{'id': '4', 'h': '11', 'shapes': [
            {'id': '10', 'master': 'Zone Sensor', 'cells': cells}, {'id': '11', 'master': '', 'cells': cells},
            {'id': '12', 'master': 'Pump'}]}]}}}
        k4 = sheets.sheet_key('Job A', '02 - Plant.vsdx', '4')
        self.assertEqual(build_shapes.job_boxes('Job A', idx), {k4: {'10': [36.0, 684.0, 72.0, 72.0], '11': [36.0, 684.0, 72.0, 72.0]}})


class JobParts(unittest.TestCase):
    IDX = {'files': {'02 - Plant.vsdx': {'pages': [
        {'id': '0', 'background': True, 'shapes': [{'id': '1', 'cells': {'Prop.PartNumber': 'TB-1'}}]},
        {'id': '4', 'shapes': [
            {'id': '10', 'master': 'Zone Sensor', 'cells': {'Prop.PartNumber': ' ZS-100 ', 'User.FBO': 'True'}},
            {'id': '11', 'master': 'Relay', 'cells': {'Prop.PartNumber': 'RIB-U1C', 'User.FBO': 'False'}},
            {'id': '12', 'master': 'Panel', 'cells': {}},                          # parts on its sub-shapes
            {'id': '13', 'master': 'Valve', 'cells': {'User.FBO': '1'}},           # furnished by others, no part number
            {'id': '14', 'master': 'Duct', 'cells': {'User.FBO': 'False'}},        # neither: left out
            {'id': '15', 'master': 'Damper', 'cells': {'Prop.PartNumber': 'D-1'}}],  # no FBO cell
         'subs': [{'id': '120', 'top': '12', 'cells': {'Prop.PartNumber': 'TR50VA', 'User.FBO': 'False'}},
                  {'id': '121', 'top': '12', 'cells': {'Prop.PartNumber': 'TR50VA'}},
                  {'id': '122', 'top': '12', 'cells': {'Prop.PartNumber': 'PS-2', 'User.FBO': 'True'}}]}]}}}

    def test_parts_and_furnished_by_others(self):
        k4 = sheets.sheet_key('Job A', '02 - Plant.vsdx', '4')
        self.assertEqual(build_shapes.job_parts('Job A', self.IDX), {k4: {
            '10': [{'pn': 'ZS-100', 'fbo': True}],
            '11': [{'pn': 'RIB-U1C', 'fbo': False}],
            '12': [{'pn': 'TR50VA', 'fbo': False}, {'pn': 'PS-2', 'fbo': True}],
            '13': [{'pn': '', 'fbo': True}],
            '15': [{'pn': 'D-1', 'fbo': None}]}})

    def test_fbo_values(self):
        self.assertEqual([build_shapes._fbo(v) for v in ('True', 'false', '1', '0', None, 'x')],
                         [True, False, True, False, None, None])


JID = 'abc1234567'
JID2 = 'def1234567'


def _write(d, parts, obj):
    os.makedirs(os.path.join(d, *parts[:-1]), exist_ok=True)
    with open(os.path.join(d, *parts), 'w', encoding='utf-8') as f:
        json.dump(obj, f)


def _man(jid, name, keys):
    return {'id': jid, 'name': name, 'sections': [{'file': '03 - AHU.vsdx', 'label': '03 - AHU', 'sheets': [
        {'key': k, 'name': 'S' + k[-1], 'label': '3.%s S%s' % (i, k[-1]), 'svg': 'svg/%s.svg' % k, 'w': '17', 'h': '11'}
        for i, k in enumerate(keys)]}]}


class PlacedApi(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        d = self.tmp.name
        _write(d, ('jobs', 'index.json'), [{'id': JID2, 'name': 'Job B'}, {'id': JID, 'name': 'Job A'}])   # newest first
        _write(d, ('jobs', JID, 'manifest.json'), _man(JID, 'Job A', ['aaaa000001', 'aaaa000002']))
        _write(d, ('jobs', JID2, 'manifest.json'), _man(JID2, 'Job B', ['bbbb000001']))
        _write(d, ('shapes', JID + '.json'), {'job': 'Job A', 'id': JID,
            'sheets': {'aaaa000001': {'10': 'Zone Sensor', '11': 'Pump', '12': 'zone sensor '}, 'aaaa000002': {'5': 'Zone Sensor'}},
            'boxes': {'aaaa000001': {'10': [100, 50, 10, 10], '12': [20, 40, 10, 10]}}})
        _write(d, ('shapes', JID2 + '.json'), {'job': 'Job B', 'id': JID2, 'sheets': {'bbbb000001': {'7': 'Zone Sensor'}}})
        _write(d, ('shapes', 'ffffffffff.json'), {'job': 'Gone', 'id': 'ffffffffff', 'sheets': {'x': {'1': 'Zone Sensor'}}})
        self.j = jobsapi.Jobs(d)

    def tearDown(self):
        self.tmp.cleanup()

    def test_every_sheet_newest_job_first(self):
        r = self.j.placed(' ZONE sensor')
        self.assertEqual((r['n'], r['jobs']), (4, 2))
        self.assertEqual([(s['job'], s['key']) for s in r['sheets']],
                         [('Job B', 'bbbb000001'), ('Job A', 'aaaa000001'), ('Job A', 'aaaa000002')])
        s = r['sheets'][1]
        self.assertEqual((s['job_id'], s['tok'], s['label'], s['svg'], s['ids']), (JID, '03', '3.0 S1', 'svg/aaaa000001.svg', ['10', '12']))
        self.assertEqual(s['box'], [20, 40, 10, 10])     # the first placement in reading order
        self.assertIsNone(r['sheets'][0]['box'])           # no boxes built for that job

    def test_unknown_or_empty(self):
        self.assertEqual(self.j.placed('Nothing')['sheets'], [])
        self.assertEqual(self.j.placed('')['n'], 0)

    def test_rebuilds_when_a_shapes_file_changes(self):
        self.assertEqual(self.j.placed('Pump')['n'], 1)
        p = os.path.join(self.tmp.name, 'shapes', JID2 + '.json')
        _write(self.tmp.name, ('shapes', JID2 + '.json'), {'job': 'Job B', 'id': JID2, 'sheets': {'bbbb000001': {'7': 'Pump'}}})
        t = os.path.getmtime(p) + 5
        os.utime(p, (t, t))
        self.assertEqual(self.j.placed('Pump')['n'], 2)


class ShapesApi(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        d = self.tmp.name
        for p, obj in ((('shapes', JID + '.json'), {'job': 'Job A', 'id': JID, 'sheets': {'aaaa000001': {'10': 'Zone Sensor', '11': 'Pump'}},
                                                    'parts': {'aaaa000001': {'10': [{'pn': 'ZS-100', 'fbo': True}]}}}),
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
        self.assertEqual(r['parts'], {'aaaa000001': {'10': [{'pn': 'ZS-100', 'fbo': True}]}})

    def test_unknown_or_bad_ids(self):
        for bad in ('ffffffffff', '../shapes', 'ABC', ''):
            self.assertIsNone(self.j.shapes(bad), bad)


if __name__ == '__main__':
    unittest.main()
