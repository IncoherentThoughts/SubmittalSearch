"""Synthetic index fixtures (made-up jobs and text only)."""
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from engine import soo  # noqa: E402


def make_index(spec):
    """spec: [(job name, [(file, [(sheet key, [shape text, ...]), ...]), ...]), ...] -> index dict like build_index.
    The sheet key is also the sheet's name, so it decides SOO sheets (engine/soo.py) as build_index does."""
    jobs, shapes = [], []
    for ji, (jname, secs) in enumerate(spec):
        ja = len(shapes)
        jsecs = []
        for file, sheets in secs:
            sa = len(shapes)
            jsh = []
            for key, texts in sheets:
                a = len(shapes)
                for n, t in enumerate(texts):
                    shapes.append([t, f'shape{n + 1}-{n + 1}', str(n + 1), str(n + 1), 10.0 * n, 20.0, 50.0, 10.0,
                                   1 if soo.is_soo(t, key) else 0])
                jsh.append(dict(key=key, page_id=key, name=key, number='', label=key, pictures=1, s=[a, len(shapes)]))
            jsecs.append(dict(file=file, label=file[:-5], sheets=jsh, s=[sa, len(shapes)]))
        jobs.append(dict(id=f'job{ji}', name=jname, source='test', sections=jsecs, s=[ja, len(shapes)]))
    return dict(version=2, jobs=jobs, shapes=shapes)


# Job A: a heat pump chiller plant; Job B: an air handler job; Job C: tags that differ by one digit.
SPEC = [
    ('Job A', [
        ('01 - Plant.vsdx', [
            ('a1', ['HPC-1 Heat Pump Chiller', 'Chilled Water Supply Temp', 'RIB relay', 'S/S']),
            ('a2', ['HPC-2A', 'Pump Heat Exchanger', 'Zone Sensor']),
        ]),
        ('02 - Misc.vsdx', [
            ('a3', ['VFD-1 Variable Frequency Drive', 'Discharge Air Temp']),
        ]),
    ]),
    ('Job B', [
        ('01 - AHU.vsdx', [
            ('b1', ['AHU-1 Supply Fan', 'Discharge Air Temperature', 'heat pump chiller interlock']),
            ('b2', ['RIB-3 fan start/stop', 'Chiller enable']),
        ]),
    ]),
    ('Job C', [
        ('01 - Plant.vsdx', [
            ('c1', ['HPC-10', 'HPC1 lead', 'Chillers', 'Return Valve']),
        ]),
    ]),
]


# SOO text: an SOO sheet, and an SOO block on a controller sheet beside its labels.
SOO_SPEC = [
    ('Job S', [
        ('01 - AHU.vsdx', [
            ('AHU Sequence of Operation', [
                'Supply Fan Run Conditions - Scheduled: the supply fan shall run whenever any zone is occupied and the '
                'freezestat is normal.',
                'AHU-1',
            ]),
            ('AHU-1 Controller', [
                'SF-1 Supply Fan VFD',
                'Exhaust Fan Run Conditions: the controller shall start the exhaust fan whenever the supply fan runs. '
                'Alarms will be provided as follows: exhaust fan failure.',
                'Notes: the exhaust fan relay is mounted in the control panel beside the supply fan VFD terminal strip.',
            ]),
        ]),
    ]),
]


# ---- a synthetic .vsdx for Copy to Visio (engine/vsclip.py): made-up masters and shapes, no real drawing ----
_VNS = ("xmlns='http://schemas.microsoft.com/office/visio/2012/main' "
        "xmlns:r='http://schemas.openxmlformats.org/officeDocument/2006/relationships' xml:space='preserve'")
_RT = 'http://schemas.microsoft.com/visio/2010/relationships/'
_RO = 'http://schemas.openxmlformats.org/officeDocument/2006/relationships/'


def _rels(*items):
    return ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n'
            '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">' +
            ''.join('<Relationship Id="%s" Type="%s" Target="%s"%s/>' % (i[0], i[1], i[2], i[3] if len(i) > 3 else '')
                    for i in items) + '</Relationships>')


def _cls(c):
    return "<Section N='User'><Row N='ShapeClass'><Cell N='Value' V='%s' U='STR'/></Row></Section>" % c


def _geom(x, y, w=1, h=1):
    return ("<Cell N='PinX' V='%s'/><Cell N='PinY' V='%s'/><Cell N='Width' V='%s'/><Cell N='Height' V='%s'/>"
            % (x, y, w, h))


# top-level shapes of page ID 4 (part visio/pages/page7.xml): id -> (slice, what it is)
VSDX_SHAPES = {
    '10': ("<Shape ID='10' NameU='Sensor' Type='Group' Master='2' UniqueID='{0010}'>" + _geom(1, 1) +
           "<Shapes><Shape ID='30' Type='Shape' MasterShape='6'><Text>T</Text></Shape>"
           "<Shape ID='31' Type='Group'><Shapes><Shape ID='32' Type='Shape'/>"
           "<Shape ID='33' Type='Shape' Master='9'/></Shapes></Shape>"
           "<Shape ID='34' Type='Shape'/></Shapes></Shape>"),
    '11': "<Shape ID='11' Type='Shape' LineStyle='3'/>",
    '12': "<Shape ID='12' Type='Group' Master='5'>" + _geom(2, 2) + "<Shapes><Shape ID='35' Type='Shape' MasterShape='6'/></Shapes></Shape>",
    '13': "<Shape ID='13' Type='Shape'>" + _geom(3, 3) + _cls('Cable Dup') + "</Shape>",
    '14': "<Shape ID='14' Type='Group' Master='7'>" + _geom(4, 4) + "</Shape>",
    '15': ("<Shape ID='15' Type='Foreign' NameU='Picture'>" + _geom(5, 5) +
           "<ForeignData ForeignType='Bitmap' CompressionType='PNG'><Rel r:id='rId3'/></ForeignData></Shape>"),
    '16': ("<Shape ID='16' Type='Foreign'>" + _geom(6, 6) +
           "<ForeignData ForeignType='Object' ObjectType='256'><Rel r:id='rId4'/></ForeignData></Shape>"),
    '17': ("<Shape ID='17' Type='Foreign'>" + _geom(7, 7) +
           "<ForeignData ForeignType='Object' ObjectType='256' ShowAsIcon='0'><Rel r:id='rId5'/></ForeignData>"
           "<ForeignData ForeignType='EnhMetaFile'><Rel r:id='rId6'/></ForeignData><Text>pic &lt;b&gt;</Text></Shape>"),
    '18': "<Shape ID='18' Type='Guide'>" + _geom(0, 8) + "</Shape>",
    '19': "<Shape ID='19' Type='Group' Master='5'>" + _geom(9, 9) + _cls('GenericPart') + "</Shape>",
    '20': ("<Shape ID='20' Type='Shape' NameU='Line'><Cell N='BeginX' V='1' F='PAR(PNT(Sheet.10!Connections.X1,Sheet.10!Connections.Y1))'/>"
           "<Cell N='EndX' V='2'/><Text>a &gt; b</Text></Shape>"),
    '21': "<Shape ID='21' Type='Shape' Master='2'><Text>third rId3 use</Text><Hyperlink><Rel r:id='rId3'/></Hyperlink></Shape>",
}


def _master(mid, name, part_rid, top):
    return ("<Master ID='%s' NameU='%s' Name='%s' Prompt=''><PageSheet LineStyle='0'><Cell N='PageWidth' V='1'/>"
            "</PageSheet><Rel r:id='%s'/></Master>" % (mid, name, name, part_rid))


def _master_part(top_shape):
    return ("<?xml version='1.0' encoding='utf-8' ?>\n<MasterContents %s><Shapes>%s</Shapes></MasterContents>"
            % (_VNS, top_shape))


def make_vsdx():
    """-> bytes of a small .vsdx (zip) with odd part names, so only following the rels files finds the parts:
    document visio/doc.xml; pages visio/pages/pages.xml with page ID 4 -> page7.xml and ID 6 -> page2.xml;
    masters 2 Sensor (a picture inside, master2.xml), 5 Cable (ShapeClass Cable, mA.xml), 7 Zone (mB.xml),
    9 Inner (used only inside a group), 11 Unused."""
    import io
    import zipfile
    page4 = ("<?xml version='1.0' encoding='utf-8' ?>\n<PageContents %s><Shapes>%s</Shapes><Connects>"
             "<Connect FromSheet='20' FromCell='BeginX' FromPart='9' ToSheet='30' ToCell='Connections.X1' ToPart='100'/>"
             "<Connect FromSheet='20' FromCell='EndX' FromPart='12' ToSheet='12' ToCell='PinX' ToPart='3'/>"
             "</Connects></PageContents>" % (_VNS, ''.join(VSDX_SHAPES[k] for k in sorted(VSDX_SHAPES, key=int))))
    parts = {
        '[Content_Types].xml': (
            '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n'
            '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
            '<Default Extension="png" ContentType="image/png"/><Default Extension="emf" ContentType="image/x-emf"/>'
            '<Default Extension="bin" ContentType="application/vnd.openxmlformats-officedocument.oleObject"/>'
            '<Default Extension="xlsx" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"/>'
            '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
            '<Default Extension="xml" ContentType="application/xml"/>'
            '<Override PartName="/visio/doc.xml" ContentType="application/vnd.ms-visio.drawing.main+xml"/>'
            '<Override PartName="/visio/masters/masters.xml" ContentType="application/vnd.ms-visio.masters+xml"/>'
            + ''.join('<Override PartName="/visio/masters/%s" ContentType="application/vnd.ms-visio.master+xml"/>' % m
                      for m in ('master2.xml', 'mA.xml', 'mB.xml', 'm9.xml', 'm11.xml')) +
            '<Override PartName="/visio/pages/pages.xml" ContentType="application/vnd.ms-visio.pages+xml"/>'
            '<Override PartName="/visio/pages/page7.xml" ContentType="application/vnd.ms-visio.page+xml"/>'
            '<Override PartName="/visio/pages/page2.xml" ContentType="application/vnd.ms-visio.page+xml"/>'
            '<Override PartName="/visio/theme/theme1.xml" ContentType="application/vnd.openxmlformats-officedocument.theme+xml"/>'
            '</Types>'),
        '_rels/.rels': _rels(('rId1', _RT + 'document', 'visio/doc.xml'),
                             ('rId2', _RO + 'extended-properties', 'docProps/app.xml')),
        'docProps/app.xml': '<Properties/>',
        'visio/doc.xml': "<?xml version='1.0' encoding='utf-8' ?>\n<VisioDocument %s><StyleSheets><StyleSheet ID='3' NameU='Line'/></StyleSheets></VisioDocument>" % _VNS,
        'visio/_rels/doc.xml.rels': _rels(('rId1', _RT + 'masters', 'masters/masters.xml'),
                                          ('rId2', _RT + 'pages', 'pages/pages.xml'),
                                          ('rId3', _RO + 'theme', 'theme/theme1.xml')),
        'visio/theme/theme1.xml': '<a:theme/>',
        'visio/masters/masters.xml': ("<?xml version='1.0' encoding='utf-8' ?>\n<Masters %s>" % _VNS +
                                      _master('2', 'Sensor', 'rId20', '') + _master('5', 'Cable', 'rId21', '') +
                                      _master('7', 'Zone', 'rId22', '') + _master('9', 'Inner', 'rId23', '') +
                                      _master('11', 'Unused', 'rId24', '') + '</Masters>'),
        'visio/masters/_rels/masters.xml.rels': _rels(*[('rId%d' % (20 + i), _RT + 'master', n) for i, n in enumerate(
            ('master2.xml', 'mA.xml', 'mB.xml', 'm9.xml', 'm11.xml'))]),
        'visio/masters/master2.xml': _master_part("<Shape ID='5' Type='Group'><Shapes><Shape ID='6' Type='Foreign'>"
                                                  "<ForeignData ForeignType='Bitmap'><Rel r:id='rId1'/></ForeignData></Shape></Shapes></Shape>"),
        'visio/masters/_rels/master2.xml.rels': _rels(('rId1', _RO + 'image', '../media/image2.png')),
        'visio/masters/mA.xml': _master_part("<Shape ID='5' Type='Group'>" + _cls('Cable') + "</Shape>"),
        'visio/masters/mB.xml': _master_part("<Shape ID='5' Type='Group'>" + _cls('Zone') + "</Shape>"),
        'visio/masters/m9.xml': _master_part("<Shape ID='5' Type='Shape'/>"),
        'visio/masters/m11.xml': _master_part("<Shape ID='5' Type='Shape'/>"),
        'visio/media/image1.png': b'\x89PNG one',
        'visio/media/image2.png': b'\x89PNG two',
        'visio/media/image3.emf': b'EMF three',
        'visio/embeddings/Microsoft_Excel_Worksheet1.xlsx': b'PK list',
        'visio/embeddings/oleObject1.bin': b'OLE one',
        'visio/pages/pages.xml': ("<?xml version='1.0' encoding='utf-8' ?>\n<Pages %s>"
                                  "<Page ID='0' NameU='Back' Name='Back' Background='1'><PageSheet><Cell N='PageWidth' V='17'/></PageSheet><Rel r:id='rId9'/></Page>"
                                  "<Page ID='4' NameU='Plant' Name='Plant' BackPage='0'><PageSheet LineStyle='0'>"
                                  "<Cell N='PageWidth' V='17'/><Cell N='PageHeight' V='11'/>"
                                  "<Section N='User'><Row N='SDPageID'><Cell N='Value' V='99'/></Row></Section>"
                                  "<Section N='Layer'><Row IX='0'><Cell N='Name' V='Wires'/></Row></Section>"
                                  "</PageSheet><Rel r:id='rId7'/></Page>"
                                  "<Page ID='6' NameU='Other' Name='Other'><PageSheet/><Rel r:id='rId8'/></Page></Pages>" % _VNS),
        'visio/pages/_rels/pages.xml.rels': _rels(('rId7', _RT + 'page', 'page7.xml'), ('rId8', _RT + 'page', 'page2.xml'),
                                                  ('rId9', _RT + 'page', 'page1.xml')),
        'visio/pages/page1.xml': "<?xml version='1.0' encoding='utf-8' ?>\n<PageContents %s/>" % _VNS,
        'visio/pages/page7.xml': page4,
        'visio/pages/_rels/page7.xml.rels': _rels(
            ('rId1', _RT + 'master', '../masters/master2.xml'), ('rId2', _RT + 'master', '../masters/mA.xml'),
            ('rId3', _RO + 'image', '../media/image1.png'),
            ('rId4', _RO + 'package', '../embeddings/Microsoft_Excel_Worksheet1.xlsx'),
            ('rId5', _RO + 'oleObject', '../embeddings/oleObject1.bin'),
            ('rId6', _RO + 'image', '../media/image3.emf')),
        'visio/pages/page2.xml': ("<?xml version='1.0' encoding='utf-8' ?>\n<PageContents %s><Shapes>"
                                  "<Shape ID='1' Type='Shape' Master='11'/></Shapes></PageContents>" % _VNS),
    }
    o = io.BytesIO()
    with zipfile.ZipFile(o, 'w', zipfile.ZIP_DEFLATED) as z:
        for k, v in parts.items():
            z.writestr(k, v)
    return o.getvalue()


# ---- estimate workbooks (made-up equipment, points and devices) ----------------------------------------------------

class Inline(str):
    """A cell written as an inline string (t="inlineStr") instead of a shared string."""


class Formula:
    """A formula cell with its cached value (number or text)."""

    def __init__(self, formula, cached):
        self.formula, self.cached = formula, cached


def _xesc(s):
    return str(s).replace('&', '&amp;').replace('<', '&lt;').replace('>', '&gt;').replace('"', '&quot;')


def make_xlsx(sheets, creator=None, ext='xlsx'):
    """sheets: [(name, {'A1': value, ...}), ...] -> bytes of a minimal workbook. Values: int / float (number), str
    (shared string), Inline (inline string), Formula (formula + cached value). Sheet parts are numbered in reverse
    and reached through the workbook rels, so a reader must follow them. creator -> docProps/core.xml."""
    import io
    import re
    import zipfile
    strings = []

    def cell(ref, v):
        if isinstance(v, Inline):
            return '<c r="%s" t="inlineStr"><is><t xml:space="preserve">%s</t></is></c>' % (ref, _xesc(v))
        if isinstance(v, Formula):
            if isinstance(v.cached, str):
                return '<c r="%s" t="str"><f>%s</f><v>%s</v></c>' % (ref, _xesc(v.formula), _xesc(v.cached))
            return '<c r="%s"><f>%s</f><v>%s</v></c>' % (ref, _xesc(v.formula), v.cached)
        if isinstance(v, str):
            strings.append(v)
            return '<c r="%s" t="s"><v>%d</v></c>' % (ref, len(strings) - 1)
        return '<c r="%s"><v>%s</v></c>' % (ref, v)

    def key(ref):
        col, row = re.match(r'([A-Z]+)(\d+)$', ref).groups()
        return int(row), len(col), col

    main = 'http://schemas.openxmlformats.org/spreadsheetml/2006/main'
    parts = {}
    n = len(sheets)
    for i, (name, cells) in enumerate(sheets):
        rows = {}
        for ref in sorted(cells, key=key):
            rows.setdefault(key(ref)[0], []).append(cell(ref, cells[ref]))
        parts['xl/worksheets/sheet%d.xml' % (n - i)] = (
            '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n<worksheet xmlns="%s"><sheetData>%s</sheetData>'
            '</worksheet>' % (main, ''.join('<row r="%d">%s</row>' % (r, ''.join(c)) for r, c in sorted(rows.items()))))
    parts['xl/workbook.xml'] = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n<workbook xmlns="%s" xmlns:r="%s"><sheets>%s</sheets>'
        '</workbook>' % (main, _RNS, ''.join('<sheet name="%s" sheetId="%d" r:id="rId%d"/>' % (_xesc(nm), i + 1, i + 1)
                                             for i, (nm, _) in enumerate(sheets))))
    parts['xl/_rels/workbook.xml.rels'] = _rels(
        *[('rId%d' % (i + 1), _RO + 'worksheet', 'worksheets/sheet%d.xml' % (n - i)) for i in range(n)],
        ('rId%d' % (n + 1), _RO + 'sharedStrings', 'sharedStrings.xml'))
    # one rich-text shared string (runs), as Excel writes for partly formatted cells
    parts['xl/sharedStrings.xml'] = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n<sst xmlns="%s">%s</sst>'
        % (main, ''.join('<si><r><t xml:space="preserve">%s</t></r><r><rPr><b/></rPr><t xml:space="preserve">%s</t>'
                         '</r></si>' % (_xesc(s[:2]), _xesc(s[2:])) if i % 2 else
                         '<si><t xml:space="preserve">%s</t></si>' % _xesc(s) for i, s in enumerate(strings))))
    parts['_rels/.rels'] = _rels(('rId1', _RO + 'officeDocument', 'xl/workbook.xml'),
                                 ('rId2', _RP + 'metadata/core-properties', 'docProps/core.xml'))
    if creator is not None:
        parts['docProps/core.xml'] = (
            '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n<cp:coreProperties '
            'xmlns:cp="http://schemas.openxmlformats.org/package/2006/metadata/core-properties" '
            'xmlns:dc="http://purl.org/dc/elements/1.1/"><dc:creator>%s</dc:creator>'
            '<cp:lastModifiedBy>Someone Else</cp:lastModifiedBy></cp:coreProperties>' % _xesc(creator))
    if ext == 'xlsm':
        parts['xl/vbaProject.bin'] = b'not really vba'
    o = io.BytesIO()
    with zipfile.ZipFile(o, 'w', zipfile.ZIP_DEFLATED) as z:
        for k, v in parts.items():
            z.writestr(k, v)
    return o.getvalue()


_RNS = 'http://schemas.openxmlformats.org/officeDocument/2006/relationships'
_RP = 'http://schemas.openxmlformats.org/package/2006/'


def _old_block(cells, row, name, qty, points, devices):
    """Old template block at `row`: header, then points [(name, AI, DI, DO, AO, notes)], devices [(qty, name)] in
    L / M from the header row down, beside the points. A blank count is left out of the sheet."""
    cells.update({'A%d' % row: name, 'H%d' % row: 'Total Equipment Quantity =', 'I%d' % row: qty})
    for i, (pname, *counts, notes) in enumerate(points, 1):
        r = row + i
        cells['A%d' % r] = pname
        for col, v in zip('BCDE', counts):
            if v != '':
                cells['%s%d' % (col, r)] = v
        if notes:
            cells['H%d' % r] = notes
    for i, (q, dev) in enumerate(devices):
        if q != '':
            cells['L%d' % (row + i)] = q
        cells['M%d' % (row + i)] = dev
    # the template's controller I/O tally beside every block: never points
    cells.update({'I%d' % (row + 4): 1, 'J%d' % (row + 4): 'DO', 'J%d' % (row + 5): 'UI', 'J%d' % (row + 6): 'AO'})


def make_old_estimate():
    """-> bytes of an old-template .xlsm ("FAS ESTIMATE WS" style): estimate sheet with PROJECT NAME and ESTIMATOR,
    points sheet `I;O summary` with two blocks, a blank template block and a totals row, plus sheets to ignore."""
    est = {'A7': 'PROJECT NAME', 'C7': 'Sample Tower Retrofit', 'A17': 'PROJECT MANAGER COMMITTED', 'C17': 'Pat Example',
           'A19': 'ESTIMATOR', 'C19': Inline('Q. Estimator'), 'A40': 'TOTAL', 'D40': 12345.5}
    io = {'A1': 'System/Point Name', 'B1': '    Inputs', 'D1': '   Outputs', 'H1': 'Notes',
          'B2': '  AI  ', 'C2': '  DI   ', 'D2': '  DO  ', 'E2': '  AO  ', 'M2': 'DEVICE'}
    _old_block(io, 3, 'Widget Fans', Formula('=2+3', 5), [
        ('Fan Enable', '', '', 5, '', 'Disconnect & Reconnect'),
        ('Fan Status', 5, '', '', '', ''),
        ('Additional Points', '', '', '', '', ''),
    ], [(5, 'Disconnect Controls'), (Formula('=I3', 5), 'Current Switch (30-60-120A)'), (1, 'OF253A-E2'),
        (1, 'Area comm run')])
    # unused template block, left as shipped
    _old_block(io, 14, 'Equipment Name', 1, [], [])
    # a block whose devices are listed but not priced (blank or 0 qty)
    _old_block(io, 25, 'Spare Gizmos', 2, [('Gizmo Status', 2, '', '', '', '')],
               [('', 'Current Switch (30-60-120A)'), (0, 'Relay In Box (SPDT) 120VAC')])
    io.update({'B40': 7, 'C40': Formula('=SUM(C3:C39)', 0), 'D40': 5})  # the sheet's totals row: no name
    wire = {'A2': 'Job Name : ______', 'A3': 'Estimator : ______', 'B10': 999}
    return make_xlsx([('Estimate Spreadsheet', est), ('Wire Conduit ', wire), ('I;O summary', io),
                      ('Misc Spredsheet', {'A4': 'JOB NAME ', 'D4': 'Other Name'})], creator='Ann Author', ext='xlsm')


def make_new_estimate(edit=None):
    """-> bytes of a 2026-template .xlsx ("FAS Estimate Revised 01-26" style): points sheet `IO Summary`, totals in
    row 2, blocks marked `x` in AF, no project name or estimator. edit(row, clear, io), when given, changes the sheet
    before it is written (a revision or change order of it, #103): row(r, name, ai=…, …) sets a row's cells as below,
    clear(r) empties row r, io is the cell dict."""
    io = {'A1': 'System/Point Name', 'B1': 'EQ QTY', 'C1': '  AI  ', 'D1': '  DI   ', 'E1': '  DO  ', 'F1': '  AO  ',
          'G1': 'RNET', 'H1': 'TPI', 'I1': 'Notes', 'J1': 'DEV QTY', 'K1': 'Device',
          'C2': Formula('SUMIFS(C3:C99,$AF3:$AF99,"x")', 4), 'E2': 3, 'J2': 9, 'K2': 'Device', 'AE2': 1000}

    def row(r, name='', ai='', di='', do='', ao='', rnet='', tpi='', notes='', qty='', dev='', mark=''):
        for col, v in zip(('A', 'C', 'D', 'E', 'F', 'G', 'H', 'I', 'J', 'K', 'AF'),
                          (name, ai, di, do, ao, rnet, tpi, notes, qty, dev, mark)):
            if v != '':
                io['%s%d' % (col, r)] = v

    # block 1: a pump skid, qty 2
    row(3, 'Pump Skid', ai=Formula('SUM(C4:C18)', 3), do=Formula('SUM(E4:E18)', 2), mark='x')
    io['B3'] = 2
    row(4, 'Pump 1 S/S', do=1, qty=1, dev='Relay In Box (SPDT) 120VAC')
    row(5, 'Pump 1 Status', ai=1, notes='  6" Butterfly & <spare>  ', qty=1, dev='Current Transducer (30-60-120A')
    row(6, 'Pump 1 Speed', ao=1, qty=1, dev='AO')            # device cell AO: no device
    row(7, 'Pump 2 S/S', ai=1, qty=Inline('1'), dev=Inline('DO'))  # counts in the wrong column, kept as typed
    row(8, 'Loop Flow', ai=1, notes=Inline('see sheet M-2'), qty=0, dev='Flow Meter')  # qty 0: listed, not priced
    row(9, 'Chiller Integration', tpi=1, rnet=2)
    row(10, 'VFD', qty=1, dev='OF683XT-E2')                  # a controller on a named row: block device
    row(11, qty=1, dev='OFX48')                              # device-only rows: controller, enclosure, PSU
    row(12, qty=1, dev='24" x 20" Enclosure')
    row(13, qty=1, dev='DC Power Supply (10A)')
    row(14, qty=4)                                           # a qty with no device: nothing
    # block 2: listed, nothing priced
    row(19, 'Future Coils', mark=Inline('X'))
    row(20, 'Coil Valve', ao=1, qty=0, dev='Valve Actuator')
    row(21, qty=0, dev='OF253A-E2')
    # blank template blocks: one with the template's default transformer
    row(35, 'Equipment Name', qty=1, mark='x')
    row(36, qty=1, dev='100VA Transformer')
    row(51, 'Equipment Name', mark='x')
    if edit:
        def clear(r):
            for k in [k for k in io if re.match(r'[A-Z]+%d$' % r, k)]:
                del io[k]
        edit(row, clear, io)
    sheets = [('Summary Sheet', {'A1': 'Total', 'B1': 1000}), ('Estimate Spreadsheet', {'A5': 'LABOR', 'B5': 40}),
              ('IO Summary', io), ('Rates & Standards', {'A1': 'Rate'}), ('Parts List', {'A1': 'OF683XT-E2'})]
    return make_xlsx(sheets, creator='Bo Builder')
