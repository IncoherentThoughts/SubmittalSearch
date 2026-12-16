"""Synonym sources and review (#5): the new miners, the review decisions, meaning labels on hits, the API."""
import http.client
import json
import os
import shutil
import sys
import tempfile
import threading
import unittest
import zipfile
from http.server import ThreadingHTTPServer

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import server  # noqa: E402
from engine import build_synonyms as B, doctext, synreview  # noqa: E402
from engine.search import Engine  # noqa: E402
from engine.synonyms import Synonyms  # noqa: E402
from fixtures import make_index  # noqa: E402


class Miners(unittest.TestCase):
    def test_abbreviation_lines(self):
        f = B.Found()
        B.mine_lines(f, 'ABBREVIATIONS\nAHU      Air Handling Unit\nVAV - Variable Air Volume box\n'
                        'FCU = Fan Coil Unit\nCHW | Chilled Water\nTHE  Thing Here Everywhere\nXY   nothing matching',
                     'spec.pdf')
        self.assertEqual(sorted(f), [('AHU', 'air handling unit'), ('CHW', 'chilled water'), ('FCU', 'fan coil unit'),
                                     ('VAV', 'variable air volume')])
        self.assertEqual(f[('AHU', 'air handling unit')]['docs'], {'spec.pdf'})

    def test_nearby_beside_and_under(self):
        f = B.Found()
        B.mine_nearby(f, [('AHU-1', 10, 100, 30, 10), ('AIR HANDLING UNIT, 2ND FLOOR', 50, 100, 150, 10),
                          ('EF', 10, 200, 15, 10), ('Exhaust Fan', 10, 212, 50, 10),
                          ('RTU', 10, 300, 20, 10), ('Roof Top Unit', 600, 300, 60, 10)],   # too far: no pair
                      'Job A', '3.0 Equipment Schedule')
        self.assertEqual(sorted(f), [('AHU', 'air handling unit'), ('EF', 'exhaust fan')])
        self.assertEqual(f[('AHU', 'air handling unit')]['kinds'], {'schedule'})

    def test_aligned_labels_need_shared_words(self):
        f = B.Found()
        B.mine_aligned(f, [('OA Damper', 'Job A', 'sheet'), ('Outside Air Damper', 'Job B', 'sheet'),
                           ('SA', 'Job A', 'sheet'), ('Supply Air', 'Job B', 'sheet'),          # no shared words
                           ('CHW Valve', 'Job A', 'shape data'), ('Chilled Water Valve', 'Job C', 'shape data')])
        self.assertEqual(sorted(f), [('CHW', 'chilled water'), ('OA', 'outside air')])
        self.assertEqual(f[('CHW', 'chilled water')]['kinds'], {'shape data'})

    def test_guess_must_be_plain_words(self):
        caps = {'CHW': 5, 'VFD': 9}
        self.assertTrue(B.plain_words('chilled water return', caps))
        for bad in ('chw return', 'fc c', 'vfd fault'):
            self.assertFalse(B.plain_words(bad, caps), bad)

    def test_plurals_merge(self):
        f = B.Found()
        f.add('CDU', 'coolant distribution unit', 'paren', 'Job A', 'x')
        f.add('CDU', 'coolant distribution units', 'doc', 'spec.pdf', 'y', doc=True)
        B.merge_plurals(f)
        self.assertEqual(list(f), [('CDU', 'coolant distribution unit')])
        self.assertEqual(f[('CDU', 'coolant distribution unit')]['n'], 2)

    def test_cards_keep_decisions_and_add_no_guess(self):
        f = B.Found()
        f.add('OA', 'outside air', 'aligned', 'Job A', 'x')
        f.add('ZZ', 'zebra zone', 'doc', 'spec.pdf', 'y', doc=True)            # not on any sheet: dropped
        old = {'OA|outside air': dict(id='OA|outside air', status='approved'),
               'GONE|went away': dict(id='GONE|went away', acr='GONE', guess='went away', seen=1, status='unknown')}
        out = B.cards(f, {'oa': 7}, {'AHU': 9, 'OA': 7, 'XY': 1}, set(), old)
        self.assertEqual([(c['id'], c['status']) for c in out],
                         [('AHU|', 'pending'), ('OA|outside air', 'approved'), ('GONE|went away', 'unknown')])


class Workbook(unittest.TestCase):
    def test_rows_side_by_side(self):
        d = tempfile.mkdtemp()
        try:
            p = os.path.join(d, 'est.xlsx')
            ns = 'http://schemas.openxmlformats.org/spreadsheetml/2006/main'
            with zipfile.ZipFile(p, 'w') as z:
                z.writestr('xl/sharedStrings.xml', f'<sst xmlns="{ns}"><si><t>AHU</t></si><si><t>Air Handling Unit</t></si></sst>')
                z.writestr('xl/worksheets/sheet1.xml', f'<worksheet xmlns="{ns}"><sheetData><row r="1">'
                           '<c r="B1" t="s"><v>1</v></c><c r="A1" t="s"><v>0</v></c><c r="C1"><v>12</v></c>'
                           '</row></sheetData></worksheet>')
            self.assertEqual(doctext.xlsx_text(p), 'AHU | Air Handling Unit')
            f = B.Found()
            B.mine_lines(f, doctext.xlsx_text(p), 'est.xlsx')
            self.assertIn(('AHU', 'air handling unit'), f)
        finally:
            shutil.rmtree(d, ignore_errors=True)


CARDS = [dict(id='HP|heat pump', acr='HP', guess='heat pump', seen=9, n=3, status='pending'),
         dict(id='HP|high pressure', acr='HP', guess='high pressure', seen=9, n=1, status='pending'),
         dict(id='AHU|', acr='AHU', guess='', seen=20, n=0, status='pending'),
         dict(id='RA|return air', acr='RA', guess='return air', seen=4, n=2, status='unknown')]


def write_review(lib):
    d = os.path.join(lib, 'synonyms')
    os.makedirs(d, exist_ok=True)
    json.dump(dict(version=2, candidates=[dict(c) for c in CARDS]), open(os.path.join(d, 'candidates.json'), 'w'))
    json.dump(dict(groups=[dict(forms=['WSHP', 'water source heat pump'], source='glossary', approved=True)]),
              open(os.path.join(d, 'synonyms.json'), 'w'))


class Review(unittest.TestCase):
    def setUp(self):
        self.lib = tempfile.mkdtemp()
        write_review(self.lib)

    def tearDown(self):
        shutil.rmtree(self.lib, ignore_errors=True)

    def groups(self):
        return json.load(open(os.path.join(self.lib, 'synonyms', 'synonyms.json')))['groups']

    def test_queue_order_pending_by_jobs_then_dont_know(self):
        s = synreview.state(self.lib)
        self.assertEqual([c['id'] for c in s['cards']], ['AHU|', 'HP|heat pump', 'HP|high pressure', 'RA|return air'])
        self.assertEqual(s['counts'], dict(total=4, pending=3, approved=0, unknown=1))

    def test_approve_type_dont_know_and_undo(self):
        synreview.decide(self.lib, 'HP|heat pump', 'approve')
        c, _ = synreview.decide(self.lib, 'HP|high pressure', 'meaning', '  Horse  Power ')
        self.assertEqual((c['status'], c['meaning']), ('approved', 'horse power'))
        synreview.decide(self.lib, 'AHU|', 'meaning', 'air handling unit')
        g = self.groups()
        self.assertEqual(g[0]['source'], 'glossary')                         # never touched
        self.assertEqual([x['forms'] for x in g[1:]],
                         [['HP', 'heat pump'], ['HP', 'horse power'], ['AHU', 'air handling unit']])
        synreview.decide(self.lib, 'HP|heat pump', 'unknown')                 # Back, then a different answer
        synreview.decide(self.lib, 'AHU|', 'pending')
        self.assertEqual([x['forms'] for x in self.groups()[1:]], [['HP', 'horse power']])
        self.assertEqual([c['id'] for c in synreview.state(self.lib)['cards']][-2:], ['HP|heat pump', 'RA|return air'])

    def test_refusals(self):
        self.assertEqual(synreview.decide(self.lib, 'AHU|', 'approve')[1], 'this card has no guess: type the meaning')
        self.assertTrue(synreview.decide(self.lib, 'HP|heat pump', 'meaning', 'x')[1])
        self.assertTrue(synreview.decide(self.lib, 'nope', 'approve')[1])
        self.assertTrue(synreview.decide(self.lib, 'HP|heat pump', 'delete')[1])


class Means(unittest.TestCase):
    def test_hit_found_through_a_synonym_names_its_meaning(self):
        spec = [('Job A', [('01 - A.vsdx', [('a1', ['HP-1 status', 'Heat Pump 2', 'Horse Power 5'])])])]
        e = Engine(make_index(spec), Synonyms([dict(forms=['HP', 'heat pump']), dict(forms=['HP', 'horse power'])]))
        items = {it['snippet']: it.get('means') for j in e.search('HP')['jobs'] for s in j['sections']
                 for sh in s['sheets'] for it in sh['items']}
        self.assertEqual(items, {'HP-1 status': None, 'Heat Pump 2': 'heat pump', 'Horse Power 5': 'horse power'})


class Api(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.lib = tempfile.mkdtemp()
        write_review(cls.lib)
        cls.saved = server.CFG
        server.CFG = dict(data_dir=cls.lib, parts_tool=cls.lib, port=0)
        cls.srv = ThreadingHTTPServer(('127.0.0.1', 0), server.Handler)
        server.CFG['port'] = cls.srv.server_address[1]
        threading.Thread(target=cls.srv.serve_forever, daemon=True).start()

    @classmethod
    def tearDownClass(cls):
        cls.srv.shutdown()
        cls.srv.server_close()
        server.CFG = cls.saved
        shutil.rmtree(cls.lib, ignore_errors=True)

    def call(self, method, body=None, origin=None):
        port = server.CFG['port']
        c = http.client.HTTPConnection('127.0.0.1', port)
        h = {'Host': f'127.0.0.1:{port}'}
        if body is not None:
            h['Content-Type'] = 'application/json'
        if origin:
            h['Origin'] = origin
        c.request(method, '/api/synonyms', json.dumps(body) if body is not None else None, h)
        r = c.getresponse()
        data = r.read()
        c.close()
        return r.status, (json.loads(data) if data.startswith(b'{') else data)

    def test_get_put_and_guards(self):
        code, s = self.call('GET')
        self.assertEqual((code, s['cards'][0]['id']), (200, 'AHU|'))
        code, r = self.call('PUT', dict(id='AHU|', action='meaning', meaning='air handling unit'))
        self.assertEqual((code, r['card']['status']), (200, 'approved'))
        code, r = self.call('PUT', dict(id='AHU|', action='approve'))
        self.assertEqual(code, 400)
        code, _ = self.call('PUT', dict(id='AHU|', action='unknown'), origin='http://evil.example')
        self.assertEqual(code, 403)


if __name__ == '__main__':
    unittest.main()
