"""Every UI script must parse. A name declared twice with let/const/function in one scope is a SyntaxError that stops
the whole file (two PRs can each add the same name and still merge cleanly). This checks each script's top-level
scope: the statements at its IIFE's two-space indent."""
import os
import re
import unittest

UI = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'ui')
DECL = re.compile(r'^  (let|const|function)\s+(.*)$')


def split_top(s):
    """The declarators of a one-line let/const statement: split at commas outside brackets and strings, stop at ;."""
    out, cur, depth, quote = [], '', 0, None
    for ch in s:
        if quote:
            cur += ch
            if ch == quote:
                quote = None
            continue
        if ch in '"\'`':
            quote = ch
        elif ch in '([{':
            depth += 1
        elif ch in ')]}':
            depth -= 1
        elif depth == 0 and ch in ',;':
            out.append(cur)
            cur = ''
            if ch == ';':
                return out
            continue
        cur += ch
    return out + [cur]


def top_names(text):
    names = []
    for line in text.splitlines():
        m = DECL.match(line)
        if not m:
            continue
        if m.group(1) == 'function':
            fn = re.match(r'(\w+)\s*\(', m.group(2))
            if fn:
                names.append(fn.group(1))
            continue
        for d in split_top(m.group(2)):
            n = re.match(r'\s*([A-Za-z_$][\w$]*)', d)
            if n:
                names.append(n.group(1))
    return names


class NoRedeclare(unittest.TestCase):
    def test_finds_a_duplicate(self):
        js = '(function () {\n  let want = null;\n  const f = (a, b) => a;\n  let res = null, want = "";\n})();\n'
        self.assertEqual(top_names(js), ['want', 'f', 'res', 'want'])

    def test_ui_scripts_declare_each_name_once(self):
        for root, _, files in os.walk(UI):
            for f in files:
                if not f.endswith('.js'):
                    continue
                with open(os.path.join(root, f), encoding='utf-8') as fh:
                    names = top_names(fh.read())
                dup = sorted({n for n in names if names.count(n) > 1})
                self.assertEqual(dup, [], f'{f}: declared twice at top level: {dup}')


if __name__ == '__main__':
    unittest.main()
