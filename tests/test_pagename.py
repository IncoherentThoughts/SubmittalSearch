"""Title block shows the sheet's own page name, not the background's (pipeline/pagename.py). Synthetic SVGs only."""
import os, sys, unittest
import xml.etree.ElementTree as ET

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'pipeline'))
import pagename  # noqa: E402

S = '{http://www.w3.org/2000/svg}'
BG = 'Bkgnd-Wide'


def page(bg_body, fg_body=''):
    return ('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1224 792">'
            f'<g class="bg">{bg_body}</g><g class="fg">{fg_body}</g></svg>')


def texts(svg):
    return [(''.join(t.itertext()), t.get('x'), t.get('text-anchor')) for t in ET.fromstring(svg).iter(S + 'text')]


class PageName(unittest.TestCase):
    def test_whole_text_replaced_and_centred(self):
        svg = page('<g><rect x="0" y="700" width="230" height="50"/>'
                   '<text x="80" y="720" font-size="1em">Bkgnd-Wide</text></g>')
        out = pagename.fix(svg, 'Pump Panel', [BG])
        self.assertEqual(texts(out), [('Pump Panel', '115', 'middle')])

    def test_tspan_run_replaced(self):
        svg = page('<g><rect x="0" y="700" width="300" height="9"/><text x="125" y="720" font-size="1em">'
                   '<tspan font-size="0.667em">Bkgnd</tspan><tspan font-size="0.667em">-</tspan>'
                   '<tspan font-size="0.667em">Wide</tspan></text></g>')
        out = pagename.fix(svg, 'Pump Panel', [BG])
        self.assertEqual(texts(out), [('Pump Panel', '150', 'middle')])
        self.assertEqual(len(list(next(ET.fromstring(out).iter(S + 'text')))), 1)

    def test_labelled_left_aligned_keeps_label_and_position(self):
        svg = page('<g><rect x="0" y="700" width="216" height="27"/><text x="4" y="710">NAME:'
                   '<tspan x="4" dy="1.2em">Bkgnd</tspan><tspan>-</tspan><tspan>Wide</tspan></text></g>')
        out = pagename.fix(svg, 'Pump Panel', [BG])
        self.assertEqual(texts(out), [('NAME:Pump Panel', '4', None)])

    def test_foreground_text_untouched(self):
        svg = page('', '<text x="10" y="10">Bkgnd-Wide</text>')
        self.assertEqual(pagename.fix(svg, 'Pump Panel', [BG]), svg)

    def test_other_text_and_partial_matches_untouched(self):
        svg = page('<text x="1" y="1">Bkgnd-Wide extra</text><text x="1" y="2"><tspan>Bkgnd</tspan><tspan>-X</tspan></text>')
        self.assertEqual(pagename.fix(svg, 'Pump Panel', [BG]), svg)

    def test_idempotent_and_escaped(self):
        svg = page('<text x="1" y="1">Bkgnd-Wide</text>')
        once = pagename.fix(svg, 'A & B <1>', [BG])
        self.assertIn('A &amp; B &lt;1&gt;', once)
        self.assertEqual(pagename.fix(once, 'A & B <1>', [BG]), once)


if __name__ == '__main__':
    unittest.main()
