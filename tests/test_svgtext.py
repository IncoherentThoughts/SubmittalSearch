import io
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from engine import svgtext  # noqa: E402

SVG = '''<?xml version="1.0" encoding="UTF-8"?>
<svg xmlns="http://www.w3.org/2000/svg" xmlns:v="http://schemas.microsoft.com/visio/2003/SVGExtensions/"
     viewBox="0 0 1224 792">
  <style type="text/css"><![CDATA[ .st2 {fill:#000;font-family:Calibri;font-size:0.75em} ]]></style>
  <g v:mID="7" v:groupContext="backgroundPage">
    <g id="shape9-5" v:mID="9" v:groupContext="shape" transform="translate(1000,-18)">
      <title>PageNumberBlock</title><v:textRect cx="50" cy="783" width="100" height="18"/>
      <text x="40" y="786">0</text>
    </g>
    <g id="shape12-11" v:mID="12" v:groupContext="shape"><text x="1" y="2">TITLE BLOCK TEXT</text></g>
  </g>
  <g v:mID="26" v:groupContext="foregroundPage">
    <g id="shape3-1" v:mID="3" v:groupContext="shape" transform="translate(1000,-18)">
      <title>PageNumberBlock</title><v:textRect cx="50" cy="783" width="100" height="18"/>
      <text x="40" y="786">3.1</text>
    </g>
    <g id="group10-2" v:mID="10" v:groupContext="group" transform="translate(100,-200)">
      <g id="shape11-3" v:mID="11" v:groupContext="shape" transform="translate(10,-5)">
        <v:textRect cx="30" cy="772" width="60" height="20"/>
        <text x="5" y="775" class="st2"><v:paragraph/>HEAT PUMP<tspan x="5" dy="1.2em">CHILLER</tspan> <tspan>HPC-1</tspan></text>
      </g>
      <g id="shape12-4" v:mID="12" v:groupContext="shape" transform="translate(0,0) rotate(-90)">
        <v:textRect cx="0" cy="0" width="40" height="10"/>
        <text x="0" y="0">Rotated</text>
      </g>
    </g>
    <g id="shape20-9" v:mID="20" v:groupContext="shape" transform="translate(300,-100)">
      <text x="10" y="700" class="st2">No rect</text>
    </g>
    <g id="shape30-10" v:mID="30" v:groupContext="shape">
      <foreignObject x="0" y="0" width="10" height="10"/>
    </g>
  </g>
</svg>'''


class SvgText(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.r = svgtext.extract(io.StringIO(SVG))
        cls.by = {s['mid']: s for s in cls.r['shapes']}

    def test_foreground_only(self):
        self.assertNotIn('TITLE BLOCK TEXT', [s['text'] for s in self.r['shapes']])

    def test_sheet_number_from_foreground_block(self):
        self.assertEqual(self.r['number'], '3.1')
        self.assertNotIn('3', self.by)

    def test_lines_joined_runs_concatenated(self):
        self.assertEqual(self.by['11']['text'], 'HEAT PUMP CHILLER HPC-1')

    def test_ids_and_top_level(self):
        s = self.by['11']
        self.assertEqual((s['el'], s['top']), ('shape11-3', '10'))

    def test_box_through_nested_transforms(self):
        self.assertEqual(self.by['11']['box'], [110.0, 557.0, 60.0, 20.0])

    def test_rotation(self):
        x, y, w, h = self.by['12']['box']
        self.assertEqual((w, h), (10.0, 40.0))

    def test_box_without_text_rect(self):
        x, y, w, h = self.by['20']['box']
        self.assertAlmostEqual(y, 600 - 9, places=1)              # baseline 700 - 100 minus a 9 pt font
        self.assertGreater(w, 0)

    def test_picture_count(self):
        self.assertEqual(self.r['pictures'], 1)


if __name__ == '__main__':
    unittest.main()
