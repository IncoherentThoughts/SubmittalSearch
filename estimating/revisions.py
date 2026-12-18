"""Revisions and change orders against Base (#103, DESIGN.md › Estimating › Several documents per job, E13 E18 E19).
Pure functions on parsed workbooks (estimating.workbook.parse) and on the shared state; standard library only. The store
(estimating/estimates.py) calls them; the viewer (ui/estimating/estimates/revisions.js) shows what they give.

Matching is by the parser's stable ids: a block is its equipment name, a row its equipment name + row name (case and
spacing ignored, `#2`… on repeats). A renamed block or row is therefore one removed and one added.

diff(base, other) -> what `other` (a revision or a change order) has against `base`, on the estimates' own values
(overrides are the user's, shared by both, so they never make a difference):
  {blocks: {added:   [{id, name, qty, pts}]     blocks only in other (a change order's new equipment)
            removed: [{id, name, qty, pts}]     blocks only in base
            changed: {block id: {field: [base value, other value]}}   qty (the name is the id)
            pts:     {block id: points}}        every block of other: the sum of its I/O counts (`CO1 +3 pts`)
   rows:   {added:   {row id: {block, name, pt}}   rows only in other, in a block both have
            removed: {row id: {block, name, pt}}   rows only in base, in a block both have
            changed: {row id: {field: [base value, other value]}}}}
  Row fields: a point's io.<type> (every type either template has; blank is 0), notes, device, device_qty; a device-list
  row's qty. Values compare as overrides.same does (3 == '3', blank == None).

Shared state: Base and its revisions keep one checklist (checks, overrides, comments, recheck), stored once, in the
state.json of the chain's root (the Base; see Store.owner). Change orders keep their own. On a revision upload:
carry(shared, prev, new, rev id) brings the checklist onto the new document: a checked row the revision changed (against
the document it revises) is unchecked and marked recheck[row id] = rev id ("re-check: changed in R1"), an override the
revision now agrees with is dropped, and every block or row the state names that the revision doesn't have is listed as
unmatched (kept: the earlier documents still have it). merge(into, src) folds one document's own state into a chain's
when it joins one later (its type set to Revision on the info card).
"""
import datetime

from . import overrides

SHARED = ('checks', 'overrides', 'comments', 'recheck')


def _num(v):
    n = overrides._num(v)
    return 0 if n is None else n


def pts(block):
    """The block's points: the sum of its I/O counts (as typed; text that isn't a number counts 0)."""
    total = sum(_num(v) for p in block.get('points', []) for v in (p.get('io') or {}).values())
    return int(total) if total == int(total) else total


def _blank0(v):
    return 0 if v is None or (isinstance(v, str) and not v.strip()) else v


def _row_fields(row, kind, types):
    if kind == 'point':
        return ['io.' + t for t in types] + ['notes', 'device', 'device_qty']
    return ['qty']


def _value(obj, field):
    v = overrides.estimate_value(obj, field)
    return _blank0(v) if field.startswith('io.') else v


def _changes(a, b, fields):
    out = {}
    for f in fields:
        va, vb = _value(a, f), _value(b, f)
        if not overrides.same(va, vb):
            out[f] = [va, vb]
    return out


def _rows(block):
    return [('point', r) for r in block.get('points', [])] + [('device', r) for r in block.get('devices', [])]


def _types(*parsed):
    out = []
    for p in parsed:
        for t in (p or {}).get('io_types') or []:
            if t not in out:
                out.append(t)
    return out


def diff(base, other):
    """What other has against base (see the module doc)."""
    types = _types(base, other)
    bb = {b['id']: b for b in (base or {}).get('blocks', [])}
    ob = {b['id']: b for b in (other or {}).get('blocks', [])}
    blocks = dict(added=[], removed=[], changed={}, pts={})
    rows = dict(added={}, removed={}, changed={})
    brief = lambda b: dict(id=b['id'], name=b.get('name'), qty=b.get('qty'), pts=pts(b))
    for bid, b in ob.items():
        blocks['pts'][bid] = pts(b)
        a = bb.get(bid)
        if a is None:
            blocks['added'].append(brief(b))
            continue
        ch = _changes(a, b, ['qty'])
        if ch:
            blocks['changed'][bid] = ch
        ar = {r['id']: (k, r) for k, r in _rows(a)}
        orr = {r['id']: (k, r) for k, r in _rows(b)}
        for rid, (k, r) in orr.items():
            if rid not in ar:
                rows['added'][rid] = dict(block=bid, name=r.get('name'), pt=k == 'point')
            elif ar[rid][0] == k:
                ch = _changes(ar[rid][1], r, _row_fields(r, k, types))
                if ch:
                    rows['changed'][rid] = ch
        for rid, (k, r) in ar.items():
            if rid not in orr:
                rows['removed'][rid] = dict(block=bid, name=r.get('name'), pt=k == 'point')
    blocks['removed'] = [brief(b) for bid, b in bb.items() if bid not in ob]
    return dict(blocks=blocks, rows=rows)


# ---- the shared checklist ----------------------------------------------------------------------------------------------

def norm(st):
    """The shared keys of a state, filled in (the same dict)."""
    if not isinstance(st.get('checks'), dict):
        st['checks'] = {}
    st['overrides'] = overrides.norm(st.get('overrides'))
    if not isinstance(st.get('comments'), list):
        st['comments'] = []
    if not isinstance(st.get('recheck'), dict):
        st['recheck'] = {}
    return st


def _ids(parsed):
    """{id: (name, block name)} of every block and row of a parsed workbook."""
    out = {}
    for b in (parsed or {}).get('blocks', []):
        out[b['id']] = (b.get('name'), None)
        for _, r in _rows(b):
            out[r['id']] = (r.get('name'), b.get('name'))
    return out


def unmatched(shared, new, names=()):
    """The blocks and rows the shared state names (a check, an override, a Removed mark, an added row's block, a comment,
    a re-check mark) that the parsed workbook new doesn't have: [{id, name, block, what: [...]}], in the order of the
    documents in names (parsed workbooks to take names from), then the rest."""
    ov = overrides.norm(shared.get('overrides'))
    known = set(_ids(new))
    known |= {a['id'] for a in ov['added'] if a.get('block') in known}
    what = {}

    def note(target, kind):
        if isinstance(target, str) and target not in known:
            what.setdefault(target, [])
            if kind not in what[target]:
                what[target].append(kind)
    for k in shared.get('checks') or {}:
        note(k, 'check')
    for k in ov['fields']:
        note(k, 'override')
    for k in ov['removed']:
        note(k, 'removed')
    for a in ov['added']:
        note(a.get('id'), 'added row')
    for c in shared.get('comments') or []:
        note(c.get('target'), 'comment')
    for k in shared.get('recheck') or {}:
        note(k, 'check')
    look, order = {}, {}
    for p in names:
        for i, (rid, nm) in enumerate(_ids(p).items()):
            look.setdefault(rid, nm)
            order.setdefault(rid, (len(order), i))
    for a in ov['added']:
        look.setdefault(a['id'], (a.get('name'), look.get(a.get('block'), (None,))[0]))
    out = []
    for t, kinds in what.items():
        name, block = look.get(t, (None, None))
        out.append(dict(id=t, name=name or t, block=block, what=kinds))
    out.sort(key=lambda u: order.get(u['id'], (1e9, 0)))
    return out


def carry(shared, prev, new, rev_id, names=()):
    """Bring the shared checklist onto a new revision (changed in place) -> the report stored on the revision:
    {at, checks, rechecked: [row id], settled, unmatched: [...]}. prev is the parsed document the revision revises."""
    norm(shared)
    d = diff(prev, new)
    rechecked = []
    for rid in d['rows']['changed']:
        if shared['checks'].pop(rid, None):
            shared['recheck'][rid] = rev_id
            rechecked.append(rid)
    # an override the revision now agrees with is no longer one
    ov, settled = shared['overrides'], 0
    rows = {}                                     # every block and row of the revision, by id
    for b in (new or {}).get('blocks', []):
        rows[b['id']] = b
        rows.update((r['id'], r) for _, r in _rows(b))
    for t in list(ov['fields']):
        obj = rows.get(t)
        if obj is None:
            continue
        mine = ov['fields'][t]
        for f in list(mine):
            if overrides.same(mine[f], overrides.estimate_value(obj, f)):
                del mine[f]
                settled += 1
        if not mine:
            del ov['fields'][t]
    known = set(_ids(new))
    return dict(at=datetime.datetime.now().isoformat(timespec='seconds'),
                checks=sum(1 for k in shared['checks'] if k in known), rechecked=rechecked, settled=settled,
                unmatched=unmatched(shared, new, (prev,) + tuple(names)))


def merge(into, src):
    """Fold one document's own checklist (src) into a chain's shared one (into), both changed in place: checks, Removed
    marks and re-check marks are unioned, an override the chain has already wins, added rows and comments are appended."""
    norm(into)
    norm(src)
    into['checks'].update({k: True for k, v in src['checks'].items() if v})
    for k, v in src['recheck'].items():
        into['recheck'].setdefault(k, v)
    a, b = into['overrides'], src['overrides']
    for t, vals in b['fields'].items():
        mine = a['fields'].setdefault(t, {})
        for f, v in vals.items():
            mine.setdefault(f, v)
    for k, v in b['removed'].items():
        a['removed'].setdefault(k, v)
    have = {x['id'] for x in a['added']}
    a['added'] += [x for x in b['added'] if x.get('id') not in have]
    cids = {c.get('id') for c in into['comments']}
    into['comments'] += [c for c in src['comments'] if c.get('id') not in cids]
    for k in SHARED:
        src[k] = {} if k != 'comments' else []
    src['overrides'] = overrides.empty()


def current(docs):
    """The ids of a job's documents that count in its overall progress: the newest of Base and its revisions (they
    share one checklist, so it is counted once) and every change order. docs: summaries or states."""
    chain = [d for d in docs if d.get('type') in ('base', 'revision')]
    out = [d['id'] for d in docs if d.get('type') not in ('base', 'revision')]
    if chain:
        out.append(max(chain, key=lambda d: (d.get('uploaded') or '', d['id']))['id'])
    return set(out)
