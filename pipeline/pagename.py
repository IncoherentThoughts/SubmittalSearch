"""Put the sheet's own page name in its title block.

Visio's SVG export evaluates the title block's page-name field on the background page, so every sheet's title block
reads the background's name (e.g. "Bkgnd-11x17 Horiz"). fix() swaps that text, inside the background (class "bg"),
for the foreground page's name. The export writes the field either as a text's whole content or as a run of tspans
("Bkgnd", "-", "11x17 Horiz"); both are handled. A title that was centred in its cell is re-centred (text-anchor
middle on the cell's rect), since Visio placed it by the old name's width. Idempotent: a fixed sheet no longer
contains the background name.
"""
import re
import xml.etree.ElementTree as ET

SVG, XL = 'http://www.w3.org/2000/svg', 'http://www.w3.org/1999/xlink'
ET.register_namespace('', SVG)
ET.register_namespace('xlink', XL)
S = '{%s}' % SVG
ROOT_PX = 12.0          # the export's root font-size
CHAR_W = 0.5            # rough average glyph width, in ems


def _em(el, inherited):
    m = re.match(r'^([\d.]+)em$', el.get('font-size') or '')
    return inherited * float(m.group(1)) if m else inherited


def _swap(text, names, new):
    """replace the background name in this <text>. -> True if changed"""
    kids = list(text)
    if not kids:
        if (text.text or '') in names:
            text.text = new
            return True
        return False
    for i, k in enumerate(kids):            # a run of tspans whose texts join to a name, nothing between them
        run = ''
        for j in range(i, len(kids)):
            if j > i and (kids[j - 1].tail or '').strip():
                break
            run += kids[j].text or ''
            if run in names:
                kids[i].text = new
                kids[i].tail = kids[j].tail
                for d in kids[i + 1:j + 1]:
                    text.remove(d)
                return True
            if not any(n.startswith(run) for n in names):
                break
    return False


def _recentre(text, old, fs, g):
    """centre a single-line title in its cell's rect if Visio had it centred"""
    if any(k.get('x') or k.get('dy') for k in text) or (text.text or '').strip() and len(text):
        return
    rect = g.find(S + 'rect') if g is not None else None
    try:
        x, rx, rw = float(text.get('x')), float(rect.get('x')), float(rect.get('width'))
    except (TypeError, ValueError, AttributeError):
        return
    size = fs if not len(text) else _em(text[0], fs)
    centre = rx + rw / 2
    if abs(x + len(old) * size * CHAR_W / 2 - centre) <= 0.15 * rw:
        text.set('x', ('%.2f' % centre).rstrip('0').rstrip('.'))
        text.set('text-anchor', 'middle')


def fix(svg, page_name, bg_names):
    """svg text -> svg text with the background name in the title block replaced by page_name (unchanged if none)"""
    names = {n for n in bg_names if n and n != page_name}
    if not page_name or not any(n[:5] in svg for n in names):     # the name may be split over tspans
        return svg
    root = ET.fromstring(svg)
    changed = False

    def walk(el, in_bg, fs, g):
        nonlocal changed
        in_bg = in_bg or 'bg' in (el.get('class') or '').split()
        fs = _em(el, fs)
        if el.tag == S + 'g':
            g = el
        if el.tag == S + 'text':
            if in_bg:
                old = ''.join(el.itertext())
                if _swap(el, names, page_name):
                    changed = True
                    _recentre(el, old, fs, g)
            return
        for c in el:
            walk(c, in_bg, fs, g)

    walk(root, False, ROOT_PX, None)
    return ET.tostring(root, encoding='unicode') if changed else svg


def fix_file(path, page_name, bg_names):
    """fix the SVG at path in place. -> True if it was rewritten"""
    with open(path, encoding='utf-8') as f:
        s = f.read()
    out = fix(s, page_name, bg_names)
    if out == s:
        return False
    with open(path, 'w', encoding='utf-8') as f:
        f.write(out)
    return True
