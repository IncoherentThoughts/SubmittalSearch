import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from engine.build_synonyms import merge_seed, mine, seed_from_glossary  # noqa: E402
from engine.synonyms import Synonyms  # noqa: E402

GLOSSARY = '''# Example glossary

## Equipment

**HPC**:
A heat pump chiller that serves the loop. The scope's long form is "Air-Cooled Heat Pump Chiller".
_Avoid_: HP, chiller unit

**DOAS**:
A dedicated outdoor air system.

**Lead pump**:
The pump that runs first.

**XYZ**:
A device nobody spelled out.
'''


class Seed(unittest.TestCase):
    def test_only_stated_acronym_pairs(self):
        g = seed_from_glossary(GLOSSARY)
        self.assertEqual([x['forms'] for x in g], [
            ['HPC', 'heat pump chiller', 'air-cooled heat pump chiller'],
            ['DOAS', 'dedicated outdoor air system']])
        self.assertTrue(all(x['approved'] and x['source'] == 'glossary' for x in g))

    def test_avoid_list_is_not_a_synonym(self):
        forms = [f for x in seed_from_glossary(GLOSSARY) for f in x['forms']]
        self.assertNotIn('HP', forms)

    def test_merge_never_duplicates_or_overwrites(self):
        have = {'groups': [dict(forms=['HPC', 'heat pump chiller', 'my edit'], approved=False)]}
        self.assertEqual(merge_seed(have, seed_from_glossary(GLOSSARY)), 1)
        self.assertEqual(have['groups'][0]['forms'][-1], 'my edit')
        self.assertEqual(len(have['groups']), 2)


class Miner(unittest.TestCase):
    def test_paren_both_ways_and_tag(self):
        found = mine([('Job A', 'VFD (Variable Frequency Drive) by others'),
                      ('Job B', 'see the Heat Pump Chiller (HPC) panel'),
                      ('Job C', 'HPC-2 HEAT PUMP CHILLER'),
                      ('Job C', 'EXHAUST FAN EF-3')])
        self.assertIn(('VFD', 'variable frequency drive'), found)
        self.assertIn(('HPC', 'heat pump chiller'), found)
        r = found[('HPC', 'heat pump chiller')]
        self.assertEqual((sorted(r['kinds']), len(r['jobs'])), (['paren', 'tag'], 2))
        self.assertIn(('EF', 'exhaust fan'), found)

    def test_initials_only_check_never_create(self):
        found = mine([('Job A', 'HPC-1'), ('Job A', 'Heat Pump Chiller'),        # separate shapes: no pair
                      ('Job A', 'ABC (Not Matching Words)')])                     # initials do not spell it
        self.assertEqual(found, {})


class Expand(unittest.TestCase):
    def test_expansion_and_unapproved(self):
        s = Synonyms([dict(forms=['HPC', 'heat pump chiller']), dict(forms=['RIB', 'relay in a box'], approved=False)])
        self.assertEqual(s.expand(['hpc', 'valve']), [['hpc', 'valve'], ['heat', 'pump', 'chiller', 'valve']])
        self.assertEqual(s.expand(['rib']), [['rib']])


if __name__ == '__main__':
    unittest.main()
