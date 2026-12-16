"""Standard parts on the Parts tab: served from data_dir, matched to the catalog by part number, shown in the mate colour,
and filtered by the header's "Standard only" box."""
import os
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def read(*parts):
    with open(os.path.join(ROOT, *parts), encoding='utf-8') as f:
        return f.read()


class StandardParts(unittest.TestCase):
    def test_served_from_data_dir(self):
        s = read('server.py')
        self.assertIn("if path == '/standard_parts.json':\n            return os.path.join(d, 'standard_parts.json')", s)

    def test_matched_by_part_number(self):
        c = read('ui', 'finder', 'catalog.js')
        self.assertIn('fetch("/standard_parts.json").then(r => (r.ok ? r.json() : null))', c)   # optional: absent file hides the box
        self.assertIn('const m = parts.byNum.get(n);', c)
        self.assertIn('_nosd: true', c)

    def test_box_and_highlight(self):
        app, parts, css = read('ui', 'finder', 'app.js'), read('ui', 'finder', 'parts.js'), read('ui', 'finder', 'parts.css')
        self.assertIn('id="stdToggle" hidden', app)
        self.assertIn('$("#stdToggle").hidden = t !== "parts" || !Catalog.std.list', app)
        self.assertIn('if (std && !p._std) continue;', parts)
        self.assertIn('class="prow${p._std ? " std" : ""}"', parts)
        self.assertIn('.finder .tag.std{background:var(--mate);color:var(--cream)}', css)
        self.assertIn('box-shadow:inset 3px 0 0 var(--mate)', css)


if __name__ == '__main__':
    unittest.main()
