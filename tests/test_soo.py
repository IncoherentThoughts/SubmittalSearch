"""Sequence-of-operation text: classified at index time, left out of search unless the SOO filter is on."""
import os
import shutil
import sys
import tempfile
import unittest
from urllib.parse import urlencode

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from engine import build_index, search_api, soo  # noqa: E402
from engine.search import Engine  # noqa: E402
from fixtures import SOO_SPEC, SPEC, make_index  # noqa: E402
from test_search_api import write_library  # noqa: E402


def texts(r):
    return sorted({it['snippet'] for j in r['jobs'] for s in j['sections'] for sh in s['sheets'] for it in sh['items']})


class Classify(unittest.TestCase):
    def test_long_text_on_an_soo_sheet(self):
        self.assertTrue(soo.is_soo('The pumps run in lead lag order and rotate each week on a timer.',
                                   'CHW Sequence of Operations'))
        self.assertTrue(soo.is_soo('The pumps run in lead lag order and rotate each week on a timer.',
                                   'HW Sequene of Operations'))          # misspelt sheet names exist

    def test_labels_on_an_soo_sheet_stay(self):
        self.assertFalse(soo.is_soo('AHU-1 Supply Fan', 'AHU Sequence of Operation'))

    def test_soo_block_on_a_controller_sheet(self):
        self.assertTrue(soo.is_soo(
            'Exhaust Fan Run Conditions - Interlocked: the fan shall run whenever its air handler runs. Alarms will be '
            'provided as follows: fan failure.', 'EF-1 Controller'))
        self.assertTrue(soo.is_soo('VAV box control: upon a rise in room temperature above the cooling setpoint the '
                                   'box damper shall open.', 'VAV w/Reheat'))

    def test_text_that_names_itself(self):
        self.assertTrue(soo.is_soo('Sequence of Operation: exhaust fans follow the building schedule, status '
                                   'monitored', 'Exhaust Fan'))

    def test_notes_and_specs_are_not_soo(self):
        for t in ('Notes: 1. The riser is intended only to provide an overview of the system architecture. Devices '
                  'are not intended to be wired in exactly the order shown.',
                  'Caution: To reduce the risk of fire or electrical shock, do not interconnect the outputs of '
                  'different Class 2 circuits.',
                  'Multi-conductor cable shall be #18-8c plenum rated with white jacket, stranded, color coded per '
                  'the wiring legend.',
                  'Tie all shown sensor drain wires from shields and terminate on ground terminal. Tape back shield '
                  'at device.'):
            self.assertFalse(soo.is_soo(t, 'Controller Detail'), t)

    def test_short_text_is_never_soo(self):
        self.assertFalse(soo.is_soo('shall run whenever (adj.) setpoint', 'Sequence of Operation'))


class Index(unittest.TestCase):
    def test_build_marks_every_row_reused_or_not(self):
        idx = make_index(SPEC + SOO_SPEC)
        for row in idx['shapes']:
            del row[8:]                                              # as an index from before the flag
        n = build_index.mark_soo(idx['jobs'], idx['shapes'])
        self.assertEqual(n, 2)
        self.assertTrue(all(len(r) == 9 for r in idx['shapes']))
        self.assertEqual(sorted(r[0][:20] for r in idx['shapes'] if r[8]),
                         ['Exhaust Fan Run Cond', 'Supply Fan Run Condi'])


class Search(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.e = Engine(make_index(SPEC + SOO_SPEC))

    def test_soo_left_out_by_default(self):
        r = self.e.search('exhaust fan')
        self.assertEqual(texts(r), ['Notes: the exhaust fan relay is mounted in the control panel beside the supply '
                                    'fan VFD terminal strip.'])
        self.assertFalse(r['soo'])
        self.assertEqual(r['soo_hits'], 1)

    def test_soo_on(self):
        r = self.e.search('exhaust fan', soo=True)
        self.assertEqual(len(texts(r)), 2)
        self.assertTrue(r['soo'])
        self.assertEqual(r['soo_hits'], 1)

    def test_only_in_soo(self):
        r = self.e.search('freezestat')
        self.assertEqual((r['total'], r['soo_hits']), (0, 1))
        self.assertEqual(self.e.search('freezestat', soo=True)['total'], 1)

    def test_labels_on_soo_sheets_still_found(self):
        self.assertEqual(texts(self.e.search('AHU-1', 'job:job3')), ['AHU-1'])

    def test_soo_does_not_exclude_when_off(self):
        q = '"SF-1" - freezestat'                    # freezestat is only in SOO text, in the same job
        self.assertEqual(self.e.search(q)['total'], 1)
        self.assertEqual(self.e.search(q, soo=True)['total'], 0)

    def test_literal(self):
        self.assertEqual(self.e.search('="alarms will"')['total'], 0)
        self.assertEqual(self.e.search('="alarms will"', soo=True)['total'], 1)

    def test_index_without_flags_searches_everything(self):
        idx = make_index(SOO_SPEC)
        for row in idx['shapes']:
            del row[8:]
        self.assertEqual(Engine(idx).search('freezestat')['total'], 1)


class Api(unittest.TestCase):
    def setUp(self):
        self.lib = tempfile.mkdtemp()
        write_library(self.lib, SPEC + SOO_SPEC)

    def tearDown(self):
        shutil.rmtree(self.lib, ignore_errors=True)

    def test_soo_param(self):
        r, code = search_api.handle(self.lib, urlencode(dict(q='freezestat')))
        self.assertEqual((code, r['total'], r['soo_hits'], r['soo']), (200, 0, 1, False))
        r, code = search_api.handle(self.lib, urlencode(dict(q='freezestat', soo='1')))
        self.assertEqual((code, r['total'], r['soo']), (200, 1, True))


if __name__ == '__main__':
    unittest.main()
