"""Shape text and boxes from one raw Visio SVG export (no Visio needed).

Only the foreground page is read (title-block / background text repeats on every sheet). For every shape group that
shows text it returns:
  text  the text as drawn (all <text> children of the shape, lines joined with a space)
  el    the group's SVG id ("shape12-34"); kept by the slimmed SVG, so the viewer can measure the exact text box
  mid   Visio shape ID (v:mID); top = the top-level shape's ID (slimmed SVGs tag top-level groups data-s=<top>)
  box   [x, y, w, h] in viewBox units (72 per inch, y down): the shape's text block (v:textRect) run through every
        transform above it; when a shape has no textRect, a box estimated from the text position and font size.
Plus the number of picture shapes (embedded EMF / bitmaps: foreignObject) whose text cannot be searched, and the
sheet number shown in a foreground PageNumberBlock shape, if any.
"""
import math
import re
import xml.etree.ElementTree as ET

S = '{http://www.w3.org/2000/svg}'
V = '{http://schemas.microsoft.com/visio/2003/SVGExtensions/}'
_TF = re.compile(r'(matrix|translate|scale|rotate)\s*\(([^)]*)\)')
_FS = re.compile(r'\.(st\d+)\s*\{[^}]*?font-size:\s*([\d.]+)(em|pt|px)?')


def _mul(a, b):
    """3x2 affine matrices as (a, b, c, d, e, f): x' = a*x + c*y + e, y' = b*x + d*y + f"""
    return (a[0] * b[0] + a[2] * b[1], a[1] * b[0] + a[3] * b[1],
            a[0] * b[2] + a[2] * b[3], a[1] * b[2] + a[3] * b[3],
            a[0] * b[4] + a[2] * b[5] + a[4], a[1] * b[4] + a[3] * b[5] + a[5])


IDENT = (1.0, 0.0, 0.0, 1.0, 0.0, 0.0)


def parse_transform(s):
    m = IDENT
    for op, args in _TF.findall(s or ''):
        v = [float(x) for x in re.split(r'[\s,]+', args.strip()) if x]
        if op == 'translate':
            t = (1, 0, 0, 1, v[0], v[1] if len(v) > 1 else 0)
        elif op == 'scale':
            t = (v[0], 0, 0, v[1] if len(v) > 1 else v[0], 0, 0)
        elif op == 'rotate':
            r = math.radians(v[0])
            t = (math.cos(r), math.sin(r), -math.sin(r), math.cos(r), 0, 0)
            if len(v) == 3:
                t = _mul(_mul((1, 0, 0, 1, v[1], v[2]), t), (1, 0, 0, 1, -v[1], -v[2]))
        else:
            t = tuple(v[:6])
        m = _mul(m, t)
    return m


def _apply(m, x, y):
    return m[0] * x + m[2] * y + m[4], m[1] * x + m[3] * y + m[5]


def _bbox(m, x, y, w, h):
    pts = [_apply(m, px, py) for px, py in ((x, y), (x + w, y), (x + w, y + h), (x, y + h))]
    xs, ys = [p[0] for p in pts], [p[1] for p in pts]
    return [round(min(xs), 1), round(min(ys), 1), round(max(xs) - min(xs), 1), round(max(ys) - min(ys), 1)]


def _min_box(box, text, size=9.0):
    """1-D shapes (wire labels) often have a zero-width or zero-height text block: grow it around its center"""
    x, y, w, h = box
    if w < 4:
        nw = max(min(len(text), 40) * size * 0.5, 8.0)
        x, w = x + w / 2 - nw / 2, nw
    if h < 4:
        nh = size * 1.25
        y, h = y + h / 2 - nh / 2, nh
    return [round(x, 1), round(y, 1), round(w, 1), round(h, 1)]


def _text_of(el):
    """text of one <text> element: style runs concatenated, a space at each new line (tspan with x/dy, newline char)"""
    out = []

    def walk(e, first):
        tag = e.tag
        if tag == V + 'newlineChar' or (tag == S + 'tspan' and not first and (e.get('dy') or e.get('x'))):
            out.append(' ')
        if e.text and not tag.startswith(V):
            out.append(e.text)
        for i, c in enumerate(e):
            walk(c, False)
            if c.tail:
                out.append(c.tail)

    walk(el, True)
    return re.sub(r'\s+', ' ', ''.join(out)).strip()


def _font_sizes(root):
    """class -> font size in viewBox units (Visio writes em of a 12 pt base)"""
    css = ''.join(st.text or '' for st in root.iter(S + 'style'))
    out = {}
    for cls, val, unit in _FS.findall(css):
        out[cls] = float(val) * (12.0 if unit in ('em', '') else 1.0)
    return out


def extract(src):
    """src: path or file object of a raw Visio SVG. -> dict(shapes=[...], pictures=n, number=str)"""
    root = ET.parse(src).getroot()
    fsz = _font_sizes(root)
    fg = next((g for g in root.iter(S + 'g') if g.get(V + 'groupContext') == 'foregroundPage'), None)
    res = dict(shapes=[], pictures=0, number='')
    if fg is None:
        return res
    res['pictures'] = sum(1 for _ in fg.iter(S + 'foreignObject'))

    def walk(g, m, top):
        m = _mul(m, parse_transform(g.get('transform')))
        mid = g.get(V + 'mID')
        if mid is not None and top is None:
            top = mid
        texts = [c for c in g if c.tag == S + 'text']
        if mid is not None and texts:
            text = ' '.join(t for t in (_text_of(c) for c in texts) if t)
            title = g.findtext(S + 'title') or ''
            if title == 'PageNumberBlock' and top == mid:
                res['number'] = text
            elif text:
                tr = g.find(V + 'textRect')
                if tr is not None:
                    cx, cy, w, h = (float(tr.get(k, 0)) for k in ('cx', 'cy', 'width', 'height'))
                    box = _bbox(m, cx - w / 2, cy - h / 2, w, h)
                else:
                    t0 = texts[0]
                    size = fsz.get((t0.get('class') or '').split(' ')[0], 12.0)
                    x, y = float(t0.get('x', 0)), float(t0.get('y', 0))
                    box = _bbox(m, x, y - size, max(len(text) * size * 0.5, size), size * 1.25)
                box = _min_box(box, text)
                res['shapes'].append(dict(text=text, el=g.get('id') or '', mid=mid, top=top, box=box))
        for c in g:
            if c.tag == S + 'g':
                walk(c, m, top)

    m0 = parse_transform(fg.get('transform'))     # the page group itself carries the page's mID: not a shape
    for c in fg:
        if c.tag == S + 'g':
            walk(c, m0, None)
    return res
