"""Copy to Visio: the clipboard package (engine/vsclip.py), copyapi.Copier and the shape index's boxes / exclusions
(engine/build_shapes.py). Synthetic .vsdx from tests/fixtures.py only."""
import io, json, os, posixpath, re, sys, tempfile, unittest, zipfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, 'tests'))
from submittals import copyapi  # noqa: E402
from engine import build_shapes, sheets, vsclip  # noqa: E402
from fixtures import VSDX_SHAPES, make_vsdx  # noqa: E402

ALL = sorted(VSDX_SHAPES, key=int)


def unzip(data):
    z = zipfile.ZipFile(io.BytesIO(data))
    return {n: z.read(n) for n in z.namelist()}


def page_xml(files):
    return files['visio/pages/page1.xml'].decode('utf-8')


class TopShapes(unittest.TestCase):
    def setUp(self):
        self.x = make_vsdx()
        self.page = zipfile.ZipFile(io.BytesIO(self.x)).read('visio/pages/page7.xml').decode('utf-8')

    def test_top_level_only_nested_groups_and_self_closing(self):
        tops = vsclip.top_shapes(self.page)
        self.assertEqual([t[0] for t in tops], ALL)       # 30-35 (in groups, nested groups) are not top-level
        for sid, a, b in tops:
            self.assertEqual(self.page[a:b], VSDX_SHAPES[sid], sid)      # raw slices, byte for byte

    def test_no_shapes(self):
        self.assertEqual(vsclip.top_shapes("<PageContents/>"), [])


class Build(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.src = make_vsdx()
        cls.r = vsclip.build(io.BytesIO(cls.src), '4', ['10', '11', '15', '17', '19', '20', '21'])
        cls.files = unzip(cls.r['data'])

    def test_copied_in_order(self):
        self.assertEqual(self.r['copied'], ['10', '11', '15', '17', '19', '20', '21'])
        self.assertEqual(self.r['left_out'], [])

    def test_shapes_are_raw_slices(self):
        px = page_xml(self.files)
        for sid in ('10', '11', '19', '20'):                # no r:id in these: verbatim
            self.assertIn(VSDX_SHAPES[sid], px, sid)
        self.assertNotIn("ID='12'", px)
        self.assertNotIn("ID='18'", px)

    def test_masters_collected_from_every_level(self):
        mx = self.files['visio/masters/masters.xml'].decode('utf-8')
        self.assertEqual(re.findall(r"<Master ID='(\d+)'", mx), ['2', '5', '9'])   # 9 only inside a nested group
        self.assertEqual(self.r['masters'], ['Sensor', 'Cable', 'Inner'])
        self.assertNotIn('Unused', mx)
        self.assertEqual(re.findall(r"<Rel r:id='([^']+)'", mx), ['rId1', 'rId2', 'rId3'])
        for part in ('visio/masters/master2.xml', 'visio/masters/mA.xml', 'visio/masters/m9.xml'):
            self.assertEqual(self.files[part], zipfile.ZipFile(io.BytesIO(self.src)).read(part))    # verbatim
        self.assertNotIn('visio/masters/m11.xml', self.files)
        self.assertNotIn('visio/masters/mB.xml', self.files)

    def test_master_picture_carried(self):
        self.assertIn('visio/masters/_rels/master2.xml.rels', self.files)
        self.assertEqual(self.files['visio/media/image2.png'], b'\x89PNG two')

    def test_pictures_and_embeddings_carried_with_rels(self):
        px = page_xml(self.files)
        rels = self.files['visio/pages/_rels/page1.xml.rels'].decode('utf-8')
        ids = dict(re.findall(r'Id="([^"]+)" Type="[^"]+" Target="([^"]+)"', rels))
        used = re.findall(r"r:id='([^']+)'", px)
        self.assertEqual(sorted(set(used)), ['rIdP1', 'rIdP2', 'rIdP3'])   # rId3 used twice: one new id
        self.assertEqual({ids[u] for u in used}, {'../media/image1.png', '../embeddings/oleObject1.bin', '../media/image3.emf'})
        self.assertEqual(self.files['visio/embeddings/oleObject1.bin'], b'OLE one')
        self.assertNotIn('visio/embeddings/Microsoft_Excel_Worksheet1.xlsx', self.files)
        self.assertEqual(sum(1 for t in ids.values() if 'masters/' in t), 3)        # page -> masters used

    def test_every_relationship_target_exists(self):
        for name, b in self.files.items():
            if not name.endswith('.rels'):
                continue
            base = posixpath.dirname(posixpath.dirname(name))
            for m in re.finditer(r'<Relationship\b[^>]*Target="([^"]+)"[^>]*/>', b.decode('utf-8')):
                if 'TargetMode="External"' in m.group(0):
                    continue
                t = posixpath.normpath(posixpath.join(base, m.group(1)))
                self.assertIn(t, self.files, f'{name} -> {t}')

    def test_content_types_cover_every_part(self):
        ct = self.files['[Content_Types].xml'].decode('utf-8')
        defaults = set(re.findall(r'<Default Extension="([^"]+)"', ct))
        overrides = set(re.findall(r'<Override PartName="/([^"]+)"', ct))
        for name in self.files:
            if name == '[Content_Types].xml':
                continue
            self.assertTrue(name in overrides or name.rsplit('.', 1)[-1] in defaults, name)
        for p in ('visio/doc.xml', 'visio/pages/page1.xml', 'visio/pages/pages.xml', 'visio/masters/masters.xml',
                  'visio/windows.xml', 'visio/masters/master2.xml'):
            self.assertIn(p, overrides)
        self.assertNotIn('xlsx', defaults)                                   # no list copied

    def test_document_verbatim_and_only_needed_rels(self):
        self.assertIn(b'StyleSheet', self.files['visio/doc.xml'])
        root = self.files['_rels/.rels'].decode('utf-8')
        self.assertIn('Target="visio/doc.xml"', root)
        dr = self.files['visio/_rels/doc.xml.rels'].decode('utf-8')
        for t in ('masters/masters.xml', 'pages/pages.xml', 'windows.xml'):
            self.assertIn(f'Target="{t}"', dr)
        self.assertNotIn('theme', dr)
        self.assertNotIn('docProps/app.xml', self.files)

    def test_one_page_with_source_pagesheet_minus_user(self):
        pg = self.files['visio/pages/pages.xml'].decode('utf-8')
        self.assertEqual(len(re.findall(r'<Page\b', pg)), 1)
        self.assertIn("<Cell N='PageHeight' V='11'/>", pg)
        self.assertIn("N='Layer'", pg)
        self.assertNotIn('SDPageID', pg)

    def test_glue_kept_only_inside_the_selection(self):
        px = page_xml(self.files)
        self.assertIn("FromSheet='20' FromCell='BeginX'", px)            # to sub-shape 30 of shape 10
        self.assertNotIn("ToSheet='12'", px)                              # 12 (a cable) not copied

    def test_builds_from_a_path(self):
        with tempfile.TemporaryDirectory() as d:
            p = os.path.join(d, 'x.vsdx')
            with open(p, 'wb') as f:
                f.write(self.src)
            r = vsclip.build(p, 4, [11])
        self.assertEqual(r['copied'], ['11'])
        self.assertNotIn('<Connects>', page_xml(unzip(r['data'])))


class Exclusions(unittest.TestCase):
    def test_reasons(self):
        r = vsclip.build(io.BytesIO(make_vsdx()), '4', ['12', '13', '14', '16', '18', '99', '30', '12'])
        self.assertIsNone(r['data'])
        self.assertEqual(r['copied'], [])
        self.assertEqual([(x['id'], x['reason']) for x in r['left_out']], [
            ('12', 'cable'),          # inherited from its master's top shape
            ('13', 'cable-end'),      # own row
            ('14', 'zone'),           # master
            ('16', 'list'),           # embedded .xlsx
            ('18', 'guide'),
            ('99', 'not-found'),
            ('30', 'not-found')])     # a sub-shape is not a top-level shape

    def test_own_row_wins_over_master(self):
        r = vsclip.build(io.BytesIO(make_vsdx()), '4', ['19'])
        self.assertEqual(r['copied'], ['19'])

    def test_mixed(self):
        r = vsclip.build(io.BytesIO(make_vsdx()), '4', ['10', '12', '16'])
        self.assertEqual(r['copied'], ['10'])
        self.assertEqual(vsclip.summary(r['left_out']), '2 left out: 1 cable, 1 list')
        self.assertEqual(vsclip.summary([]), '')

    def test_list_ids(self):
        with tempfile.TemporaryDirectory() as d:
            p = os.path.join(d, 'x.vsdx')
            with open(p, 'wb') as f:
                f.write(make_vsdx())
            self.assertEqual(vsclip.list_ids(p, ['4', '6', '404']), {'4': {'16'}, '6': set(), '404': set()})

    def test_pages_found_through_rels(self):
        r = vsclip.build(io.BytesIO(make_vsdx()), '6', ['1'])
        self.assertEqual(r['masters'], ['Unused'])
        with self.assertRaises(KeyError):
            vsclip.build(io.BytesIO(make_vsdx()), '5', ['1'])


# ---- copyapi.Copier ----
JID = 'abc1234567'
KEY = sheets.sheet_key('Job A', '02 - Plant.vsdx', '4')


class Copier(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        d = self.tmp.name
        lib, hist = os.path.join(d, 'lib'), os.path.join(d, 'hist')
        os.makedirs(os.path.join(lib, 'jobs', JID))
        os.makedirs(os.path.join(hist, '_mirror', 'Job A'))
        with open(os.path.join(lib, 'jobs', 'index.json'), 'w', encoding='utf-8') as f:
            json.dump([{'id': JID, 'name': 'Job A'}], f)
        with open(os.path.join(lib, 'jobs', JID, 'manifest.json'), 'w', encoding='utf-8') as f:
            json.dump({'id': JID, 'name': 'Job A', 'sections': [
                {'file': '02 - Plant.vsdx', 'sheets': [{'key': KEY, 'page_id': '4'}, {'key': 'bbbbbbbbbb', 'page_id': '5'}]},
                {'file': '03 - Gone.vsdx', 'sheets': [{'key': 'cccccccccc', 'page_id': '1'}]}]}, f)
        with open(os.path.join(hist, '_mirror', 'Job A', '02 - Plant.vsdx'), 'wb') as f:
            f.write(make_vsdx())
        self.clip = []
        self.c = copyapi.Copier(lib, hist, clipboard=self.clip.append)

    def tearDown(self):
        self.tmp.cleanup()

    def test_copies_to_the_clipboard(self):
        r, code = self.c.copy({'sheet': KEY, 'shapes': ['10', 12, '16']})
        self.assertEqual((code, r['ok'], r['copied']), (200, True, ['10']))
        self.assertEqual(r['left_out'], [{'id': '12', 'reason': 'cable'}, {'id': '16', 'reason': 'list'}])
        self.assertEqual(r['note'], '2 left out: 1 cable, 1 list')
        self.assertEqual(r['masters'], ['Sensor', 'Inner'])
        self.assertEqual(len(self.clip), 1)
        self.assertEqual(r['bytes'], len(self.clip[0]))
        self.assertIn('visio/pages/page1.xml', unzip(self.clip[0]))

    def test_nothing_to_copy_leaves_the_clipboard(self):
        r, code = self.c.copy({'sheet': KEY, 'shapes': ['12', '13']})
        self.assertEqual((code, r['ok'], r['error']), (200, False, 'nothing-to-copy'))
        self.assertEqual(self.clip, [])

    def test_bad_input(self):
        for body in ({}, {'sheet': KEY}, {'sheet': KEY, 'shapes': []}, {'sheet': KEY, 'shapes': '10'},
                     {'sheet': 'zz', 'shapes': ['1']}, {'sheet': KEY, 'shapes': ['1x']}, {'sheet': KEY, 'shapes': [True]},
                     {'sheet': KEY, 'shapes': [None]}, {'sheet': KEY, 'shapes': ['../1']}, {'sheet': 5, 'shapes': ['1']}):
            self.assertEqual(self.c.copy(body), ({'ok': False, 'error': 'bad-request'}, 400), body)

    def test_unknown_sheet_or_drawing(self):
        self.assertEqual(self.c.copy({'sheet': 'dddddddddd', 'shapes': ['1']})[1], 404)
        self.assertEqual(self.c.copy({'sheet': 'cccccccccc', 'shapes': ['1']}), ({'ok': False, 'error': 'no-drawing'}, 404))
        self.assertEqual(self.c.copy({'sheet': 'bbbbbbbbbb', 'shapes': ['1']}), ({'ok': False, 'error': 'unknown-sheet'}, 404))

    def test_clipboard_busy(self):
        def busy(data):
            raise copyapi.ClipboardBusy()
        self.c.clipboard = busy
        r, code = self.c.copy({'sheet': KEY, 'shapes': ['10']})
        self.assertEqual((code, r['ok'], r['error'], r['copied']), (409, False, 'clipboard-busy', ['10']))


# ---- engine/build_shapes: every top-level shape, boxes and exclusions ----
CELLS = {'PinX': '1', 'PinY': '1', 'Width': '1', 'Height': '1', 'LocPinX': '0.5', 'LocPinY': '0.5'}
IDX = {'files': {'02 - Plant.vsdx': {'pages': [
    {'id': '0', 'background': True, 'h': '11', 'shapes': [{'id': '1', 'master': 'Title', 'cells': CELLS}]},
    {'id': '4', 'background': False, 'h': '11', 'shapes': [
        {'id': '10', 'type': 'Group', 'master': 'Sensor', 'cells': CELLS},
        {'id': '11', 'type': 'Shape', 'master': '', 'cells': CELLS},
        {'id': '12', 'type': 'Group', 'master': 'Cable', 'cells': dict(CELLS, **{'User.ShapeClass': 'Cable'})},
        {'id': '13', 'type': 'Group', 'master': 'Cable', 'cells': dict(CELLS, **{'User.ShapeClass': 'Cable Dup'})},
        {'id': '14', 'type': 'Group', 'master': 'Zone', 'cells': dict(CELLS, **{'User.ShapeClass': 'Zone'})},
        {'id': '16', 'type': 'Foreign', 'master': '', 'cells': CELLS},
        {'id': '18', 'type': 'Guide', 'master': '', 'cells': CELLS},
        {'id': '19', 'type': 'Shape', 'master': ''}]},
    {'id': '6', 'background': False, 'h': '11', 'shapes': [{'id': '1', 'type': 'Shape', 'master': 'X', 'cells': CELLS}]}]}}}


class ShapeIndex(unittest.TestCase):
    def test_boxes_for_every_top_level_shape_but_guides(self):
        k4 = sheets.sheet_key('Job A', '02 - Plant.vsdx', '4')
        bx = build_shapes.job_boxes('Job A', IDX)
        self.assertEqual(sorted(bx[k4], key=int), ['10', '11', '12', '13', '14', '16'])   # 18 guide, 19 no cells
        self.assertEqual(bx[k4]['11'], [36.0, 684.0, 72.0, 72.0])

    def test_excluded_from_index_and_lists_from_the_drawing(self):
        k4 = sheets.sheet_key('Job A', '02 - Plant.vsdx', '4')
        asked = []

        def lists(f, pids):
            asked.append((f, pids))
            return {'4': {'16'}}
        ex = build_shapes.job_excluded('Job A', IDX, lists=lists)
        self.assertEqual(ex, {k4: {'12': 'cable', '13': 'cable-end', '14': 'zone', '16': 'list'}})
        self.assertEqual(asked, [('02 - Plant.vsdx', ['4'])])     # only pages with a foreign shape

    def test_lists_unknown_without_the_drawing(self):
        def missing(f, pids):
            raise OSError('no local copy')
        k4 = sheets.sheet_key('Job A', '02 - Plant.vsdx', '4')
        self.assertEqual(build_shapes.job_excluded('Job A', IDX, lists=missing)[k4],
                         {'12': 'cable', '13': 'cable-end', '14': 'zone'})
        self.assertEqual(build_shapes.job_excluded('Job A', IDX)[k4], {'12': 'cable', '13': 'cable-end', '14': 'zone'})

    def test_lists_through_vsclip(self):
        with tempfile.TemporaryDirectory() as d:
            with open(os.path.join(d, '02 - Plant.vsdx'), 'wb') as f:
                f.write(make_vsdx())
            ex = build_shapes.job_excluded('Job A', IDX, lists=lambda f, p: vsclip.list_ids(os.path.join(d, f), p))
        self.assertEqual(ex[sheets.sheet_key('Job A', '02 - Plant.vsdx', '4')]['16'], 'list')


if __name__ == '__main__':
    unittest.main()
