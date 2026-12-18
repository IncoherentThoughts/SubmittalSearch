"""Overrides and comments of one estimate (#102, DESIGN.md › Estimating › Overrides and comments, E6 E14 E15).
Pure functions on an estimate's parsed workbook (estimating.workbook.parse) and its state.json; the workbook is never
edited. Standard library only. The store (estimating/estimates.py) reads and writes state.json; the routes
(estimating/routes.py) call the ops below.

state.json
  overrides  {fields:  {target id: {field: value}},  a block's or a row's overridden fields (estimate rows only)
              added:   [{id, block, kind: 'point' | 'device', at, after?, <field>: value…}],  rows the estimate doesn't
                       have; after: the id of the row of the same list (points or the device list) it follows, '' for
                       the top of that list; without it (or when that row is gone) it comes at the end
              removed: {row id: at}}                rows kept in place, struck through, marked Removed
  comments   [{id, target, text, source, date, at}]  any number per block or row; date YYYY-MM-DD (today unless given)
A target is a block id or a row id (estimate rows and added rows). Ids of added rows are `<block id>::added::<8 hex>`.

Fields (FIELDS): a block has name and qty; a point has name, io.<type> (one per I/O type of the template), notes,
device and device_qty; a device-list row has name and qty. Text fields are strings (name never empty, except on an
added row: it starts blank, to be filled in); number fields are numbers >= 0 or null (blank).

Ops (each changes the dicts it is given, or raises Bad; the store saves the result):
  set_fields   override fields; a value equal to the estimate's drops that override (so the row reads clean again)
  revert       drop overrides (some fields, or all of them and the Removed mark); reverting an added row deletes it
  add_row      add a blank row to a block, marked Added: at the end of its list, or right after / before a row
               (the viewer's Insert row above / below, 2026-12-18)
  remove_row   mark a row Removed (an added row is deleted instead); restore_row takes the mark off
  add_comment, edit_comment, delete_comment
  apply        the parsed workbook as overridden: values replaced, added rows in place (added: True), removed rows
               flagged (removed: True), block I/O totals recounted. Progress counts what apply gives, less removed rows.
"""
import copy, datetime, math, re, secrets

TEXT_MAX = 500
COMMENT_MAX = 4000
DATE_RE = re.compile(r'^\d{4}-\d{2}-\d{2}$')
CID_RE = re.compile(r'^[0-9a-f]{8}$')
KINDS = ('point', 'device')


class Bad(ValueError):
    """A change the model refuses: (error code, message for the page)."""

    def __init__(self, code, msg):
        super().__init__(msg)
        self.code, self.msg = code, msg


# ---- the shape of the state ------------------------------------------------------------------------------------------

def empty():
    return dict(fields={}, added=[], removed={})


def norm(ov):
    """overrides as stored (an older state.json has {}) -> the full shape, the same dict filled in."""
    if not isinstance(ov, dict):
        ov = {}
    if not isinstance(ov.get('fields'), dict):
        ov['fields'] = {}
    if not isinstance(ov.get('added'), list):
        ov['added'] = []
    if not isinstance(ov.get('removed'), dict):
        ov['removed'] = {}
    return ov


def fields(kind, io_types):
    """{field: 'text' | 'num'} a target of this kind ('block' | 'point' | 'device') can override."""
    if kind == 'block':
        return {'name': 'text', 'qty': 'num'}
    if kind == 'point':
        out = {'name': 'text'}
        out.update({'io.' + t: 'num' for t in io_types})
        out.update({'notes': 'text', 'device': 'text', 'device_qty': 'num'})
        return out
    return {'name': 'text', 'qty': 'num'}


def _now():
    return datetime.datetime.now().isoformat(timespec='seconds')


def targets(parsed, ov):
    """{id: (kind, the estimate's object or the added record, block)} for every block and row, added rows included."""
    out = {}
    blocks = {}
    for b in (parsed or {}).get('blocks', []):
        blocks[b['id']] = b
        out[b['id']] = ('block', b, b)
        for p in b.get('points', []):
            out[p['id']] = ('point', p, b)
        for d in b.get('devices', []):
            out[d['id']] = ('device', d, b)
    for a in norm(ov)['added']:
        b = blocks.get(a.get('block'))
        if b is not None and a.get('kind') in KINDS:
            out[a['id']] = (a['kind'], a, b)
    return out


def estimate_value(obj, field):
    """The estimate's value of one field of a block or row."""
    if field.startswith('io.'):
        return (obj.get('io') or {}).get(field[3:])
    return obj.get(field)


def _num(v):
    if isinstance(v, bool):
        return None
    if isinstance(v, (int, float)):
        return float(v)
    if isinstance(v, str):
        try:
            return float(v.strip())
        except ValueError:
            return None
    return None


def same(a, b):
    """Is an override value the estimate's value? Blank and None match; numbers match numerically (3 == '3' == 3.0)."""
    blank = lambda v: v is None or (isinstance(v, str) and not v.strip())
    if blank(a) or blank(b):
        return blank(a) and blank(b)
    na, nb = _num(a), _num(b)
    if na is not None and nb is not None:
        return na == nb
    return str(a).strip() == str(b).strip()


def _clean(kind_of, field, v, blank_name=False):
    """A value from the page for one field -> the value stored, or Bad. blank_name: an added row's name may be blank."""
    if kind_of == 'num':
        if v is None or (isinstance(v, str) and not v.strip()):
            return None
        n = _num(v)
        if n is None or not math.isfinite(n) or n < 0 or n > 1e9:
            raise Bad('bad-value', '%s is a number, 0 or more.' % field)
        return int(n) if n == int(n) else n
    if v is None:
        v = ''
    if not isinstance(v, str):
        raise Bad('bad-value', '%s is text.' % field)
    v = re.sub(r'[\x00-\x08\x0b-\x1f]', '', v).strip()
    if len(v) > TEXT_MAX:
        raise Bad('bad-value', '%s is too long.' % field)
    if field == 'name' and not v and not blank_name:
        raise Bad('bad-value', 'A name cannot be blank.')
    return v if v or field != 'device' else None


def _target(parsed, ov, target):
    t = targets(parsed, ov).get(target) if isinstance(target, str) else None
    if t is None:
        raise Bad('unknown-target', 'No such block or row in this estimate.')
    return t


def _is_added(ov, target):
    return any(a['id'] == target for a in ov['added'])


# ---- ops -------------------------------------------------------------------------------------------------------------

def set_fields(parsed, ov, target, values):
    """Override fields of one block or row: values {field: value}."""
    ov = norm(ov)
    kind, obj, _ = _target(parsed, ov, target)
    allowed = fields(kind, (parsed or {}).get('io_types') or [])
    if not isinstance(values, dict) or not values:
        raise Bad('bad-request', 'Send the fields to set.')
    bad = [f for f in values if f not in allowed]
    if bad:
        raise Bad('bad-field', 'A %s has no field %s.' % (kind, str(bad[0])[:40]))
    added = _is_added(ov, target)
    clean = {f: _clean(allowed[f], f, v, added) for f, v in values.items()}
    if added:                      # an added row holds its own values: no estimate to differ from
        obj.update(clean)
        return
    mine = ov['fields'].setdefault(target, {})
    for f, v in clean.items():
        if same(v, estimate_value(obj, f)):
            mine.pop(f, None)
        else:
            mine[f] = v
    if not mine:
        ov['fields'].pop(target, None)


def revert(parsed, ov, target, which=None, comments=None, checks=None):
    """Drop overrides of one target: which = [field…], or None for all of them and the Removed mark. Reverting an added
    row (which None) deletes it, with its comments and its check."""
    ov = norm(ov)
    _target(parsed, ov, target)
    if _is_added(ov, target):
        if which is not None:
            raise Bad('bad-request', 'An added row has no estimate values to go back to: revert the whole row.')
        _delete_added(ov, target, comments, checks)
        return
    if which is None:
        ov['fields'].pop(target, None)
        ov['removed'].pop(target, None)
        return
    if not isinstance(which, list) or not all(isinstance(f, str) for f in which):
        raise Bad('bad-request', 'Revert takes a list of fields.')
    mine = ov['fields'].get(target, {})
    for f in which:
        mine.pop(f, None)
    if not mine:
        ov['fields'].pop(target, None)


def _delete_added(ov, target, comments, checks):
    gone = next(a for a in ov['added'] if a['id'] == target)
    ov['added'] = [a for a in ov['added'] if a['id'] != target]
    for a in ov['added']:                          # rows placed after it now follow what it followed
        if a.get('after') == target:
            if 'after' in gone:
                a['after'] = gone['after']
            else:
                a.pop('after', None)
    if comments is not None:
        comments[:] = [c for c in comments if c.get('target') != target]
    if checks is not None:
        checks.pop(target, None)


def place(rows, extra):
    """rows (the estimate's, in order) with the added rows extra [(row, after)] put in place: after a row id, '' at the
    top, None (or a row not there) at the end. Rows are placed in the order they were added."""
    out, pending = list(rows), list(extra)
    while pending:
        left = []
        for r, after in pending:
            if after is None:
                out.append(r)
            elif after == '':
                out.insert(0, r)
            else:
                i = next((k for k, x in enumerate(out) if x['id'] == after), None)
                if i is None:
                    left.append((r, after))
                else:
                    out.insert(i + 1, r)
        if len(left) == len(pending):               # anchors that are gone: at the end
            out.extend(r for r, _ in left)
            break
        pending = left
    return out


def _list(parsed, ov, b, kind):
    """The ids of one list of a block (its points, or its device list) as shown: added rows in place."""
    own = [dict(id=r['id']) for r in b.get('points' if kind == 'point' else 'devices', [])]
    extra = [(dict(id=a['id']), a.get('after')) for a in ov['added'] if a.get('block') == b['id'] and a.get('kind') == kind]
    return [r['id'] for r in place(own, extra)]


def add_row(parsed, ov, block, kind=None, values=None, after=None, before=None):
    """Add a row to a block, marked Added -> its id. values: its fields (the name may stay blank, to fill in). after /
    before: a row of the block it goes right after / before (its kind, when kind is not given, is that row's); neither:
    the end of its list."""
    ov = norm(ov)
    k, b, _ = _target(parsed, ov, block)
    if k != 'block':
        raise Bad('unknown-target', 'Rows are added to a block.')
    anchor = after if after is not None else before
    if after is not None and before is not None:
        raise Bad('bad-request', 'Send after or before, not both.')
    if anchor is not None:
        t = targets(parsed, ov).get(anchor) if isinstance(anchor, str) else None
        if t is None or t[0] == 'block' or t[2]['id'] != b['id']:
            raise Bad('unknown-target', 'Insert next to a row of the same block.')
        kind = kind or t[0]
        if t[0] != kind:
            raise Bad('bad-request', 'A %s row goes next to another %s row.' % (kind, kind))
    if kind not in KINDS:
        raise Bad('bad-request', 'Kind is point or device.')
    allowed = fields(kind, (parsed or {}).get('io_types') or [])
    values = values or {}
    if not isinstance(values, dict) or any(f not in allowed for f in values):
        raise Bad('bad-field', 'Unknown field for a %s.' % kind)
    known = targets(parsed, ov)
    while True:
        rid = '%s::added::%s' % (b['id'], secrets.token_hex(4))
        if rid not in known:
            break
    row = dict(id=rid, block=b['id'], kind=kind, at=_now())
    if after is not None:
        row['after'] = after
    elif before is not None:
        L = _list(parsed, ov, b, kind)
        i = L.index(before)
        row['after'] = L[i - 1] if i else ''
    for f, how in allowed.items():
        row[f] = None if how == 'num' else ('' if f != 'device' else None)
    for f, v in values.items():
        row[f] = _clean(allowed[f], f, v, True)
    ov['added'].append(row)
    return rid


def remove_row(parsed, ov, target, comments=None, checks=None):
    """Mark a row Removed (kept in place, struck through). An added row is deleted instead."""
    ov = norm(ov)
    kind, _, _ = _target(parsed, ov, target)
    if kind == 'block':
        raise Bad('bad-request', 'Only rows can be removed.')
    if _is_added(ov, target):
        _delete_added(ov, target, comments, checks)
    else:
        ov['removed'][target] = _now()


def restore_row(parsed, ov, target):
    ov = norm(ov)
    _target(parsed, ov, target)
    ov['removed'].pop(target, None)


# ---- comments ----

def _comment_values(text, source, date, today):
    if not isinstance(text, str) or not text.strip():
        raise Bad('bad-value', 'A comment needs text.')
    if len(text) > COMMENT_MAX:
        raise Bad('bad-value', 'The comment is too long.')
    source = '' if source is None else source
    if not isinstance(source, str) or len(source) > TEXT_MAX:
        raise Bad('bad-value', 'The source is text, up to %d characters.' % TEXT_MAX)
    if date in (None, ''):
        date = today
    if not isinstance(date, str) or not DATE_RE.match(date):
        raise Bad('bad-value', 'The date is YYYY-MM-DD.')
    try:
        datetime.date.fromisoformat(date)
    except ValueError:
        raise Bad('bad-value', 'The date is YYYY-MM-DD.') from None
    return text.strip(), source.strip(), date


def add_comment(parsed, ov, comments, target, text, source=None, date=None):
    """Add a comment to a block or row -> the comment."""
    _target(parsed, ov, target)
    text, source, date = _comment_values(text, source, date, datetime.date.today().isoformat())
    ids = {c.get('id') for c in comments}
    cid = secrets.token_hex(4)
    while cid in ids:
        cid = secrets.token_hex(4)
    c = dict(id=cid, target=target, text=text, source=source, date=date, at=_now())
    comments.append(c)
    return c


def _comment(comments, cid):
    c = next((c for c in comments if c.get('id') == cid), None) if isinstance(cid, str) and CID_RE.match(cid) else None
    if c is None:
        raise Bad('not-found', 'No such comment.')
    return c


def edit_comment(comments, cid, body):
    """Change a comment's text, source or date (only the keys body has)."""
    c = _comment(comments, cid)
    if not isinstance(body, dict) or not body or not set(body) <= {'text', 'source', 'date'}:
        raise Bad('bad-request', 'Only text, source and date can be set.')
    text, source, date = _comment_values(body.get('text', c['text']), body.get('source', c.get('source')),
                                         body.get('date', c['date']), c['date'])
    c.update(text=text, source=source, date=date)
    return c


def delete_comment(comments, cid):
    c = _comment(comments, cid)
    comments.remove(c)


# ---- the overridden view ---------------------------------------------------------------------------------------------

def apply(parsed, ov):
    """parsed with overrides applied (a copy; parsed is untouched). See the module doc."""
    out = copy.deepcopy(parsed or {})
    ov = norm(copy.deepcopy(ov) if isinstance(ov, dict) else {})
    types = out.get('io_types') or []

    def put(obj, vals):
        for f, v in vals.items():
            if f.startswith('io.'):
                obj.setdefault('io', {})[f[3:]] = v
            else:
                obj[f] = v

    for b in out.get('blocks', []):
        put(b, ov['fields'].get(b['id'], {}))
        for r in b.get('points', []) + b.get('devices', []):
            put(r, ov['fields'].get(r['id'], {}))
            if r['id'] in ov['removed']:
                r['removed'] = True
        pts, devs = [], []
        for a in ov['added']:
            if a.get('block') != b['id'] or a.get('kind') not in KINDS:
                continue
            r = dict(id=a['id'], row=None, added=True)
            if a['kind'] == 'point':
                r.update(name=a.get('name'), io={t: a.get('io.' + t) for t in types}, notes=a.get('notes') or '',
                         device=a.get('device'), device_qty=a.get('device_qty'))
                pts.append((r, a.get('after')))
            else:
                r.update(name=a.get('name'), qty=a.get('qty'), kind=None)
                devs.append((r, a.get('after')))
        b['points'] = place(b.get('points', []), pts)
        b['devices'] = place(b.get('devices', []), devs)
        b['io'] = {t: sum(_num(p['io'].get(t)) or 0 for p in b.get('points', []) if not p.get('removed'))
                   for t in types}
    return out


# ---- request bodies (the routes: estimating/routes.py) ---------------------------------------------------------------

def handle_overrides(parsed, st, method, body):
    """One write to an estimate's overrides; st is its state (changed in place) -> extra keys for the answer.
      PUT  {target, set: {field: value}}      override fields
      PUT  {target, revert: [field…] | "all"} drop overrides ("all": every field and the Removed mark; an added row
                                              is deleted)
      PUT  {target, removed: true | false}    mark a row Removed / take the mark off (removing an added row deletes it)
      POST {block, kind?, set?: {field: value}, after? | before?: row id}  add a row (at the end of its list, or
                                              right after / before that row) -> {row: its id}"""
    if not isinstance(body, dict):
        raise Bad('bad-request', 'Send a JSON object.')
    ov = st['overrides'] = norm(st.get('overrides'))
    comments = st.setdefault('comments', [])
    checks = st.setdefault('checks', {})
    if method == 'POST':
        if not set(body) <= {'block', 'kind', 'set', 'after', 'before'} or 'block' not in body:
            raise Bad('bad-request', 'Send {"block", "kind", "set", "after" or "before"}.')
        return dict(row=add_row(parsed, ov, body['block'], body.get('kind'), body.get('set'), body.get('after'),
                                body.get('before')))
    ops = set(body) - {'target'}
    if 'target' not in body or len(ops) != 1 or not ops <= {'set', 'revert', 'removed'}:
        raise Bad('bad-request', 'Send {"target"} and one of "set", "revert" or "removed".')
    t = body['target']
    if 'set' in body:
        set_fields(parsed, ov, t, body['set'])
    elif 'revert' in body:
        which = body['revert']
        revert(parsed, ov, t, None if which == 'all' else which, comments, checks)
    else:
        if not isinstance(body['removed'], bool):
            raise Bad('bad-request', '"removed" is true or false.')
        if body['removed']:
            remove_row(parsed, ov, t, comments, checks)
        else:
            restore_row(parsed, ov, t)
    return {}


def handle_comments(parsed, st, method, cid, body):
    """One write to an estimate's comments -> extra keys for the answer.
      POST   {target, text, source?, date?}   add one -> {comment}
      PUT    <cid> {text?, source?, date?}    change one -> {comment}
      DELETE <cid>                            delete one"""
    ov = st['overrides'] = norm(st.get('overrides'))
    comments = st.setdefault('comments', [])
    if method == 'POST':
        if not isinstance(body, dict) or not set(body) <= {'target', 'text', 'source', 'date'}:
            raise Bad('bad-request', 'Send {"target", "text", "source", "date"}.')
        return dict(comment=add_comment(parsed, ov, comments, body.get('target'), body.get('text'),
                                        body.get('source'), body.get('date')))
    if method == 'PUT':
        return dict(comment=edit_comment(comments, cid, body))
    delete_comment(comments, cid)
    return {}
