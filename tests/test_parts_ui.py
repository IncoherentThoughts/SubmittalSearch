"""Parts tab on the Jobs look (#28): makers left, the list in a centre cell, details in a right panel built from the
shell's pieces (.cell, .ch, .hd, .kv, click-to-copy); what Parts does is unchanged."""
import os
import re
import unittest

UI = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'ui', 'finder')


def read(name):
    with open(os.path.join(UI, name), encoding='utf-8') as f:
        return f.read()


class Layout(unittest.TestCase):
    def setUp(self):
        self.js, self.css = read('parts.js'), read('parts.css')

    def test_list_and_panel_are_cells(self):
        self.assertIn('class="pv"', self.js)
        self.assertIn('class="cell plcell"', self.js)
        self.assertIn('<div class="ch">', self.js)                  # Jobs cell header
        self.assertIn('class="col pside"', self.js)
        self.assertIn('class="cell hd pad"', self.js)               # details header cell, as Jobs
        self.assertIn('class="kv"', self.js)
        self.assertIn('class="cell band pad"', self.js)             # catalog band before a part is picked
        self.assertIn('#main:has(>.pv)', self.css)

    def test_makers_stay_in_the_nav(self):
        for s in ('data-pm=""', 'data-pcustom="1"', 'All parts', 'Custom parts', 'Makers'):
            self.assertIn(s, self.js)

    def test_copy_uses_the_shell(self):
        self.assertIn('cp(p.PartNumber)', self.js)
        self.assertIn('cp(p.ID)', self.js)
        self.assertIn('data-copy="${esc(cmd)}"', self.js)

    def test_freshness_is_shown(self):
        self.assertIn('"Behind the parts DB" : "Current"', self.js)
        self.assertIn('/after the export/', self.js)

    def test_search_is_the_servers(self):
        """matching and ranking come from /api/parts/search (#83); the tab keeps its filters and the 150-row cap."""
        self.assertIn('/api/parts/search?q=', self.js)
        self.assertNotIn('s = 30', self.js)
        self.assertIn('R.n !== P.list.length || R.extra !== S.extra.length', self.js)   # record numbers line up
        self.assertIn('P.list.concat(S.extra)', self.js)
        self.assertIn('hits.slice(0, 150)', self.js)
        self.assertIn('mark(t, terms)', self.js)

    def test_assign_part_fields(self):
        fields = re.findall(r'\["(\w+)", p\.', self.js)
        self.assertEqual(fields, ['PartID', 'PartNumber', 'Manufacturer', 'Description', 'SubmittalSheet',
                                  'InstallationDetails', 'Category', 'IsCustomPart'])
        self.assertIn('xmlassign.py', self.js)
        self.assertIn('--batch', self.js)

    def test_shape_cards_and_part_links(self):
        self.assertIn('Shapes.card(x.s, x.ks, null, null, true)', self.js)
        self.assertIn('closest("[data-part]")', self.js)


if __name__ == '__main__':
    unittest.main()
