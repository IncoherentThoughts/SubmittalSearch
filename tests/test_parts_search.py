"""Parts tab search (#83): engine/parts_search.py on a synthetic catalog."""
import json
import os
import shutil
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from engine import parts_search as ps  # noqa: E402
from engine.synonyms import Synonyms  # noqa: E402

PARTS = [
    {'ID': '1', 'PartNumber': 'XA24-SR', 'Manufacturer': 'Acme', 'Vendor': 'Acme', 'Description': 'Damper actuator, spring return, 24 VAC', 'Category': 'Actuators'},
    {'ID': '2', 'PartNumber': 'XA24', 'Manufacturer': 'Acme', 'Vendor': 'Acme', 'Description': 'Damper actuator, non spring', 'Category': 'Actuators'},
    {'ID': '3', 'PartNumber': 'TS-100', 'Manufacturer': 'Zeta', 'Vendor': 'Zeta', 'Description': 'Duct temperature sensor', 'Category': 'Sensors'},
    {'ID': '4', 'PartNumber': 'PR-5', 'Manufacturer': 'Zeta', 'Vendor': 'Zeta', 'Description': 'Pressure transducer 4-20mA', 'Category': 'Sensors'},
    {'ID': '5', 'PartNumber': 'RL-1', 'Manufacturer': 'Omega', 'Vendor': 'Omega', 'Description': 'Relay, SPDT', 'Category': 'Relays'},
    {'ID': '6', 'PartNumber': 'TH-9', 'Manufacturer': 'Omega', 'Vendor': 'Omega', 'Description': 'Room thermostat', 'Category': 'Thermostats'},
]


def nums(r, ix=None):
    return [PARTS[h[0]]['PartNumber'] if h[0] < len(PARTS) else ('std', h[0]) for h in r['hits']]


class Matching(unittest.TestCase):
    def setUp(self):
        self.ix = ps.PartsIndex(PARTS)

    def find(self, q):
        return nums(self.ix.search(q))

    def test_case_does_not_matter(self):
        self.assertEqual(self.find('ACTUATOR'), self.find('actuator'))
        self.assertEqual(set(self.find('Actuator')), {'XA24-SR', 'XA24'})

    def test_typo_in_a_word(self):
        self.assertIn('PR-5', self.find('presure'))
        self.assertIn('TS-100', self.find('temprature sensor'))
        self.assertEqual(set(self.find('acutator')), {'XA24-SR', 'XA24'})

    def test_typo_against_the_leading_part_of_a_longer_word(self):
        self.assertIn('TH-9', self.find('thermstats'))
        self.assertIn('XA24', self.find('actuater'))

    def test_short_words_get_no_typos(self):
        self.assertEqual(self.find('rely'), [])

    def test_punctuation_and_spacing(self):
        for q in ('spring-return', 'spring return', 'springreturn'):
            self.assertEqual(self.find(q), ['XA24-SR'], q)
        self.assertEqual(self.find('4-20 ma'), ['PR-5'])
        self.assertIn('XA24-SR', self.find('24vac'))

    def test_prefix_and_plural(self):
        self.assertEqual(self.find('therm'), ['TH-9'])
        self.assertIn('RL-1', self.find('relays'))

    def test_every_word_must_match(self):
        self.assertEqual(self.find('acme sensor'), [])
        self.assertEqual(self.find('zeta duct'), ['TS-100'])

    def test_part_number_ranks_first(self):
        r = self.ix.search('XA24')
        self.assertEqual(nums(r)[:2], ['XA24', 'XA24-SR'])
        self.assertEqual([h[1] for h in r['hits'][:2]], [100, 80])

    def test_part_number_typo(self):
        r = self.ix.search('XA42SR')
        self.assertEqual(nums(r), ['XA24-SR'])
        self.assertEqual(r['hits'][0][1], 40)

    def test_rank_exact_over_prefix_over_typo(self):
        ix = ps.PartsIndex([dict(PARTS[0], ID='a', PartNumber='A1', Description='sensor'),
                            dict(PARTS[0], ID='b', PartNumber='B1', Description='sensors'),
                            dict(PARTS[0], ID='c', PartNumber='C1', Description='senser')])
        r = ix.search('sensor')
        self.assertEqual([h[0] for h in r['hits']], [0, 1, 2])
        self.assertEqual([h[2] for h in r['hits']], ['exact', 'prefix', 'typo'])

    def test_maker_field_outranks_description(self):
        ix = ps.PartsIndex([dict(PARTS[0], ID='a', PartNumber='A1', Manufacturer='Other', Description='kappa damper'),
                            dict(PARTS[0], ID='b', PartNumber='B1', Manufacturer='Kappa', Description='damper')])
        self.assertEqual([h[0] for h in ix.search('kappa')['hits']], [1, 0])

    def test_terms_are_surface_spellings(self):
        r = self.ix.search('actuat')
        self.assertIn('actuator', r['terms'])
        r = self.ix.search('acutator')
        self.assertTrue({'actuator', 'actuators'} & set(r['terms']))

    def test_synonyms_expand(self):
        ix = ps.PartsIndex(PARTS, synonyms=Synonyms([{'forms': ['SR', 'spring return'], 'approved': True}]))
        self.assertIn('XA24-SR', nums(ix.search('sr actuator')))
        self.assertIn('XA24-SR', nums(ix.search('acme sr')))

    def test_tags_are_searched(self):
        ix = ps.PartsIndex(PARTS, tags={'p:6': ['lobby']})
        self.assertEqual(nums(ix.search('lobby')), ['TH-9'])

    def test_standard_list_text_and_extras(self):
        std = [{'PartNumber': 'xa24 sr', 'Manufacturer': 'Acme', 'Category': 'Dampers', 'Notes': 'preferred for retrofit'},
               {'PartNumber': 'NEW-7', 'Manufacturer': 'Nova', 'Description': 'Wireless gateway', 'Category': 'Network'}]
        ix = ps.PartsIndex(PARTS, std)
        self.assertEqual((ix.n_catalog, ix.n_extra), (len(PARTS), 1))
        self.assertEqual([h[0] for h in ix.search('retrofit')['hits']], [0])
        self.assertEqual([h[0] for h in ix.search('gateway')['hits']], [len(PARTS)])     # extras follow the catalog

    def test_result_shape(self):
        r = self.ix.search('relay')
        self.assertEqual((r['n'], r['extra']), (len(PARTS), 0))
        self.assertEqual(r['words'], ['relay'])


class Handle(unittest.TestCase):
    def setUp(self):
        self.d = tempfile.mkdtemp()
        self.cat = os.path.join(self.d, 'catalog.json')
        with open(self.cat, 'w', encoding='utf-8') as f:
            json.dump({'meta': {}, 'parts': PARTS}, f)

    def tearDown(self):
        shutil.rmtree(self.d)

    def test_ok_and_errors(self):
        r, code = ps.handle(self.cat, self.d, 'q=presure')
        self.assertEqual(code, 200)
        self.assertEqual(r['hits'][0][0], 3)
        self.assertEqual(ps.handle(self.cat, self.d, 'q=')[1], 400)
        self.assertEqual(ps.handle(self.cat, self.d, 'q=' + 'x' * 300)[1], 400)
        self.assertEqual(ps.handle(os.path.join(self.d, 'none.json'), self.d, 'q=a')[1], 503)

    def test_reloads_when_tags_change(self):
        self.assertEqual(ps.handle(self.cat, self.d, 'q=lobby')[0]['hits'], [])
        with open(os.path.join(self.d, 'tags.json'), 'w', encoding='utf-8') as f:
            json.dump([{'k': 'p:5', 't': ['lobby']}], f)
        self.assertEqual([h[0] for h in ps.handle(self.cat, self.d, 'q=lobby')[0]['hits']], [4])


if __name__ == '__main__':
    unittest.main()
