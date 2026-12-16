import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from engine.search import Engine, QueryError, parse  # noqa: E402
from engine.synonyms import Synonyms  # noqa: E402
from fixtures import SPEC, make_index  # noqa: E402

SYN = Synonyms([dict(forms=['HPC', 'heat pump chiller'], approved=True),
                dict(forms=['RIB', 'relay in a box'], approved=False)])


def texts(r):
    return sorted({it['snippet'] for j in r['jobs'] for s in j['sections'] for sh in s['sheets'] for it in sh['items']})


def kinds(r):
    return {it['snippet']: it['kind'] for j in r['jobs'] for s in j['sections'] for sh in s['sheets'] for it in sh['items']}


class Base(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.e = Engine(make_index(SPEC), SYN)
        cls.plain = Engine(make_index(SPEC))

    def q(self, query, **kw):
        return self.e.search(query, **kw)


class Words(Base):
    def test_case_insensitive(self):
        self.assertEqual(texts(self.q('zone SENSOR')), ['Zone Sensor'])

    def test_all_words_any_order_same_shape(self):
        self.assertEqual(texts(self.q('sensor zone')), ['Zone Sensor'])
        self.assertEqual(texts(self.q('zone relay')), [])          # both exist, never in one shape

    def test_prefix(self):
        self.assertIn('Discharge Air Temperature', texts(self.q('discharge temp')))
        self.assertEqual(kinds(self.q('chill'))['Chillers'], 'prefix')

    def test_one_letter_word_is_exact_only(self):
        self.assertEqual(texts(self.q('s')), ['S/S'])

    def test_typo_five_letters(self):
        k = kinds(self.q('chillre'))
        self.assertEqual(k.get('Chiller enable'), 'typo')

    def test_no_typo_under_five_letters(self):
        self.assertEqual(texts(self.q('pmup')), [])

    def test_rank_exact_prefix_typo(self):
        r = self.q('chiller')
        k = kinds(r)
        self.assertEqual(k['Chiller enable'], 'exact')
        self.assertEqual(k['Chillers'], 'prefix')
        self.assertEqual(r['jobs'][-1]['best'], 'prefix')               # job C only has a prefix hit: ranked last
        sheet = r['jobs'][0]['sections'][0]['sheets'][0]
        order = [it['kind'] for it in sheet['items']]
        self.assertEqual(order, sorted(order, key=('exact', 'prefix', 'typo').index))

    def test_typo_kinds(self):
        for q in ('chillr', 'chiler', 'chilller', 'chilelr'):            # delete, insert, substitute, swap
            self.assertEqual(kinds(self.q(q)).get('Chiller enable'), 'typo', q)
        self.assertEqual(texts(self.q('chlilre')), [])                  # two edits

    def test_no_regex(self):
        self.assertEqual(texts(self.q('ch.*r')), [])

    def test_no_or(self):
        self.assertEqual(texts(self.q('zone OR relay')), [])           # OR is just a word to find
        self.assertEqual(texts(self.q('zone | relay')), [])


class Tags(Base):
    def test_word_finds_tag_head(self):
        t = texts(self.plain.search('HPC'))
        self.assertIn('HPC-1 Heat Pump Chiller', t)
        self.assertIn('HPC-2A', t)

    def test_tag_boundary(self):
        t = texts(self.plain.search('HPC-1'))
        self.assertIn('HPC-1 Heat Pump Chiller', t)
        self.assertIn('HPC1 lead', t)                                   # HPC1 is the same tag as HPC-1
        self.assertNotIn('HPC-10', t)

    def test_shorter_word_does_not_hit_tag(self):
        self.assertNotIn('HPC-1 Heat Pump Chiller', texts(self.plain.search('HP')))


class Quotes(Base):
    def test_phrase_in_order(self):
        self.assertEqual(texts(self.plain.search('"heat pump"')),
                         ['HPC-1 Heat Pump Chiller', 'heat pump chiller interlock'])
        self.assertNotIn('Pump Heat Exchanger', texts(self.plain.search('"heat pump"')))

    def test_phrase_no_typo_no_prefix(self):
        self.assertEqual(texts(self.plain.search('"chillre"')), [])
        self.assertEqual(texts(self.plain.search('"chill"')), [])

    def test_phrase_keeps_synonyms(self):
        t = texts(self.q('"HPC"'))
        self.assertIn('heat pump chiller interlock', t)

    def test_literal_no_synonyms(self):
        t = texts(self.q('="HPC"'))
        self.assertIn('HPC-10', t)                                     # literal substring
        self.assertNotIn('heat pump chiller interlock', t)

    def test_literal_punctuation(self):
        self.assertEqual(texts(self.q('="s/s"')), ['S/S'])


class Synonym(Base):
    def test_empty_list_hook(self):
        e = Engine(make_index(SPEC), Synonyms([]))
        self.assertEqual(texts(e.search('HPC-2A')), ['HPC-2A'])
        self.assertNotIn('HPC-2A', texts(e.search('heat pump chiller')))
        self.assertEqual(Synonyms([]).expand(['hpc']), [['hpc']])

    def test_both_directions(self):
        self.assertIn('heat pump chiller interlock', texts(self.q('HPC')))
        self.assertIn('HPC-2A', texts(self.q('heat pump chiller')))

    def test_unapproved_group_unused(self):
        self.assertEqual(texts(self.q('"relay in a box"')), [])

    def test_inside_a_longer_part(self):
        self.assertIn('heat pump chiller interlock', texts(self.q('hpc interlock')))


class Compound(Base):
    def test_together_job(self):
        r = self.q('"HPC" + "RIB"')
        self.assertEqual([j['name'] for j in r['jobs']], ['Job A', 'Job B'])   # B: HPC via synonym, RIB elsewhere

    def test_together_section(self):
        r = self.q('"VFD" + "zone sensor"', together='section')
        self.assertEqual(r['jobs'], [])                                # different drawing files of job A
        r = self.q('"VFD" + "zone sensor"', together='job')
        self.assertEqual([j['name'] for j in r['jobs']], ['Job A'])

    def test_together_sheet(self):
        r = self.q('"RIB" + "S/S"', together='sheet')
        self.assertEqual([sh['key'] for j in r['jobs'] for s in j['sections'] for sh in s['sheets']], ['a1'])

    def test_part_index_and_counts(self):
        r = self.q('"HPC" + "RIB"')
        a = r['jobs'][0]
        self.assertEqual(len(a['by_part']), 2)
        self.assertTrue(all(n > 0 for n in a['by_part']))
        self.assertEqual({it['part'] for s in a['sections'] for sh in s['sheets'] for it in sh['items']}, {0, 1})

    def test_minus_excludes_containers(self):
        r = self.q('"HPC" + "RIB" - "VFD"')
        self.assertEqual([j['name'] for j in r['jobs']], ['Job B'])
        r = self.q('chiller -vfd', together='sheet')
        self.assertNotIn('a3', [sh['key'] for j in r['jobs'] for s in j['sections'] for sh in s['sheets']])

    def test_hyphen_inside_word_is_not_minus(self):
        self.assertEqual([p.raw for p in parse('HPC-1 lead')], ['HPC-1 lead'])
        self.assertEqual([(p.sign, p.mode, p.raw) for p in parse('chiller - "VFD"')],
                         [('+', 'words', 'chiller'), ('-', 'phrase', 'VFD')])

    def test_errors(self):
        with self.assertRaises(QueryError):
            parse('"open')
        with self.assertRaises(QueryError):
            parse('- vfd')
        with self.assertRaises(QueryError):
            parse('')


class Scopes(Base):
    def test_all_job_section_page(self):
        self.assertEqual(len(self.q('chiller')['jobs']), 3)
        self.assertEqual([j['name'] for j in self.q('chiller', scope='job:job1')['jobs']], ['Job B'])
        r = self.q('temp', scope={'level': 'section', 'job': 'job0', 'section': '02 - Misc.vsdx'})
        self.assertEqual(texts(r), ['Discharge Air Temp'])
        r = self.q('pump', scope='page:job0/a2')
        self.assertEqual(texts(r), ['Pump Heat Exchanger'])

    def test_scope_narrows_together(self):
        r = self.q('"VFD" + "zone sensor"', scope='page:job0/a3', together='job')
        self.assertEqual(r['effective_together'], 'sheet')
        self.assertEqual(r['jobs'], [])

    def test_bad_scope(self):
        with self.assertRaises(QueryError):
            self.q('x', scope='job:nope')


class Output(Base):
    def test_item_fields(self):
        it = self.q('zone sensor')['jobs'][0]['sections'][0]['sheets'][0]['items'][0]
        self.assertEqual(set(it), {'part', 'kind', 'el', 'mid', 'top', 'box', 'snippet', 'marks'})
        self.assertEqual(len(it['box']), 4)
        self.assertEqual([it['snippet'][a:b] for a, b in it['marks']], ['Zone', 'Sensor'])

    def test_sheet_fields(self):
        sh = self.q('zone sensor')['jobs'][0]['sections'][0]['sheets'][0]
        self.assertEqual(sh['pictures'], 1)
        self.assertEqual(sh['hits'], 1)

    def test_truncation_keeps_counts(self):
        r = self.e.search('chiller', max_items=1)
        self.assertTrue(r['truncated'])
        self.assertGreater(r['total'], 1)

    def test_truncation_keeps_every_hit_sheet(self):
        # the All-jobs "where" line ranks a job's sheets by hits: every sheet with a hit is
        # listed with its full count even when its items were cut by max_items
        full, cut = self.e.search('chiller'), self.e.search('chiller', max_items=1)
        sheets = lambda r: {(j['id'], sh['key']): sh['hits'] for j in r['jobs'] for s in j['sections'] for sh in s['sheets']}
        self.assertEqual(sheets(cut), sheets(full))
        self.assertEqual(sum(sheets(cut).values()), cut['total'])
        self.assertTrue(any(not sh['items'] for j in cut['jobs'] for s in j['sections'] for sh in s['sheets']))


if __name__ == '__main__':
    unittest.main()
