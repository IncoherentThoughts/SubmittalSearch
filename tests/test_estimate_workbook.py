"""Estimate workbook parser (estimating/workbook.py): both templates, the reading rules, stable ids."""
import io
import os
import shutil
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from estimating import workbook  # noqa: E402
from estimating.workbook import WorkbookError, device_kind, parse  # noqa: E402
from fixtures import Formula, make_new_estimate, make_old_estimate, make_xlsx  # noqa: E402


def by_name(items):
    return {x['name']: x for x in items}


class OldTemplate(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.doc = parse(io.BytesIO(make_old_estimate()))
        cls.blocks = by_name(cls.doc['blocks'])

    def test_document(self):
        d = self.doc
        self.assertEqual((d['template'], d['sheet']), ('old', 'I;O summary'))
        self.assertEqual(d['io_types'], ['AI', 'DI', 'DO', 'AO'])
        self.assertEqual(d['project'], 'Sample Tower Retrofit')
        self.assertEqual(d['estimator'], 'Q. Estimator')
        self.assertEqual(d['author'], 'Ann Author')
        self.assertEqual(d['io'], {'AI': 7, 'DI': 0, 'DO': 5, 'AO': 0})

    def test_blocks_and_blank_template_block_skipped(self):
        self.assertEqual([b['name'] for b in self.doc['blocks']], ['Widget Fans', 'Spare Gizmos'])
        fans = self.blocks['Widget Fans']
        self.assertEqual((fans['row'], fans['qty'], fans['id']), (3, 5, 'widget fans'))
        self.assertEqual(fans['io'], {'AI': 5, 'DI': 0, 'DO': 5, 'AO': 0})

    def test_points_with_notes_and_no_device(self):
        pts = self.blocks['Widget Fans']['points']
        self.assertEqual([p['name'] for p in pts], ['Fan Enable', 'Fan Status', 'Additional Points'])
        enable = pts[0]
        self.assertEqual(enable['io'], {'AI': 0, 'DI': 0, 'DO': 5, 'AO': 0})
        self.assertEqual(enable['notes'], 'Disconnect & Reconnect')
        self.assertEqual(enable['id'], 'widget fans::fan enable')
        self.assertTrue(all(p['device'] is None and p['device_qty'] is None for p in pts))
        self.assertEqual(pts[2]['io'], {'AI': 0, 'DI': 0, 'DO': 0, 'AO': 0})

    def test_devices_beside_points_are_the_block_list(self):
        devs = self.blocks['Widget Fans']['devices']
        self.assertEqual([(d['row'], d['qty'], d['name'], d['kind']) for d in devs], [
            (3, 5, 'Disconnect Controls', None), (4, 5, 'Current Switch (30-60-120A)', None),
            (5, 1, 'OF253A-E2', 'controller'), (6, 1, 'Area comm run', None)])
        self.assertEqual(devs[0]['id'], 'widget fans::device::disconnect controls')
        self.assertFalse(self.blocks['Widget Fans']['not_priced'])

    def test_not_priced_block(self):
        spare = self.blocks['Spare Gizmos']
        self.assertTrue(spare['not_priced'])
        self.assertEqual([d['qty'] for d in spare['devices']], [0, 0])
        self.assertEqual([p['name'] for p in spare['points']], ['Gizmo Status'])

    def test_totals_row_and_controller_tally_are_not_points(self):
        rows = {p['row'] for b in self.doc['blocks'] for p in b['points']}
        self.assertNotIn(40, rows)
        self.assertTrue(rows.isdisjoint({7, 8, 9, 29, 30, 31}))


class NewTemplate(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.doc = parse(io.BytesIO(make_new_estimate()))
        cls.blocks = by_name(cls.doc['blocks'])
        cls.skid = cls.blocks['Pump Skid']
        cls.points = by_name(cls.skid['points'])

    def test_document(self):
        d = self.doc
        self.assertEqual((d['template'], d['sheet']), ('2026', 'IO Summary'))
        self.assertEqual(d['io_types'], ['AI', 'DI', 'DO', 'AO', 'RNET', 'TPI'])
        self.assertIsNone(d['project'])
        self.assertIsNone(d['estimator'])
        self.assertEqual(d['author'], 'Bo Builder')
        self.assertEqual(d['io'], {'AI': 3, 'DI': 0, 'DO': 1, 'AO': 2, 'RNET': 2, 'TPI': 1})

    def test_blocks_totals_row_and_blank_template_blocks(self):
        # row 2 (column totals) is no block; both `Equipment Name` blocks are skipped, even with a default device
        self.assertEqual([(b['row'], b['name'], b['qty']) for b in self.doc['blocks']],
                         [(3, 'Pump Skid', 2), (19, 'Future Coils', None)])
        self.assertEqual(self.skid['io'], {'AI': 3, 'DI': 0, 'DO': 1, 'AO': 1, 'RNET': 2, 'TPI': 1})

    def test_point_devices(self):
        p = self.points['Pump 1 S/S']
        self.assertEqual((p['device'], p['device_qty']), ('Relay In Box (SPDT) 120VAC', 1))
        self.assertEqual(p['io'], {'AI': 0, 'DI': 0, 'DO': 1, 'AO': 0, 'RNET': 0, 'TPI': 0})
        self.assertEqual(self.points['Pump 1 Status']['device'], 'Current Transducer (30-60-120A')

    def test_io_type_device_cell_means_no_device(self):
        for name in ('Pump 1 Speed', 'Pump 2 S/S'):
            self.assertIsNone(self.points[name]['device'])
        listed = {d['name'] for d in self.skid['devices']}
        self.assertFalse(listed & {'AO', 'DO'})

    def test_wrong_column_kept_as_typed(self):
        # an S/S point typed under AI stays under AI
        self.assertEqual(self.points['Pump 2 S/S']['io'], {'AI': 1, 'DI': 0, 'DO': 0, 'AO': 0, 'RNET': 0, 'TPI': 0})
        self.assertEqual(self.points['Chiller Integration']['io']['RNET'], 2)

    def test_notes_verbatim(self):
        self.assertEqual(self.points['Pump 1 Status']['notes'], '  6" Butterfly & <spare>  ')
        self.assertEqual(self.points['Loop Flow']['notes'], 'see sheet M-2')
        self.assertEqual(self.points['Pump 1 S/S']['notes'], '')

    def test_device_only_rows_and_controllers_join_the_block_list(self):
        self.assertEqual([(d['row'], d['name'], d['qty'], d['kind']) for d in self.skid['devices']], [
            (8, 'Flow Meter', 0, None),                    # qty 0 on a point row: listed, not the point's
            (10, 'OF683XT-E2', 1, 'controller'),            # a controller on a named row
            (11, 'OFX48', 1, 'controller'),
            (12, '24" x 20" Enclosure', 1, 'enclosure'),
            (13, 'DC Power Supply (10A)', 1, 'power')])
        self.assertIsNone(self.points['VFD']['device'])
        self.assertIsNone(self.points['Loop Flow']['device'])
        self.assertNotIn(14, {p['row'] for p in self.skid['points']})
        self.assertFalse(self.skid['not_priced'])

    def test_all_qty_zero_block_is_not_priced(self):
        coils = self.blocks['Future Coils']
        self.assertTrue(coils['not_priced'])
        self.assertEqual([(d['name'], d['qty']) for d in coils['devices']], [('Valve Actuator', 0), ('OF253A-E2', 0)])
        self.assertEqual([p['name'] for p in coils['points']], ['Coil Valve'])

    def test_stable_ids(self):
        self.assertEqual(self.skid['id'], 'pump skid')
        self.assertEqual(self.points['Pump 1 S/S']['id'], 'pump skid::pump 1 s/s')
        self.assertEqual(self.skid['devices'][1]['id'], 'pump skid::device::of683xt-e2')
        ids = [x['id'] for b in self.doc['blocks'] for x in b['points'] + b['devices']] + \
              [b['id'] for b in self.doc['blocks']]
        self.assertEqual(len(ids), len(set(ids)))


def _small(rows, name='IO Summary'):
    """A 2026-template points sheet from {row: {col: value}}."""
    return make_xlsx([(name, {'%s%d' % (c, r): v for r, cols in rows.items() for c, v in cols.items()})])


class Ids(unittest.TestCase):
    def test_same_names_moved_rows_and_spacing_match(self):
        a = parse(io.BytesIO(_small({3: {'A': 'AHU-1', 'AF': 'x'}, 4: {'A': 'Supply Fan S/S', 'E': 1}})))
        b = parse(io.BytesIO(_small({3: {'A': 'Spare', 'AF': 'x'}, 9: {'A': ' ahu-1 ', 'AF': 'x'},
                                     12: {'A': 'Supply  fan s/s', 'E': 2}})))
        pa, pb = a['blocks'][0]['points'][0], b['blocks'][1]['points'][0]
        self.assertEqual(pa['id'], pb['id'])
        self.assertEqual(b['blocks'][1]['name'], 'ahu-1')

    def test_repeats_numbered(self):
        d = parse(io.BytesIO(_small({3: {'A': 'VAV', 'AF': 'x'}, 4: {'A': 'Damper', 'F': 1}, 5: {'A': 'Damper', 'F': 1},
                                     8: {'A': 'VAV', 'AF': 'x'}, 9: {'A': 'Damper', 'F': 1}})))
        self.assertEqual([b['id'] for b in d['blocks']], ['vav', 'vav#2'])
        self.assertEqual([p['id'] for p in d['blocks'][0]['points']], ['vav::damper', 'vav::damper#2'])
        self.assertEqual(d['blocks'][1]['points'][0]['id'], 'vav#2::damper')


class Reading(unittest.TestCase):
    def test_path_and_never_writes(self):
        tmp = tempfile.mkdtemp()
        try:
            path = os.path.join(tmp, 'estimate.xlsm')
            with open(path, 'wb') as f:
                f.write(make_old_estimate())
            before = (os.listdir(tmp), os.stat(path).st_mtime_ns, os.path.getsize(path))
            doc = parse(path)
            self.assertEqual(doc['template'], 'old')
            self.assertEqual((os.listdir(tmp), os.stat(path).st_mtime_ns, os.path.getsize(path)), before)
        finally:
            shutil.rmtree(tmp)

    def test_template_from_layout_when_sheet_name_differs(self):
        d = parse(io.BytesIO(_small({1: {'K': 'Device'}, 3: {'A': 'Boiler', 'B': 1, 'AF': 'x'},
                                     4: {'A': 'Status', 'D': 1}}, name='IO  summary')))
        self.assertEqual(d['template'], '2026')
        self.assertEqual(d['blocks'][0]['points'][0]['io']['DI'], 1)

    def test_formula_text_and_odd_counts(self):
        d = parse(io.BytesIO(_small({3: {'A': 'Boiler', 'B': Formula('1+1', 2), 'AF': Formula('"x"', 'x')},
                                     4: {'A': 'Status', 'D': 1.5, 'E': 'tbd', 'J': 2, 'K': 'Flow Switch'}})))
        b = d['blocks'][0]
        self.assertEqual(b['qty'], 2)
        p = b['points'][0]
        self.assertEqual((p['io']['DI'], p['io']['DO']), (1.5, 'tbd'))
        self.assertEqual(b['io']['DO'], 0)
        self.assertEqual((p['device'], p['device_qty']), ('Flow Switch', 2))

    def test_not_a_workbook(self):
        with self.assertRaises(WorkbookError):
            parse(io.BytesIO(b'not a zip'))
        with self.assertRaises(WorkbookError):
            parse(io.BytesIO(make_xlsx([('Sheet1', {'A1': 'hello'})])))

    def test_device_kinds(self):
        for name, kind in [('OF683XT-E2', 'controller'), ('FIO88U', 'controller'), ('ZN551', 'controller'),
                           ('VAV Controller', 'controller'), ('30" x 24" Enclosure (NEMA 4)', 'enclosure'),
                           ('12" x 12" Screw Lid Cover Encl', 'enclosure'), ('DC Power Supply (5A)', 'power'),
                           ('100VA Transformer', 'power'), ('Offset sensor', None), ('Pipe Probe', None),
                           ('Relay In Box (SPDT) 120VAC', None)]:
            self.assertEqual(device_kind(name), kind, name)

    def test_module_is_standard_library_only(self):
        with open(workbook.__file__, encoding='utf-8') as f:
            src = f.read()
        imports = {ln.split()[1].split('.')[0] for ln in src.splitlines() if ln.startswith(('import ', 'from '))}
        self.assertLessEqual(imports, {'re', 'zipfile', 'xml'})


if __name__ == '__main__':
    unittest.main()
