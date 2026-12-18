"""Estimate workbook parser: one estimate workbook (.xlsx / .xlsm) -> one dict. Read-only, standard library only.

Spec: DESIGN.md › Estimating › Workbooks and Reading rules (E2, E5, E8, E8b, E10). Only the points sheet is read (and
the project name / estimator labels on the old format's estimate sheet); costs, labour, wire and every other sheet are
left out. Cached cell values are read; formulas are never evaluated.

Two templates:
  old  (.xlsm, points sheet `I;O summary`): block header = name in A, "Total Equipment Quantity =" in H, qty in I.
       Points: name in A, AI / DI / DO / AO in B–E, notes in H. Devices: L = qty, M = name, anywhere in the block,
       beside the points but not tied to them, so they are always the block's device list.
  2026 (.xlsx, points sheet `IO Summary`): block header = name in A, qty in B, `x` in AF. Points: name in A,
       AI / DI / DO / AO / RNET / TPI in C–H, notes in I, device qty in J, device in K. Row 2 holds column totals.

Reading rules:
  - Counts, names and notes are kept as typed (wrong-column counts are not moved; notes are verbatim).
  - 2026: a device cell of AI / DI / DO / AO means the point has no device. A device is its row's point's device only
    when its qty is above 0 and it is not a controller, enclosure or power supply; otherwise it joins the block's
    device list. Rows with a device and no point name are device-list rows.
  - A block whose devices are all qty 0 is flagged not_priced.
  - Blank template blocks (named `Equipment Name`, no I/O counts) are skipped.

Output (parse):
  {template: 'old' | '2026', sheet, io_types: [...], project, estimator, author,
   io: {type: total}, blocks: [
     {id, row, name, qty, io: {type: total}, not_priced,
      points: [{id, row, name, io: {type: count as typed}, notes, device, device_qty}],
      devices: [{id, row, name, qty, kind}]}]}
Ids are stable across revisions: equipment name + row name, case- and space-insensitive, `#2`… on repeats.
"""
import re
import zipfile
import xml.etree.ElementTree as ET

_M = '{http://schemas.openxmlformats.org/spreadsheetml/2006/main}'
_R = '{http://schemas.openxmlformats.org/officeDocument/2006/relationships}'
_DC = '{http://purl.org/dc/elements/1.1/}'

OLD, NEW = 'old', '2026'
IO_TYPES = {OLD: ('AI', 'DI', 'DO', 'AO'), NEW: ('AI', 'DI', 'DO', 'AO', 'RNET', 'TPI')}
_IO_COLS = {OLD: ('B', 'C', 'D', 'E'), NEW: ('C', 'D', 'E', 'F', 'G', 'H')}
POINT_SHEETS = {'i;o summary': OLD, 'io summary': NEW}
BLANK_BLOCK = 'equipment name'
NO_DEVICE = {'AI', 'DI', 'DO', 'AO'}

# Device kinds that never count as a point's own device (E8b). Names are estimate shorthand, so match loosely.
_KINDS = (
    ('enclosure', re.compile(r'enclosure|\bencl\b', re.I)),
    ('power', re.compile(r'power\s*supply|transformer|\bpsu\b|\bPSM\b', re.I)),
    # Controllers and I/O modules by model prefix (OptiFlex OF…, FIO…, ZN…, SE…), or the word itself.
    ('controller', re.compile(r'^\s*(?:OF[\dX-]|OF[A-Z]{2,}\b|FIO\d|ZN\d|SE\d)|(?i:controller)')),
)


class WorkbookError(ValueError):
    """The file is not an estimate workbook this parser reads."""


def device_kind(name):
    """'controller' | 'enclosure' | 'power' | None for a device name."""
    for kind, rx in _KINDS:
        if name and rx.search(name):
            return kind
    return None


def parse(src):
    """src: a path or a binary file object of an estimate workbook -> dict (see module doc). Never writes."""
    try:
        z = zipfile.ZipFile(src, 'r')
    except zipfile.BadZipFile as e:
        raise WorkbookError('not an xlsx / xlsm workbook: %s' % e) from None
    with z:
        book = _Book(z)
        sheet, template = book.points_sheet()
        if sheet is None:
            raise WorkbookError('no points sheet (`I;O summary` or `IO Summary`)')
        cells = book.cells(sheet)
        if template is None:
            template = NEW if _text(cells.get('K1')).lower() == 'device' else OLD
        blocks = (_read_old if template == OLD else _read_new)(cells)
        project, estimator = book.labels()
        types = IO_TYPES[template]
        return dict(template=template, sheet=sheet, io_types=list(types), project=project, estimator=estimator,
                    author=book.author(), io={t: sum(b['io'][t] for b in blocks) for t in types}, blocks=blocks)


# ---- workbook access -------------------------------------------------------------------------------------------

class _Book:
    def __init__(self, z):
        self.z = z
        try:
            wb = ET.fromstring(z.read('xl/workbook.xml'))
            rels = ET.fromstring(z.read('xl/_rels/workbook.xml.rels'))
        except KeyError:
            raise WorkbookError('not an xlsx / xlsm workbook: no xl/workbook.xml') from None
        targets = {r.get('Id'): r.get('Target') for r in rels}
        self.sheets = []  # [(name, part)]
        for s in wb.iter(_M + 'sheet'):
            t = targets.get(s.get(_R + 'id'))
            if t:
                part = t.lstrip('/') if t.startswith('/') else 'xl/' + t
                self.sheets.append((s.get('name'), _norm_part(part)))
        self._strings = None

    def points_sheet(self):
        """-> (sheet name, template or None when only the layout can tell) or (None, None)."""
        for name, _ in self.sheets:
            if name.strip().lower() in POINT_SHEETS:
                return name, POINT_SHEETS[name.strip().lower()]
        for name, _ in self.sheets:
            if re.sub(r'[^a-z]', '', name.lower()) == 'iosummary':
                return name, None
        return None, None

    def strings(self):
        if self._strings is None:
            self._strings = []
            if 'xl/sharedStrings.xml' in self.z.namelist():
                for si in ET.fromstring(self.z.read('xl/sharedStrings.xml')).iter(_M + 'si'):
                    self._strings.append(_rich_text(si))
        return self._strings

    def cells(self, sheet):
        """-> {'A1': cached value (str | int | float)} for non-empty cells of a sheet."""
        part = dict(self.sheets)[sheet]
        root = ET.fromstring(self.z.read(part))
        out = {}
        for c in root.iter(_M + 'c'):
            v = self._value(c)
            if v is not None and v != '':
                out[c.get('r')] = v
        return out

    def _value(self, c):
        t = c.get('t')
        if t == 'inlineStr':
            is_ = c.find(_M + 'is')
            return _rich_text(is_) if is_ is not None else None
        v = c.find(_M + 'v')
        if v is None or v.text is None:
            return None
        if t == 's':
            i = int(v.text)
            s = self.strings()
            return s[i] if 0 <= i < len(s) else None
        if t in ('str', 'e'):
            return v.text
        if t == 'b':
            return int(v.text)
        return _number(v.text)

    def labels(self):
        """Project name and estimator, from label cells in column A ('PROJECT NAME', 'ESTIMATOR') on the estimate
        sheet, value = first non-empty cell to its right on that row. (None, None) when the workbook has none."""
        found = {}
        for name, _ in self.sheets:
            if name.strip().lower() != 'estimate spreadsheet':
                continue
            rows = _rows(self.cells(name))
            for row in sorted(rows):
                label = _text(rows[row].get('A')).strip().rstrip(':').strip().lower()
                key = {'project name': 'project', 'estimator': 'estimator'}.get(label)
                if key and key not in found:
                    for col in sorted((c for c in rows[row] if c != 'A'), key=_col_index):
                        val = _text(rows[row][col]).strip()
                        if val.strip('_ '):
                            found[key] = val
                            break
            break
        return found.get('project'), found.get('estimator')

    def author(self):
        try:
            core = ET.fromstring(self.z.read('docProps/core.xml'))
        except (KeyError, ET.ParseError):
            return None
        e = core.find(_DC + 'creator')
        return e.text.strip() if e is not None and e.text and e.text.strip() else None


def _norm_part(p):
    out = []
    for seg in p.split('/'):
        if seg == '..':
            if out:
                out.pop()
        elif seg not in ('', '.'):
            out.append(seg)
    return '/'.join(out)


def _rich_text(el):
    # Text runs only: phonetic runs (rPh) are not part of the cell's text.
    parts = []
    for child in el:
        if child.tag == _M + 't':
            parts.append(child.text or '')
        elif child.tag == _M + 'r':
            parts.extend(t.text or '' for t in child.iter(_M + 't'))
    return ''.join(parts)


def _number(s):
    try:
        f = float(s)
    except ValueError:
        return s
    return int(f) if f.is_integer() else f


def _split(ref):
    m = re.match(r'([A-Z]+)(\d+)$', ref)
    return m.group(1), int(m.group(2))


def _col_index(col):
    n = 0
    for ch in col:
        n = n * 26 + ord(ch) - 64
    return n


def _rows(cells):
    rows = {}
    for ref, v in cells.items():
        col, row = _split(ref)
        rows.setdefault(row, {})[col] = v
    return rows


def _text(v):
    if v is None:
        return ''
    if isinstance(v, float) or isinstance(v, int):
        return str(v)
    return v


def _count(v):
    """A count as typed: a number, 0 when blank, else the typed text (stripped)."""
    if v is None:
        return 0
    if isinstance(v, (int, float)):
        return v
    s = v.strip()
    return 0 if s == '' else _number(s)


def _qty(v):
    """A quantity: number, None when blank."""
    if v is None or (isinstance(v, str) and not v.strip()):
        return None
    return _count(v)


def _num(v):
    return v if isinstance(v, (int, float)) else 0


# ---- the two templates ------------------------------------------------------------------------------------------

def _spans(rows, is_header):
    """-> [(header row, [rows of the block in order, header included])]."""
    heads = [r for r in sorted(rows) if is_header(rows[r])]
    out = []
    for i, h in enumerate(heads):
        end = heads[i + 1] if i + 1 < len(heads) else max(rows) + 1
        out.append((h, [r for r in sorted(rows) if h <= r < end]))
    return out


def _io(row, template):
    return {t: _count(row.get(c)) for t, c in zip(IO_TYPES[template], _IO_COLS[template])}


def _read_old(cells):
    rows = _rows(cells)
    blocks = []
    for head, span in _spans(rows, lambda r: _text(r.get('H')).strip().lower().startswith('total equipment quantity')):
        hr = rows[head]
        b = _block(_text(hr.get('A')).strip(), _qty(hr.get('I')), head)
        for r in span:
            row = rows[r]
            name = _text(row.get('A')).strip()
            if r != head and name:
                b['points'].append(dict(row=r, name=name, io=_io(row, OLD), notes=_notes(row.get('H')),
                                        device=None, device_qty=None))
            dev = _text(row.get('M')).strip()
            if dev:
                b['devices'].append(dict(row=r, name=dev, qty=_count(row.get('L')), kind=device_kind(dev)))
        blocks.append(b)
    return _finish(blocks, OLD)


def _read_new(cells):
    rows = _rows(cells)
    blocks = []
    for head, span in _spans(rows, lambda r: _text(r.get('AF')).strip().lower() == 'x'):
        hr = rows[head]
        b = _block(_text(hr.get('A')).strip(), _qty(hr.get('B')), head)
        for r in span:
            row = rows[r]
            name = _text(row.get('A')).strip() if r != head else ''
            dev = _text(row.get('K')).strip()
            qty = _count(row.get('J'))
            if dev.upper() in NO_DEVICE:
                dev = ''
            point = None
            if name:
                point = dict(row=r, name=name, io=_io(row, NEW), notes=_notes(row.get('I')), device=None,
                             device_qty=None)
                b['points'].append(point)
            if not dev:
                continue
            kind = device_kind(dev)
            if point is not None and kind is None and _num(qty) > 0:
                point['device'], point['device_qty'] = dev, qty
            else:
                b['devices'].append(dict(row=r, name=dev, qty=qty, kind=kind))
        blocks.append(b)
    return _finish(blocks, NEW)


def _notes(v):
    if v is None:
        return ''
    return v if isinstance(v, str) else _text(v)


def _block(name, qty, row):
    return dict(row=row, name=name, qty=qty, points=[], devices=[])


def _finish(blocks, template):
    out, block_ids = [], _Ids()
    for b in blocks:
        counted = any(v != 0 for p in b['points'] for v in p['io'].values())
        if b['name'].lower() == BLANK_BLOCK and not counted:
            continue  # an unused template block (it may carry the template's default device)
        qtys = [p['device_qty'] for p in b['points'] if p['device'] is not None] + [d['qty'] for d in b['devices']]
        priced = any(_num(q) > 0 or not isinstance(q, (int, float)) for q in qtys)
        bid = block_ids.next(_key(b['name']))
        ids = _Ids()
        points = [dict(id=ids.next(bid + '::' + _key(p['name'])), **p) for p in b['points']]
        devices = [dict(id=ids.next(bid + '::device::' + _key(d['name'])), **d) for d in b['devices']]
        types = IO_TYPES[template]
        out.append(dict(id=bid, row=b['row'], name=b['name'], qty=b['qty'],
                        io={t: sum(_num(p['io'][t]) for p in points) for t in types},
                        not_priced=bool(qtys) and not priced, points=points, devices=devices))
    return out


def _key(name):
    return re.sub(r'\s+', ' ', name).strip().casefold()


class _Ids:
    def __init__(self):
        self.seen = {}

    def next(self, base):
        n = self.seen.get(base, 0) + 1
        self.seen[base] = n
        return base if n == 1 else '%s#%d' % (base, n)
