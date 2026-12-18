"""Parts tab search (#83): the parts catalog matched with the jobs search's word rules (engine/text.py, synonyms).

Records: the catalog's parts in file order, then the standard parts the catalog has no part number for (the same
list and order the Parts tab builds: ui/finder/catalog.js). A record's text is its maker, vendor, description,
category, part number and PartID, its standard-list text and the user's tags on it.

Matching, best first
  part number   the query with everything but letters, digits and '+' removed (pnorm), against the record's:
                equal 100, starts with 80, contains 60, PartID contains 50; one typo in the leading part 40 (5+ chars)
  words         every word of the query (or of one synonym variant of it) must match the record, each as
                exact token 0 > token prefix 1 > inside the text, punctuation and spaces ignored 2 > one typo 3
                (words of 5+ letters, also in a token's leading part); score 30 - 4 * the worst word's kind, +1 when a word hits the part number
                or maker
Ties: shorter part numbers first, then by part number.
PartsIndex.recs keeps those records (a standard one's list entry in `_std`, `_nosd` when the catalog lacks it), so the
Estimating picker (estimating/catalog.py) answers with records from this same index and search.
"""
import bisect
import json
import os
import re
import threading

from engine import text as T
from engine.synonyms import Synonyms

KINDS = ('exact', 'prefix', 'contains', 'typo')
_PN = re.compile(r'[^0-9a-z+]')
NUM_FIELDS = ('PartNumber', 'Manufacturer', 'ID')
TEXT_FIELDS = ('Vendor', 'Description', 'Category')


def pnorm(s):
    """part-number match key (Catalog.pnorm in ui/finder/catalog.js, the parts tool's catalog.py)"""
    return _PN.sub('', str(s or '').lower())


class PartsIndex:
    def __init__(self, parts, standard=None, tags=None, synonyms=None):
        """parts: catalog records; standard: the standard parts list; tags: {"p:<PartID>": [tag, ...]}"""
        self.syn = synonyms or Synonyms([])
        tags = tags or {}
        recs = [dict(p, _more='') for p in parts]
        by_num = {}
        for r in recs:
            by_num.setdefault(pnorm(r.get('PartNumber')), []).append(r)
        for s in standard or ():
            more = ' '.join(str(x or '') for x in (s.get('Category'), s.get('Subcategory'), s.get('Notes'),
                                                  ' '.join(s.get('Tags') or ())))
            hit = by_num.get(pnorm(s.get('PartNumber')))
            if hit:
                for r in hit:
                    r['_more'] += ' standard ' + more
                    r.setdefault('_std', s)
            else:
                recs.append({'PartNumber': s.get('PartNumber', ''), 'Manufacturer': s.get('Manufacturer', ''),
                             'Description': s.get('Description', ''), 'Category': s.get('Category', ''), 'ID': '',
                             '_more': 'standard ' + more, '_std': s, '_nosd': True})
        self.recs = recs                      # the records hits number (catalog, then standard-only), with _std / _nosd
        self.n_catalog, self.n_extra = len(parts), len(recs) - len(parts)
        self.pn = [pnorm(r.get('PartNumber')) for r in recs]
        self.idn = [pnorm(r.get('ID')) for r in recs]
        self.pnlen = [(len(str(r.get('PartNumber') or '')), str(r.get('PartNumber') or '')) for r in recs]
        self.flat = []                        # per record: pnorm of each field joined by '|' (no joins across fields)
        self.post = {}                        # token -> {record: 0 number/maker field, 1 other}
        self.surf = {}                        # token -> surface spellings, for highlighting
        for i, r in enumerate(recs):
            tg = ' '.join(tags.get('p:' + str(r.get('ID') or ''), ())) if r.get('ID') else ''
            fields = [(0, r.get(k)) for k in NUM_FIELDS] + [(1, r.get(k)) for k in TEXT_FIELDS] + [(1, r['_more']), (1, tg)]
            self.flat.append('|'.join(pnorm(v) for _, v in fields if v))
            for fc, v in fields:
                if not v:
                    continue
                nt = T.norm(str(v))
                for t, a, b in T.tokens(str(v)):
                    d = self.post.setdefault(t, {})
                    if d.get(i, 9) > fc:
                        d[i] = fc
                    sf = self.surf.setdefault(t, set())
                    if len(sf) < 4:
                        sf.add(nt[a:b])
        self.vocab = sorted(self.post)
        self.alpha = [t for t in self.vocab if len(t) >= 4 and not T.is_tag(t)]     # typo candidates

    def __len__(self):
        return len(self.pn)

    # ---- one query word -> {record: (kind, field class, matched token or None)} ----
    def _word(self, w):
        terms = {}
        if w in self.post:
            terms[w] = 0
        if w:
            lo = bisect.bisect_left(self.vocab, w)
            for t in self.vocab[lo:bisect.bisect_left(self.vocab, w + '￿')]:
                terms.setdefault(t, 1)
        if len(w) >= 5 and not T.is_tag(w):
            n = len(w)                        # one typo in the whole token or in its leading part (acutator ~ actuators)
            for t in self.alpha:
                if t not in terms and len(t) >= n - 1 and any(T.osa1(w, t[:m]) for m in (n - 1, n, n + 1)):
                    terms[t] = 3
        out = {}
        for t, k in terms.items():
            for r, fc in self.post[t].items():
                o = out.get(r)
                if o is None or (k, fc) < o[:2]:
                    out[r] = (k, fc, t)
        key = pnorm(w)
        if len(key) >= 2:
            for r, f in enumerate(self.flat):
                if r not in out or out[r][0] > 2:
                    if key in f:
                        out[r] = (2, 1, None)
        return out

    def _words(self, words):
        """records matching every word -> {record: (worst kind, any number/maker hit, matched tokens)}"""
        per = [self._word(w) for w in words]
        if not per:
            return {}
        per.sort(key=len)
        res = {r: (k, fc == 0, {t} if t else set()) for r, (k, fc, t) in per[0].items()}
        for m in per[1:]:
            nxt = {}
            for r, (k, num, ts) in res.items():
                o = m.get(r)
                if o is not None:
                    nxt[r] = (max(k, o[0]), num or o[1] == 0, ts | ({o[2]} if o[2] else set()))
            res = nxt
            if not res:
                break
        return res

    def _pn_score(self, i, qn):
        pn = self.pn[i]
        if not qn:
            return 0
        if pn == qn:
            return 100
        if pn.startswith(qn):
            return 80
        if qn in pn:
            return 60
        if len(qn) >= 3 and qn in self.idn[i]:
            return 50
        if len(qn) >= 5 and any(T.osa1(qn, pn[:n]) for n in (len(qn) - 1, len(qn), len(qn) + 1) if n <= len(pn)):
            return 40
        return 0

    def search(self, q, limit_terms=150):
        """-> {hits: [[record, score, kind]], terms: [...], words: [...], n: catalog count, extra: standard-only count}
        kind: number | exact | prefix | contains | typo"""
        q = (q or '').strip()
        qn = pnorm(q)
        best = {}                             # record -> (score, kind, tokens)
        for i in range(len(self.pn)):
            s = self._pn_score(i, qn)
            if s:
                best[i] = (s, 'number', set())
        for alt in self.syn.expand(T.words(q)):
            for r, (k, num, ts) in self._words(alt).items():
                s = 30 - 4 * k + (1 if num else 0)
                o = best.get(r)
                if o is None or s > o[0]:
                    best[r] = (s, KINDS[k], ts)
                elif o[1] != 'number' and s == o[0]:
                    o[2].update(ts)
        order = sorted(best, key=lambda r: (-best[r][0],) + self.pnlen[r])
        terms = set()
        for r in order[:limit_terms]:
            for t in best[r][2]:
                terms |= self.surf.get(t, set())
        return dict(hits=[[r, best[r][0], best[r][1]] for r in order], terms=sorted(terms, key=lambda t: (-len(t), t)),
                    words=T.words(q), n=self.n_catalog, extra=self.n_extra)


# ---- GET /api/parts/search for server.py ----
_lock = threading.Lock()
_state = {'stamp': None, 'index': None}


def _read(p, default):
    try:
        with open(p, encoding='utf-8') as f:
            return json.load(f)
    except (OSError, ValueError):
        return default


def _stamp(paths):
    out = []
    for p in paths:
        try:
            st = os.stat(p)
            out.append((p, st.st_mtime_ns, st.st_size))
        except OSError:
            out.append((p, None))
    return tuple(out)


def index(catalog, data_dir):
    """the PartsIndex for these files, rebuilt when the catalog, standard list, tags or synonyms change"""
    paths = (catalog, os.path.join(data_dir, 'standard_parts.json'), os.path.join(data_dir, 'tags.json'),
             os.path.join(data_dir, 'synonyms', 'synonyms.json'))
    with _lock:
        return _index(paths, data_dir)


def _index(paths, data_dir):
    st = _stamp(paths)
    if _state['index'] is None or _state['stamp'] != st:
        cat = _read(paths[0], None)
        if cat is None:
            raise OSError('parts catalog could not be read')
        std = _read(paths[1], {}) or {}
        tags = {e['k']: e['t'] for e in _read(paths[2], []) if isinstance(e, dict) and 'k' in e and isinstance(e.get('t'), list)}
        _state.update(stamp=st, index=PartsIndex(cat.get('parts') or [], std.get('parts') or [], tags,
                                                 Synonyms.load(data_dir)))
    return _state['index']


def handle(catalog, data_dir, query_string):
    """-> (json-able object, HTTP status)"""
    from urllib.parse import parse_qs
    q = (parse_qs(query_string or '').get('q') or [''])[-1].strip()
    if not q:
        return {'error': 'nothing to search for'}, 400
    if len(q) > 200:
        return {'error': 'query too long'}, 400
    try:
        ix = index(catalog, data_dir)
    except OSError as e:
        return {'error': str(e)}, 503
    return ix.search(q), 200
