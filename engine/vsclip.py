"""Visio's own clipboard format for shapes, built from a .vsdx with no Visio (Copy to Visio, issue #66).

Visio's clipboard format `Visio 15.0 Shapes` is a small .vsdx package (zip): the document part, the masters the
shapes use, and one page holding the shapes. build() makes one from a drawing page and a list of top-level shape ids:

  [Content_Types].xml        Defaults for rels / xml and the source's Defaults for the copied parts' extensions,
                             the source's Overrides for copied parts, our own for the parts written here
  _rels/.rels                -> the document part (the source's, verbatim: stylesheets, fonts)
  document rels              -> masters.xml, pages.xml, windows.xml (an empty <Windows/>)
  visio/masters/masters.xml  the source <Master> elements the selection uses (every Master='N' in the shape slices),
                             <Rel r:id> renumbered; each master part verbatim at its source path, with its own rels
                             and their targets
  visio/pages/pages.xml      one page: the source page's PageSheet without its User section
  visio/pages/page1.xml      the selected top-level <Shape> elements as raw slices of the source page (never
                             re-serialised), r:ids renumbered; the <Connect> rows between selected shapes
  page1 rels                 the masters used + the parts the shapes point at (pictures, embeddings), copied at their
                             source paths with their own rels and targets

Parts are found by following the package's relationship files, never by fixed paths. Shapes keep their source IDs,
UniqueIDs and position. Lines glued to shapes outside the selection paste unglued, as with Visio's own copy.

Never copied (SystemDraw users don't copy these between sheets), see excluded():
  cable / cable-end / zone   User.ShapeClass Cable / Cable Dup / Zone: the shape's own row, else its master's top shape
  list                       an embedded Excel object (ForeignType='Object' whose embedding is .xlsx / .xls / .xlsm)
  guide                      a page guide (Type='Guide')
"""
import io
import posixpath
import re
import zipfile

R_DOC = 'http://schemas.microsoft.com/visio/2010/relationships/document'
R_PAGES = 'http://schemas.microsoft.com/visio/2010/relationships/pages'
R_PAGE = 'http://schemas.microsoft.com/visio/2010/relationships/page'
R_MASTERS = 'http://schemas.microsoft.com/visio/2010/relationships/masters'
R_MASTER = 'http://schemas.microsoft.com/visio/2010/relationships/master'
R_WINDOWS = 'http://schemas.microsoft.com/visio/2010/relationships/windows'
NS_REL = 'http://schemas.openxmlformats.org/package/2006/relationships'
NS_CT = 'http://schemas.openxmlformats.org/package/2006/content-types'
CT_REL = 'application/vnd.openxmlformats-package.relationships+xml'
HEAD = "<?xml version='1.0' encoding='utf-8' ?>\n"
VNS = ("xmlns='http://schemas.microsoft.com/office/visio/2012/main' "
       "xmlns:r='http://schemas.openxmlformats.org/officeDocument/2006/relationships' xml:space='preserve'")
OUT_MASTERS, OUT_PAGES, OUT_PAGE, OUT_WINDOWS = ('visio/masters/masters.xml', 'visio/pages/pages.xml',
                                                 'visio/pages/page1.xml', 'visio/windows.xml')
CT_OWN = {OUT_MASTERS: 'application/vnd.ms-visio.masters+xml', OUT_PAGES: 'application/vnd.ms-visio.pages+xml',
          OUT_PAGE: 'application/vnd.ms-visio.page+xml', OUT_WINDOWS: 'application/vnd.ms-visio.windows+xml'}

CLASSES = {'Cable': 'cable', 'Cable Dup': 'cable-end', 'Zone': 'zone'}
LIST_EXT = ('.xlsx', '.xls', '.xlsm')
REASONS = {'cable': 'cable', 'cable-end': 'cable far end', 'zone': 'cable zone', 'list': 'list',
           'guide': 'guide', 'not-found': 'not on this sheet'}

_ATTRS = r"""(?:[^>"']|"[^"]*"|'[^']*')*"""
TAG = re.compile(r'<Shape\b%s?/>|<Shape\b%s>|</Shape>' % (_ATTRS, _ATTRS))
CLASS = re.compile(r"""<Row\b[^>]*\bN=['"]ShapeClass['"][^>]*>\s*<Cell\b[^>]*?\bN=['"]Value['"][^>]*?\bV=(?:'([^']*)'|"([^"]*)")""")
RID = re.compile(r"""\br:id=(['"])([^'"]+)\1""")


def attr(tag, name):
    """Value of attribute name in a start tag (either quote style), or None."""
    m = re.search(r"""\b%s=(?:'([^']*)'|"([^"]*)")""" % name, tag)
    return None if m is None else (m.group(1) if m.group(1) is not None else m.group(2))


def unesc(s):
    return s.replace('&lt;', '<').replace('&gt;', '>').replace('&quot;', '"').replace('&apos;', "'").replace('&amp;', '&')


def rels_path(part):
    d, b = posixpath.split(part)
    return posixpath.join(d, '_rels', b + '.rels')


def esc(s):
    return s.replace('&', '&amp;').replace('<', '&lt;').replace('>', '&gt;').replace('"', '&quot;')


def relxml(items):
    """A rels part from (id, type, target[, external]) items."""
    return ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n<Relationships xmlns="%s">' % NS_REL +
            ''.join('<Relationship Id="%s" Type="%s" Target="%s"%s/>' % (
                esc(i[0]), esc(i[1]), esc(i[2]), ' TargetMode="External"' if len(i) > 3 and i[3] else '')
                for i in items) + '</Relationships>')


def top_shapes(xml):
    """[(shape id, start, end)] of the top-level <Shape> elements of the first <Shapes> in xml (a page or a master's
    contents), as offsets into xml: raw slices, nested groups and self-closing shapes included."""
    s = xml.find('<Shapes>')
    if s < 0:
        return []
    e = xml.rfind('</Shapes>')
    out, depth, start, sid = [], 0, 0, None
    for m in TAG.finditer(xml, s, e):
        t = m.group(0)
        if t.startswith('</'):
            depth -= 1
            if depth == 0:
                out.append((sid, start, m.end()))
        elif t.endswith('/>'):
            if depth == 0:
                out.append((attr(t, 'ID'), m.start(), m.end()))
        else:
            if depth == 0:
                start, sid = m.start(), attr(t, 'ID')
            depth += 1
    return out


def head(shape_xml):
    """The shape's own part of a slice: everything before its sub-shapes."""
    i = shape_xml.find('<Shapes>')
    return shape_xml if i < 0 else shape_xml[:i]


def own_class(shape_xml):
    """User.ShapeClass written on the shape itself ('' when absent or empty)."""
    m = CLASS.search(head(shape_xml))
    return unesc(m.group(1) if m and m.group(1) is not None else (m.group(2) if m else '') or '')


class Package:
    """A .vsdx opened read-only, its parts found through the relationship files."""

    def __init__(self, path_or_file):
        self.z = zipfile.ZipFile(path_or_file)
        self.names = set(self.z.namelist())
        self._rels, self._text, self._masters, self._mclass = {}, {}, None, {}
        self.document = self.target('', R_DOC)
        self.pages_part = self.target(self.document, R_PAGES)
        self.masters_part = self.target(self.document, R_MASTERS)

    def close(self):
        self.z.close()

    def read(self, part):
        return self.z.read(part)

    def text(self, part):
        if part not in self._text:
            self._text[part] = self.z.read(part).decode('utf-8')
        return self._text[part]

    def rels(self, part):
        """{rel id: (type, target part, external)} of part ('' = the package root)."""
        if part not in self._rels:
            p = '_rels/.rels' if part == '' else rels_path(part)
            out = {}
            if p in self.names:
                base = posixpath.dirname(part)
                for m in re.finditer(r'<Relationship\b(%s)/?>' % _ATTRS, self.z.read(p).decode('utf-8')):
                    a = m.group(1)
                    ext = (attr(a, 'TargetMode') or '') == 'External'
                    tgt = unesc(attr(a, 'Target') or '')
                    if not ext:
                        tgt = tgt.lstrip('/') if tgt.startswith('/') else posixpath.normpath(posixpath.join(base, tgt))
                    out[attr(a, 'Id')] = (attr(a, 'Type'), tgt, ext)
            self._rels[part] = out
        return self._rels[part]

    def target(self, part, rtype):
        for t, tgt, ext in self.rels(part).values():
            if t == rtype and not ext:
                return tgt
        return None

    def page(self, page_id):
        """(page element xml, page part) for the page with this ID, or (None, None)."""
        if not self.pages_part:
            return None, None
        x = self.text(self.pages_part)
        for m in re.finditer(r'<Page\b%s>' % _ATTRS, x):
            if attr(m.group(0), 'ID') == str(page_id):
                end = x.find('</Page>', m.end())
                el = x[m.start():end + len('</Page>')]
                r = re.search(r'<Rel\b[^>]*>', el)
                rel = self.rels(self.pages_part).get(attr(r.group(0), 'r:id') if r else None)
                return el, rel[1] if rel else None
        return None, None

    def masters(self):
        """{master ID: (<Master> element xml, master part)}"""
        if self._masters is None:
            self._masters = {}
            if self.masters_part:
                x = self.text(self.masters_part)
                mr = self.rels(self.masters_part)
                for m in re.finditer(r'<Master\b%s>' % _ATTRS, x):
                    end = x.find('</Master>', m.end())
                    el = x[m.start():end + len('</Master>')]
                    r = re.search(r'<Rel\b[^>]*>', el)
                    rel = mr.get(attr(r.group(0), 'r:id') if r else None)
                    self._masters[attr(m.group(0), 'ID')] = (el, rel[1] if rel else None)
        return self._masters

    def master_class(self, mid):
        """User.ShapeClass of master mid's top shape ('' if none)."""
        if mid not in self._mclass:
            el, part = self.masters().get(mid, (None, None))
            c = ''
            if part and part in self.names:
                x = self.text(part)
                tops = top_shapes(x)
                if tops:
                    c = own_class(x[tops[0][1]:tops[0][2]])
            self._mclass[mid] = c
        return self._mclass[mid]

    def excluded(self, shape_xml, page_part):
        """Why a top-level shape is never copied ('cable', 'cable-end', 'zone', 'list', 'guide'), or None."""
        t = TAG.match(shape_xml).group(0)
        if attr(t, 'Type') == 'Guide':
            return 'guide'
        c = own_class(shape_xml)
        if not c and attr(t, 'Master'):
            c = self.master_class(attr(t, 'Master'))
        if c in CLASSES:
            return CLASSES[c]
        if re.search(r"""\bForeignType=['"]Object['"]""", shape_xml):
            pr = self.rels(page_part)
            for _, rid in RID.findall(shape_xml):
                r = pr.get(rid)
                if r and not r[2] and r[1].lower().endswith(LIST_EXT):
                    return 'list'
        return None

    def sheet(self, page_id):
        """(page part, page xml, {top shape id: slice}) for a page; page part None when the page is unknown."""
        _, part = self.page(page_id)
        if not part or part not in self.names:
            return None, '', {}
        x = self.text(part)
        return part, x, {sid: x[a:b] for sid, a, b in top_shapes(x)}


def list_ids(path, page_ids):
    """{page id: {ids of the page's top-level lists}} for the given pages of a drawing (used by build_shapes)."""
    p = Package(path)
    try:
        out = {}
        for pid in page_ids:
            part, _, tops = p.sheet(pid)
            out[pid] = {sid for sid, x in tops.items() if part and p.excluded(x, part) == 'list'}
        return out
    finally:
        p.close()


def build(path, page_id, shape_ids):
    """Build the `Visio 15.0 Shapes` package for top-level shapes of page page_id of the .vsdx at path.
    -> dict(data=bytes or None (nothing copyable), copied=[ids], left_out=[{id, reason}], masters=[names]).
    Raises KeyError when the page is not in the drawing."""
    p = Package(path)
    try:
        return _build(p, str(page_id), [str(s) for s in shape_ids])
    finally:
        p.close()


def _build(p, page_id, ids):
    page_part, _, tops = p.sheet(page_id)
    if not page_part:
        raise KeyError(page_id)
    page_el = p.page(page_id)[0]
    copied, left_out, slices, seen = [], [], [], set()
    for sid in ids:
        if sid in seen:
            continue
        seen.add(sid)
        x = tops.get(sid)
        why = 'not-found' if x is None else p.excluded(x, page_part)
        if why:
            left_out.append(dict(id=sid, reason=why))
        else:
            copied.append(sid)
            slices.append(x)
    if not slices:
        return dict(data=None, copied=[], left_out=left_out, masters=[])

    files = {}                        # out part -> bytes (copied parts keep their source path)

    def carry(src):
        """Copy a source part with its rels file and their internal targets, recursively."""
        if src in files or src not in p.names:
            return
        files[src] = p.read(src)
        rp = rels_path(src)
        if rp in p.names:
            files[rp] = p.read(rp)
            for _, tgt, ext in p.rels(src).values():
                if not ext:
                    carry(tgt)

    # the page's own parts the shapes point at (pictures, OLE embeddings): renumbered r:ids
    prels, new_rid, extra = p.rels(page_part), {}, []

    def rerel(m):
        rid = m.group(2)
        if rid not in prels:
            return m.group(0)
        if rid not in new_rid:
            typ, tgt, ext = prels[rid]
            new_rid[rid] = 'rIdP%d' % (len(new_rid) + 1)
            if not ext:
                carry(tgt)
                tgt = posixpath.relpath(tgt, posixpath.dirname(OUT_PAGE))
            extra.append((new_rid[rid], typ, tgt, ext))
        return 'r:id=%s%s%s' % (m.group(1), new_rid[rid], m.group(1))

    shapes = ''.join(RID.sub(rerel, x) for x in slices)

    # glue between selected shapes: <Connect> rows whose both ends are inside the selection
    inside = set()
    for x in slices:
        inside.update(attr(t.group(0), 'ID') for t in TAG.finditer(x) if not t.group(0).startswith('</'))
    px = p.text(page_part)
    conns = [m.group(0) for m in re.finditer(r'<Connect\b%s/>' % _ATTRS, px)
             if attr(m.group(0), 'FromSheet') in inside and attr(m.group(0), 'ToSheet') in inside]

    # masters used anywhere in the slices
    mi = p.masters()
    used = sorted({m for m in re.findall(r"""\bMaster=['"](\d+)['"]""", shapes) if m in mi and mi[m][1]}, key=int)
    mels, mrels, page_mrels, names = [], [], [], []
    for i, mid in enumerate(used, 1):
        el, mpart = mi[mid]
        carry(mpart)
        mels.append(re.sub(r"""(<Rel\b[^>]*?\br:id=)(['"])[^'"]+\2""", r'\g<1>\g<2>rId%d\g<2>' % i, el, count=1))
        mrels.append(('rId%d' % i, R_MASTER, posixpath.relpath(mpart, posixpath.dirname(OUT_MASTERS))))
        page_mrels.append(('rIdM%d' % i, R_MASTER, posixpath.relpath(mpart, posixpath.dirname(OUT_PAGE))))
        names.append(unesc(attr(re.match(r'<Master\b%s>' % _ATTRS, el).group(0), 'NameU') or ''))

    # the document part, verbatim, with new rels (masters, pages, windows only)
    doc = p.document
    files[doc] = p.read(doc)
    dd = posixpath.dirname(doc)
    files[rels_path(doc)] = relxml([('rId1', R_MASTERS, posixpath.relpath(OUT_MASTERS, dd)),
                                    ('rId2', R_PAGES, posixpath.relpath(OUT_PAGES, dd)),
                                    ('rId3', R_WINDOWS, posixpath.relpath(OUT_WINDOWS, dd))]).encode('utf-8')

    sheet = re.search(r'<PageSheet\b.*?</PageSheet>', page_el, re.S)
    sheet = re.sub(r"""<Section\b[^>]*\bN=['"]User['"][^>]*>.*?</Section>""", '', sheet.group(0), flags=re.S) if sheet else ''
    own = {
        '_rels/.rels': relxml([('rId1', R_DOC, doc)]),
        OUT_WINDOWS: HEAD + "<Windows ClientWidth='0' ClientHeight='0' %s/>" % VNS,
        OUT_MASTERS: HEAD + '<Masters %s>%s</Masters>' % (VNS, ''.join(mels)),
        rels_path(OUT_MASTERS): relxml(mrels),
        OUT_PAGES: HEAD + "<Pages %s><Page ID='0' NameU='Page-1' Name='Page-1'>%s<Rel r:id='rId1'/></Page></Pages>" % (VNS, sheet),
        rels_path(OUT_PAGES): relxml([('rId1', R_PAGE, posixpath.basename(OUT_PAGE))]),
        OUT_PAGE: HEAD + '<PageContents %s><Shapes>%s</Shapes>%s</PageContents>' % (
            VNS, shapes, '<Connects>%s</Connects>' % ''.join(conns) if conns else ''),
        rels_path(OUT_PAGE): relxml(page_mrels + extra),
    }
    for k in own:
        if k in files:                # a copied part sitting where a generated one goes: refuse rather than clobber
            raise ValueError('part name clash: ' + k)
        files[k] = own[k].encode('utf-8')

    # content types: the source's for copied parts, ours for generated ones
    ctx = p.read('[Content_Types].xml').decode('utf-8') if '[Content_Types].xml' in p.names else ''
    defaults = {attr(m.group(0), 'Extension').lower(): m.group(0)
                for m in re.finditer(r'<Default\b%s/>' % _ATTRS, ctx) if attr(m.group(0), 'Extension')}
    overrides = {attr(m.group(0), 'PartName').lstrip('/'): m.group(0)
                 for m in re.finditer(r'<Override\b%s/>' % _ATTRS, ctx) if attr(m.group(0), 'PartName')}
    ct_def = {'rels': '<Default Extension="rels" ContentType="%s"/>' % CT_REL,
              'xml': '<Default Extension="xml" ContentType="application/xml"/>'}
    ct_ovr = []
    for name in sorted(files):
        if name.endswith('.rels'):
            continue
        if name in CT_OWN:
            ct_ovr.append('<Override PartName="/%s" ContentType="%s"/>' % (name, CT_OWN[name]))
        elif name in overrides:
            ct_ovr.append(overrides[name])
        else:
            ext = name.rsplit('.', 1)[-1].lower() if '.' in posixpath.basename(name) else ''
            if ext in defaults and ext not in ct_def:
                ct_def[ext] = defaults[ext]
    ct = ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n<Types xmlns="%s">' % NS_CT +
          ''.join(ct_def.values()) + ''.join(ct_ovr) + '</Types>')

    o = io.BytesIO()
    with zipfile.ZipFile(o, 'w', zipfile.ZIP_DEFLATED) as w:
        w.writestr('[Content_Types].xml', ct)
        for name in sorted(files):
            w.writestr(name, files[name])
    return dict(data=o.getvalue(), copied=copied, left_out=left_out, masters=names)


def summary(left_out):
    """'2 left out: 1 cable, 1 list' style note for what was not copied ('' when nothing was)."""
    if not left_out:
        return ''
    c = {}
    for r in left_out:
        c[r['reason']] = c.get(r['reason'], 0) + 1
    parts = ['%d %s%s' % (n, REASONS.get(k, k), 's' if n > 1 and k != 'not-found' else '') for k, n in c.items()]
    return '%d left out: %s' % (len(left_out), ', '.join(parts))
