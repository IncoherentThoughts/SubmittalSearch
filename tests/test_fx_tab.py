"""Field examples tab on the Jobs look (#29): cards in the centre, details in the right column, header tools, thumbnail rule,
and every feature kept (alias search, drawings-only, deep link, open in Jobs, click-to-copy without a toast, tags, Escape)."""
import os
import re
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
FINDER = os.path.join(ROOT, 'ui', 'finder')


def finder(name):
    with open(os.path.join(FINDER, name), encoding='utf-8') as f:
        return f.read()


class Layout(unittest.TestCase):
    def setUp(self):
        self.js, self.css = finder('fx.js'), finder('fx.css')

    def test_cards_centre_details_right(self):
        self.assertIn('class="cell fxgrid scroll" id="fxgrid"', self.js)
        self.assertIn('<aside class="col fxside" id="fxside"', self.js)
        self.assertRegex(self.css, r'\.fx\{grid-template-columns:minmax\(0,1fr\) \d+px\}')
        self.assertIn('class="jcard fcard"', self.js)
        self.assertIn('class="cell hd pad fxhead"', self.js)         # header cell, as Jobs' details
        self.assertIn('class="cell band pad"', self.js)               # overview band, as Jobs' list aside

    def test_header_tools_and_count(self):
        self.assertIn('id="exonly"', self.js)
        self.assertIn('With drawings only', self.js)
        self.assertIn('$("#q").insertAdjacentHTML("afterend"', self.js)   # count inside the search box, after the input
        self.assertIn('id="fxcnt"', self.js)
        self.assertIn('attributeFilter: ["hidden"]', self.js)        # shown only while the tab is

    def test_thumbnail_rule(self):
        # cards use the shell's .jcard (its thumbnail rule); the example thumbnails in the panel follow the same rule here
        self.assertIn('background:var(--thumb-dk)', self.css)
        self.assertRegex(self.css, r'html:not\(\.dark\) \.fx \.zm img[^{]*\{filter:invert\(1\)')
        self.assertRegex(self.css, r'html\.dark \.fx \.zm[^{]*\{background:#ebe5dc;filter:brightness\(\.72\)\}')


class Features(unittest.TestCase):
    def setUp(self):
        self.js = finder('fx.js')

    def test_kept(self):
        for code in ('function hit(', 'ABBR', '"#fx/" + slug(m)', '"/jobs/#fx/"', 'Tags.row(', 'Tags.mini(', 'Tags.onChange(',
                     'e.key === "Escape"', '"/fx/data.json"', 'cp(e.path'):
            self.assertIn(code, self.js, code)

    def test_copy_is_the_shells(self):
        self.assertNotRegex(self.js, r'toast|clipboard|execCommand')
        self.assertIn('if (e.target.closest("[data-copy],.utags")) return;', self.js)

    def test_trimmed_text(self):
        for wordy in ('Nothing matches. Try', 'No pilot drawing yet: see', 'Wiring back to the controller', 'placements had no part assigned',
                      'no drawing in pilot', 'Placed ${tot} time'):
            self.assertNotIn(wordy, self.js, wordy)


if __name__ == '__main__':
    unittest.main()
