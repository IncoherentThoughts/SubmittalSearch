"""Catalog links and the part picker (#104, DESIGN.md › Estimating › Catalog links): the matching rules and the name ->
part map (estimating/catalog.py) on a synthetic catalog built here, and the API through server.py's handler on a scratch
data folder: picker search, links, the map shared by every estimate, cross-origin and path-escape refusals.
Part numbers are made up, apart from the controller the estimate fixtures already carry."""
import json, os, shutil, sys, tempfile, unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from estimating import catalog, routes  # noqa: E402
from estimating.catalog import Links, alias_key, name_part, note_spans  # noqa: E402
from estimating.estimates import Refused  # noqa: E402
from engine.parts_search import pnorm  # noqa: E402
from test_estimates_api import ApiBase  # noqa: E402
from fixtures import make_new_estimate, make_old_estimate  # noqa: E402

PARTS = [
    {'ID': '11', 'PartNumber': 'OF253A-E2', 'Manufacturer': 'Maker A', 'Vendor': 'Maker A', 'Description': 'Field controller, 25 points',
     'Category': 'Controllers', 'Cutsheet': 'Maker A field controller', 'Source': ''},
    {'ID': '12', 'PartNumber': 'ZQ-2100X', 'Manufacturer': 'Maker A', 'Vendor': 'Maker A', 'Description': 'Zone sensor, display',
     'Category': 'Sensors', 'Cutsheet': '', 'Source': ''},
    {'ID': '13', 'PartNumber': 'ZQ-2100', 'Manufacturer': 'Maker A', 'Vendor': 'Maker A', 'Description': 'Zone sensor',
     'Category': 'Sensors', 'Cutsheet': '', 'Source': ''},
    {'ID': '14', 'PartNumber': 'RLX-77', 'Manufacturer': 'Maker B', 'Vendor': 'Maker B', 'Description': 'Relay in box, SPDT, 120 VAC',
     'Category': 'Relays', 'Cutsheet': 'https://example.com/rlx-77.pdf', 'Source': ''},
    {'ID': '15', 'PartNumber': 'RLX-77', 'Manufacturer': 'Maker C', 'Vendor': 'Maker C', 'Description': 'Relay in box (second maker)',
     'Category': 'Relays', 'Cutsheet': '', 'Source': ''},
    {'ID': '16', 'PartNumber': 'CTX', 'Manufacturer': 'Maker B', 'Vendor': 'Maker B', 'Description': 'Current switch, adjustable',
     'Category': 'Current sensors', 'Cutsheet': '', 'Source': ''},
    {'ID': '17', 'PartNumber': 'AB', 'Manufacturer': 'Maker B', 'Vendor': 'Maker B', 'Description': 'Short number', 'Category': 'Misc',
     'Cutsheet': '', 'Source': ''},
    {'ID': '18', 'PartNumber': 'CS-120 A', 'Manufacturer': 'Maker D', 'Vendor': 'Maker D', 'Description': 'Current switch 120 A',
     'Category': 'Current sensors', 'Cutsheet': '', 'Source': ''},
]
STANDARD = [
    {'PartNumber': 'CTX', 'Manufacturer': 'Maker B', 'Description': 'Current switch, adjustable', 'Category': 'Sensors',
     'Preferred': True},
    {'PartNumber': 'VQ-500', 'Manufacturer': 'Maker E', 'Description': 'Current switch, split core (not in the export)',
     'Category': 'Sensors'},
]


def write_catalog(folder, parts=PARTS, standard=STANDARD):
    os.makedirs(os.path.join(folder, 'data'), exist_ok=True)
    with open(os.path.join(folder, 'data', 'catalog.json'), 'w', encoding='utf-8') as f:
        json.dump({'meta': {'count': len(parts)}, 'parts': parts}, f)
    if standard is not None:
        with open(os.path.join(folder, 'standard_parts.json'), 'w', encoding='utf-8') as f:
            json.dump({'meta': {}, 'parts': standard}, f)


class Rules(unittest.TestCase):
    """The pure rules, on a known-keys set."""
    KEYS = {pnorm(p['PartNumber']) for p in PARTS}

    def known(self, k):
        return k in self.KEYS

    def test_a_device_name_links_only_when_it_is_a_whole_part_number(self):
        for name in ('OF253A-E2', ' of253a-e2 ', 'OF253A E2', 'zq-2100x', 'CS-120 A', 'cs120a'):
            self.assertIsNotNone(name_part(name, self.known), name)
        for name in ('OF253A-E2 controller', 'Zone Sensor', 'ZQ-2100XL', 'ZQ', 'Current Switch (30-60-120A)', '', None):
            self.assertIsNone(name_part(name, self.known), name)
        self.assertIsNone(name_part('AB', self.known))            # under 3 characters: never a link

    def test_part_numbers_inside_notes(self):
        t = 'Use ZQ-2100X (or ZQ-2100). See M-2; OF253A-E2/RLX-77, rlx-77.'
        got = [(t[a:b], k) for a, b, k in note_spans(t, self.known)]
        self.assertEqual(got, [('ZQ-2100X', 'zq2100x'), ('ZQ-2100', 'zq2100'), ('OF253A-E2', 'of253ae2'),
                               ('RLX-77', 'rlx77'), ('rlx-77', 'rlx77')])
        self.assertEqual(note_spans('CTX current switch, AB, 30-60-120A', self.known), [])   # no digit / too short
        self.assertEqual(note_spans('', self.known), [])

    def test_alias_key(self):
        self.assertEqual(alias_key('  Zone   Sensor '), 'zone sensor')
        self.assertEqual(alias_key('ZONE sensor'), alias_key('zone Sensor'))


class Matching(unittest.TestCase):
    def setUp(self):
        self.d = tempfile.mkdtemp()
        write_catalog(self.d)
        self.L = Links(os.path.join(self.d, 'data', 'catalog.json'), self.d)

    def tearDown(self):
        shutil.rmtree(self.d, ignore_errors=True)

    def test_exact_names_and_notes_link_with_cards(self):
        out = self.L.links(['OF253A-E2', 'Zone Sensor', 'rlx-77', 'VQ-500'], ['wire to ZQ-2100X.', 'nothing here'])
        self.assertTrue(out['catalog'])
        self.assertEqual(out['names']['OF253A-E2'], {'how': 'exact', 'part': 'id:11'})
        self.assertIsNone(out['names']['Zone Sensor'])
        self.assertEqual(out['names']['rlx-77'], {'how': 'exact', 'part': 'id:14'})    # the first record of a shared number
        self.assertIsNone(out['names']['VQ-500'])                                     # standard-only: never automatic
        self.assertEqual(out['notes'], {'wire to ZQ-2100X.': [[8, 16, 'id:12']]})
        c = out['parts']['id:14']
        self.assertEqual((c['PartNumber'], c['Manufacturer'], c['Category'], c['dups']), ('RLX-77', 'Maker B', 'Relays', 2))
        self.assertEqual(c['Cutsheet'], 'https://example.com/rlx-77.pdf')
        self.assertIsNone(c['standard'])
        self.assertEqual(out['parts']['id:11']['Cutsheet'], 'Maker A field controller')

    def test_standard_tag_on_the_card(self):
        c = self.L.links(['CTX'])['parts']['id:16']
        self.assertTrue(c['standard']['Preferred'])
        self.assertFalse(c['nosd'])

    def test_no_catalog_means_no_links(self):
        L = Links(os.path.join(self.d, 'nowhere', 'catalog.json'), self.d)
        out = L.links(['OF253A-E2'], ['OF253A-E2'])
        self.assertEqual((out['catalog'], out['names'], out['notes']), (False, {'OF253A-E2': None}, {}))
        with self.assertRaises(Refused):
            L.search('relay')

    # ---- the name -> part map ----
    def test_a_pick_links_the_name_in_any_spelling(self):
        out = self.L.set_alias({'name': ' Zone  Sensor ', 'part': {'id': '13', 'number': 'ZQ-2100'}})
        self.assertEqual(out['link'], {'how': 'alias', 'part': 'id:13'})
        self.assertEqual(out['name'], 'Zone Sensor')
        for n in ('Zone Sensor', 'ZONE SENSOR', 'zone   sensor'):
            self.assertEqual(self.L.links([n])['names'][n], {'how': 'alias', 'part': 'id:13'}, n)
        with open(os.path.join(self.d, 'estimating', 'aliases.json'), encoding='utf-8') as f:
            stored = json.load(f)['names']
        self.assertEqual(list(stored), ['zone sensor'])
        self.assertEqual((stored['zone sensor']['part'], stored['zone sensor']['id']), ('ZQ-2100', '13'))

    def test_a_pick_wins_over_an_exact_match_and_can_be_cleared(self):
        self.L.set_alias({'name': 'RLX-77', 'part': {'id': '15', 'number': 'RLX-77'}})   # the second maker's record
        self.assertEqual(self.L.links(['RLX-77'])['names']['RLX-77'], {'how': 'alias', 'part': 'id:15'})
        self.L.set_alias({'name': 'rlx-77', 'clear': True})
        self.assertEqual(self.L.links(['RLX-77'])['names']['RLX-77'], {'how': 'exact', 'part': 'id:14'})
        self.assertEqual(self.L.aliases(), {})

    def test_use_as_typed_and_standard_only_picks(self):
        self.L.set_alias({'name': 'Area comm run', 'typed': True})
        self.assertEqual(self.L.links(['area comm run'])['names']['area comm run'], {'how': 'typed', 'part': None})
        out = self.L.set_alias({'name': 'Split core switch', 'part': {'number': 'VQ-500'}})
        self.assertEqual(out['link'], {'how': 'alias', 'part': 's:VQ-500'})
        self.assertTrue(out['parts']['s:VQ-500']['nosd'])
        # a later pick replaces the earlier one
        self.L.set_alias({'name': 'AREA COMM RUN', 'part': {'id': '16', 'number': 'CTX'}})
        self.assertEqual(len(self.L.aliases()), 2)
        self.assertEqual(self.L.links(['Area comm run'])['names']['Area comm run']['part'], 'id:16')

    def test_hand_edits_and_a_lost_part(self):
        os.makedirs(os.path.join(self.d, 'estimating'))
        with open(os.path.join(self.d, 'estimating', 'aliases.json'), 'w', encoding='utf-8') as f:
            json.dump({'names': {'Zone Sensor': 'zq-2100x', 'Old Thing': {'name': 'Old Thing', 'part': 'GONE-1', 'id': '99'},
                                 'junk': 5, 'empty': {'name': 'empty', 'part': ' '}}}, f)
        out = self.L.links(['zone sensor', 'Old Thing', 'junk'])
        self.assertEqual(out['names']['zone sensor'], {'how': 'alias', 'part': 'id:12'})
        self.assertEqual(out['names']['Old Thing'], {'how': 'alias', 'part': None, 'missing': 'GONE-1'})
        self.assertIsNone(out['names']['junk'])
        # a pick keeps the other hand-written entries
        self.L.set_alias({'name': 'Relay', 'part': {'id': '14', 'number': 'RLX-77'}})
        self.assertEqual(set(self.L.aliases()), {'zone sensor', 'old thing', 'relay'})

    def test_bad_picks_are_refused(self):
        for body in ({'name': 'x', 'part': {'number': 'NOPE-1'}}, {'name': 'x', 'part': {'id': '11', 'number': 'ZQ-2100'}},
                     {'name': 'x', 'part': {'id': '999', 'number': 'OF253A-E2'}}, {'name': '', 'typed': True},
                     {'name': 'x'}, {'name': 'x', 'typed': True, 'clear': True}, {'name': 'x', 'typed': 'yes'},
                     {'name': 'x', 'part': 'OF253A-E2'}, {'name': 5, 'typed': True}, [], {'name': 'x', 'other': 1}):
            with self.assertRaises(Refused, msg=repr(body)):
                self.L.set_alias(body)
        self.assertFalse(os.path.exists(os.path.join(self.d, 'estimating', 'aliases.json')))

    # ---- the picker ----
    def test_search_puts_standard_parts_first_after_an_exact_number(self):
        hits = [h['PartNumber'] for h in self.L.search('current switch')['hits']]
        self.assertEqual(hits[:2], ['CTX', 'VQ-500'])                # standard first
        self.assertIn('CS-120 A', hits)
        hits = [h['PartNumber'] for h in self.L.search('cs-120 a')['hits']]
        self.assertEqual(hits[0], 'CS-120 A')                        # an exact number stays on top
        out = self.L.search('relay')
        self.assertEqual({h['key'] for h in out['hits']}, {'id:14', 'id:15'})
        self.assertEqual(out['total'], 2)


class Api(ApiBase):
    """Through server.py: the scratch folder is both data_dir and parts_tool (ApiBase)."""
    def setUp(self):
        super().setUp()
        routes.LINKS.clear()
        write_catalog(self.lib)

    def tearDown(self):
        routes.LINKS.clear()
        super().tearDown()

    def post_links(self, names=(), notes=(), headers=None):
        return self.req('POST', '/api/estimating/parts/links', json.dumps({'names': list(names), 'notes': list(notes)}).encode(),
                        'application/json', headers)

    def put_alias(self, body, headers=None, path='/api/estimating/aliases'):
        return self.req('PUT', path, json.dumps(body).encode(), 'application/json', headers)

    def device_names(self, eid):
        code, one = self.req('GET', '/api/estimating/estimates/' + eid)
        self.assertEqual(code, 200)
        out = []
        for b in one['parsed']['blocks']:
            out += [p['device'] for p in b['points'] if p.get('device')] + [d['name'] for d in b['devices']]
        return out

    def test_a_picked_name_links_in_every_estimate_that_uses_it(self):
        old = self.upload('old.xlsm', make_old_estimate(), job='a1b2c3d4e5f6')[1]['id']
        new = self.upload('new.xlsx', make_new_estimate(), job='0f0f0f0f0f0f')[1]['id']
        relay = 'Relay In Box (SPDT) 120VAC'
        for eid in (old, new):
            names = self.device_names(eid)
            self.assertIn(relay, names)
            code, out = self.post_links(names)
            self.assertEqual(code, 200, out)
            self.assertIsNone(out['names'][relay])
            self.assertEqual(out['names']['OF253A-E2'], {'how': 'exact', 'part': 'id:11'})   # in both fixtures
        code, out = self.put_alias({'name': relay, 'part': {'id': '14', 'number': 'RLX-77'}})
        self.assertEqual(code, 200, out)
        self.assertEqual(out['link'], {'how': 'alias', 'part': 'id:14'})
        for eid in (old, new):
            code, out = self.post_links(self.device_names(eid))
            self.assertEqual(out['names'][relay], {'how': 'alias', 'part': 'id:14'}, eid)
            self.assertEqual(out['parts']['id:14']['Description'], 'Relay in box, SPDT, 120 VAC')
        code, al = self.req('GET', '/api/estimating/aliases')
        self.assertEqual((code, list(al['names'])), (200, [alias_key(relay)]))
        self.assertTrue(os.path.isfile(os.path.join(self.lib, 'estimating', 'aliases.json')))

    def test_picker_search(self):
        code, out = self.req('GET', '/api/estimating/parts/search?q=current%20switch')
        self.assertEqual(code, 200, out)
        self.assertEqual([h['PartNumber'] for h in out['hits']][:2], ['CTX', 'VQ-500'])
        self.assertEqual(self.req('GET', '/api/estimating/parts/search?q=')[0], 400)
        self.assertEqual(self.req('GET', '/api/estimating/parts/search?q=' + 'x' * 201)[0], 400)

    def test_notes_through_the_api(self):
        code, out = self.post_links(notes=['see OF253A-E2.'])
        self.assertEqual(out['notes'], {'see OF253A-E2.': [[4, 13, 'id:11']]})

    def test_bad_requests(self):
        self.assertEqual(self.post_links(['x'] * 2)[0], 200)
        for body in (b'[]', b'{"names": "x"}', b'{"names": [1]}', b'{"other": []}', b'not json'):
            code, out = self.req('POST', '/api/estimating/parts/links', body, 'application/json')
            self.assertEqual(code, 400, body)
        self.assertEqual(self.req('POST', '/api/estimating/parts/links', b'{}', 'text/plain')[0], 415)
        code, out = self.put_alias({'name': 'x', 'part': {'number': 'NOPE'}})
        self.assertEqual((code, out['error']), (400, 'unknown-part'))

    @staticmethod
    def refused(call):
        """The status of a request the server turns down before reading its body. On Windows the refusal can arrive as
        a connection reset (the server closes with the body unread); that is a refusal too."""
        try:
            return call()[0]
        except (ConnectionResetError, ConnectionAbortedError):
            return 403

    def test_cross_origin_writes_are_refused(self):
        evil = {'Origin': 'http://evil.example'}
        self.assertEqual(self.refused(lambda: self.put_alias({'name': 'Zone Sensor', 'typed': True}, evil)), 403)
        self.assertEqual(self.refused(lambda: self.post_links(['OF253A-E2'], headers=evil)), 403)
        self.assertFalse(os.path.exists(os.path.join(self.lib, 'estimating', 'aliases.json')))
        # a foreign Host is refused for reads too (DNS rebinding)
        self.assertEqual(self.req('GET', '/api/estimating/aliases', headers={'Host': 'evil.example'})[0], 403)
        self.assertEqual(self.put_alias({'name': 'Zone Sensor', 'typed': True},
                                        {'Origin': 'http://localhost:%d' % self.port})[0], 200)

    def test_path_escapes_are_refused(self):
        for path in ('/api/estimating/aliases/../../victim', '/api/estimating/aliases/%2e%2e/victim',
                     '/api/estimating/parts/../aliases'):
            self.assertEqual(self.put_alias({'name': 'x', 'typed': True}, path=path)[0], 404, path)
        for path in ('/api/estimating/parts/%2e%2e/%2e%2e/config.local.json', '/api/estimating/parts/search/../../aliases'):
            self.assertEqual(self.req('GET', path)[0], 404, path)
        # a name is only ever a key inside aliases.json, never a path
        code, _ = self.put_alias({'name': '../../../victim', 'typed': True})
        self.assertEqual(code, 200)
        self.assertEqual(sorted(os.listdir(os.path.join(self.lib, 'estimating'))), ['aliases.json'])
        self.assertFalse(os.path.exists(os.path.join(os.path.dirname(self.lib), 'victim')))
        self.assertIsNone(catalog.inside(os.path.join(self.lib, 'estimating'), '../aliases.json'))


if __name__ == '__main__':
    unittest.main()
