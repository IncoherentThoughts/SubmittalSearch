"""Catalog links (#104, DESIGN.md › Estimating › Catalog links, E7 E24 E25): estimate device names and the part numbers
inside notes, linked to the parts catalog. Standard library only.

The catalog is the Parts tab's: engine/parts_search.index() over <parts_tool>/data/catalog.json and
<data_dir>/standard_parts.json (one cached index, rebuilt when a file changes). The picker's search is that index's
search, the same as GET /api/parts/search; this module only answers with records instead of record numbers and puts
standard parts first. Part-number keys are engine.parts_search.pnorm (the Parts tab's and the parts tool's match key:
lower case, only letters, digits and '+').

Matching (tested in tests/test_estimate_catalog.py)
  device name   the name map first (below); else the whole name, trimmed, is a catalog part number: pnorm(name) equals
                a catalog record's pnorm(PartNumber), at least 3 characters (the first record wins, as on the Parts tab).
                Never a part of the name, never a near miss: names are estimate shorthand and most link only by a pick.
  notes         each run of letters, digits and - + . (split at spaces and other punctuation; a trailing . is not
                part of it) whose key has 4+ characters and a digit and equals a catalog part number's key.
  Standard-only parts (on the standard list, not in the catalog) never link automatically; the picker offers them.

The name -> part map: <data_dir>/estimating/aliases.json, shared by every estimate and editable by hand:
  {"names": {"<name>": {"name": "<name as typed>", "part": "<PartNumber>", "id": "<PartID>", "at": "<when>"}
                       | {"name": ..., "typed": true, "at": ...}       Use as typed: a device that is not in the catalog
                       | "<PartNumber>"}}                              the short form, for hand edits
  Keys are the name with its spaces collapsed, case-folded (alias_key); a hand-written key is read the same way. A pick
  finds its part by PartID, else by part number (a standard-only part has no PartID). A picked part the catalog has lost
  shows as missing; the entry is kept.

API (estimating/routes.py mounts it; errors are estimates.Refused)
  GET  /api/estimating/parts/search?q=   the picker: {q, hits: [card], total}; standard parts first after any exact
                                         part-number hit
  POST /api/estimating/parts/links       {names: [...], notes: [...]} -> {names: {name: link | null},
                                         notes: {text: [[start, end, key]]}, parts: {key: card}, catalog: true | false}
                                         link = {how: exact | alias | typed, part: key | null, missing?: PartNumber}
                                         (POST only for its body: it writes nothing)
  GET  /api/estimating/aliases           {names: {key: entry}} as stored
  PUT  /api/estimating/aliases           {name, part: {id?, number}} | {name, typed: true} | {name, clear: true}
                                         -> {name, link, parts}
A card: {key, PartNumber, Manufacturer, Description, Category, ID, Cutsheet, standard (the standard list's record or
null), nosd (standard-only), dups (catalog records sharing the part number)}; key = 'id:<PartID>' or 's:<PartNumber>'.
"""
import datetime, json, os, re, threading
from urllib.parse import parse_qs

from engine import parts_search
from engine.parts_search import pnorm
from web import inside
from .estimates import Refused

ALIASES = 'aliases.json'
MIN_NAME = 3                         # a device name's key needs this many characters to link
MIN_NOTE = 4                         # a token in notes: this many, and a digit
NOTE_TOKEN = re.compile(r'[A-Za-z0-9+][A-Za-z0-9+\-.]*')
MAX_ITEMS, MAX_TEXT = 4000, 2000     # per links request
SEARCH_LIMIT = 40


def alias_key(name):
    """The map's key for a device name: spaces collapsed, case-folded."""
    return ' '.join(str(name or '').split()).casefold()


def part_key(rec):
    return 'id:%s' % rec['ID'] if rec.get('ID') else 's:%s' % rec.get('PartNumber', '')


def note_spans(text, known):
    """[(start, end, pnorm key)] of the part numbers inside a note; known(key) says whether key is a catalog part."""
    out = []
    for m in NOTE_TOKEN.finditer(text or ''):
        a, b = m.span()
        while b > a and text[b - 1] in '.-':
            b -= 1
        k = pnorm(text[a:b])
        if len(k) >= MIN_NOTE and any(c.isdigit() for c in k) and known(k):
            out.append((a, b, k))
    return out


def name_part(name, known):
    """The pnorm key of a device name that is itself a catalog part number, else None."""
    k = pnorm((name or '').strip())
    return k if len(k) >= MIN_NAME and known(k) else None


class Links:
    """The catalog (through engine.parts_search) and the name map of one data folder."""

    def __init__(self, catalog_path, data_dir):
        self.catalog_path, self.data_dir = catalog_path, data_dir
        self.root = os.path.join(data_dir, 'estimating')
        self.lock = threading.RLock()
        self._by = (None, None)

    # ---- the catalog ----
    def index(self):
        try:
            return parts_search.index(self.catalog_path, self.data_dir)
        except OSError:
            return None

    def _maps(self):
        """(index, {pnorm: first catalog record}, {PartID: record}, {pnorm: [records incl. standard-only]}) or Nones."""
        ix = self.index()
        if ix is None:
            return None, {}, {}, {}
        if self._by[0] is not ix:
            num, ids, every = {}, {}, {}
            for i, r in enumerate(ix.recs):
                k = ix.pn[i]
                every.setdefault(k, []).append(r)
                if i < ix.n_catalog:
                    num.setdefault(k, r)
                    if r.get('ID'):
                        ids.setdefault(str(r['ID']), r)
            self._by = (ix, (num, ids, every))
        return (ix,) + self._by[1]

    @staticmethod
    def card(rec, every):
        n = sum(1 for r in every.get(pnorm(rec.get('PartNumber')), ()) if not r.get('_nosd'))
        return dict(key=part_key(rec), PartNumber=rec.get('PartNumber', ''), Manufacturer=rec.get('Manufacturer', ''),
                    Description=rec.get('Description', ''), Category=rec.get('Category', ''), ID=str(rec.get('ID') or ''),
                    Cutsheet=rec.get('Cutsheet') or '', standard=rec.get('_std'), nosd=bool(rec.get('_nosd')), dups=n)

    # ---- the name map ----
    def _path(self):
        p = inside(self.root, ALIASES)
        if not p:
            raise Refused(500, 'path', 'Storage path refused.')
        return p

    def aliases(self):
        """{key: entry} from aliases.json (hand edits allowed: the short form, keys in any case or spacing)."""
        try:
            with open(self._path(), encoding='utf-8') as f:
                raw = json.load(f)
        except (OSError, ValueError):
            return {}
        names = raw.get('names') if isinstance(raw, dict) else None
        out = {}
        for k, v in (names or {}).items() if isinstance(names, dict) else ():
            if isinstance(v, str):
                v = dict(name=k, part=v)
            if not isinstance(v, dict):
                continue
            key = alias_key(v.get('name') or k)
            if key and (v.get('typed') is True or (isinstance(v.get('part'), str) and v['part'].strip())):
                out[key] = v
        return out

    def _resolve_alias(self, entry, ids, every):
        """An alias entry -> (link, record or None)."""
        if entry.get('typed') is True:
            return dict(how='typed', part=None), None
        rec = ids.get(str(entry.get('id') or '')) if entry.get('id') else None
        if rec is None:
            hits = every.get(pnorm(entry.get('part')), [])
            rec = next((r for r in hits if not r.get('_nosd')), hits[0] if hits else None)
        if rec is None:
            return dict(how='alias', part=None, missing=entry.get('part')), None
        return dict(how='alias', part=part_key(rec)), rec

    def links(self, names=(), notes=()):
        ix, num, ids, every = self._maps()
        al = self.aliases()
        known = num.__contains__
        parts, out_n, out_t = {}, {}, {}

        def add(rec):
            k = part_key(rec)
            if k not in parts:
                parts[k] = self.card(rec, every)
            return k

        for name in names:
            e = al.get(alias_key(name))
            if e is not None:
                link, rec = self._resolve_alias(e, ids, every)
                if rec is not None:
                    add(rec)
                out_n[name] = link
                continue
            k = name_part(name, known)
            out_n[name] = dict(how='exact', part=add(num[k])) if k else None
        for text in notes:
            sp = note_spans(text, known)
            if sp:
                out_t[text] = [[a, b, add(num[k])] for a, b, k in sp]
        return dict(names=out_n, notes=out_t, parts=parts, catalog=ix is not None)

    def set_alias(self, body):
        """Pick a part for a name, use it as typed, or clear the pick: one entry of aliases.json."""
        if not isinstance(body, dict) or 'name' not in body or not set(body) <= {'name', 'part', 'typed', 'clear'} \
                or len(set(body) & {'part', 'typed', 'clear'}) != 1:
            raise Refused(400, 'bad-request', 'Send {name, part: {id, number}}, {name, typed: true} or {name, clear: true}.')
        name = body['name']
        if not isinstance(name, str) or not name.strip() or len(name) > 300:
            raise Refused(400, 'bad-name', 'The device name is missing or too long.')
        name, key = ' '.join(name.split()), alias_key(name)
        entry = None
        if 'part' in body:
            p = body['part']
            if not isinstance(p, dict) or not isinstance(p.get('number'), str) or not isinstance(p.get('id', ''), str):
                raise Refused(400, 'bad-part', 'A part is {id, number}.')
            _, _, ids, every = self._maps()
            rec = ids.get(p.get('id')) if p.get('id') else None
            if rec is None or pnorm(rec.get('PartNumber')) != pnorm(p['number']):
                hits = every.get(pnorm(p['number']), [])
                rec = None if p.get('id') else next((r for r in hits if not r.get('_nosd')), hits[0] if hits else None)
            if rec is None:
                raise Refused(400, 'unknown-part', 'That part is not in the catalog or the standard list.')
            entry = dict(name=name, part=rec.get('PartNumber', ''), id=str(rec.get('ID') or ''))
        elif 'typed' in body:
            if body['typed'] is not True:
                raise Refused(400, 'bad-request', 'typed is true.')
            entry = dict(name=name, typed=True)
        elif body['clear'] is not True:
            raise Refused(400, 'bad-request', 'clear is true.')
        with self.lock:
            path = self._path()
            try:
                with open(path, encoding='utf-8') as f:
                    raw = json.load(f)
            except FileNotFoundError:
                raw = {}
            except (OSError, ValueError):
                raise Refused(409, 'aliases-unreadable', 'aliases.json could not be read; fix it by hand first.') from None
            names = raw.get('names') if isinstance(raw, dict) and isinstance(raw.get('names'), dict) else {}
            names = {k: v for k, v in names.items()
                     if alias_key(v.get('name') if isinstance(v, dict) and v.get('name') else k) != key}
            if entry is not None:
                entry['at'] = datetime.datetime.now().isoformat(timespec='seconds')
                names[key] = entry
            os.makedirs(self.root, exist_ok=True)
            tmp = path + '.tmp'
            with open(tmp, 'w', encoding='utf-8') as f:
                json.dump(dict(raw if isinstance(raw, dict) else {}, names=dict(sorted(names.items()))), f,
                          ensure_ascii=False, indent=1)
            os.replace(tmp, path)
        got = self.links([name])
        return dict(name=name, link=got['names'][name], parts=got['parts'])

    # ---- the picker ----
    def search(self, q):
        q = (q or '').strip()
        if not q:
            raise Refused(400, 'bad-request', 'Nothing to search for.')
        if len(q) > 200:
            raise Refused(400, 'bad-request', 'Query too long.')
        ix, _, _, every = self._maps()
        if ix is None:
            raise Refused(503, 'no-catalog', 'The parts catalog could not be read.')
        hits = ix.search(q)['hits']
        # an exact part-number hit stays on top; then standard parts, then the rest, each in the search's order
        hits.sort(key=lambda h: 0 if h[1] >= 100 else 1 if ix.recs[h[0]].get('_std') else 2)
        return dict(q=q, total=len(hits), hits=[self.card(ix.recs[h[0]], every) for h in hits[:SEARCH_LIMIT]])


# ---- request helpers for routes.py -------------------------------------------------------------------------------------

def search_query(query):
    return (parse_qs(query or '').get('q') or [''])[-1]


def links_body(body):
    """{names, notes} of a links request, checked: lists of strings, within the limits."""
    if not isinstance(body, dict) or not set(body) <= {'names', 'notes'}:
        raise Refused(400, 'bad-request', 'Send {names: [...], notes: [...]}.')
    out = []
    for k in ('names', 'notes'):
        v = body.get(k, [])
        if not isinstance(v, list) or len(v) > MAX_ITEMS or not all(isinstance(s, str) and len(s) <= MAX_TEXT for s in v):
            raise Refused(400, 'bad-request', '%s is a list of short texts.' % k)
        out.append(list(dict.fromkeys(v)))
    return out
