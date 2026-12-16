"""Search over the index (DESIGN.md › Search).

Query language
  words          all words inside one shape's text, any order; each word also matches as a prefix (2+ letters);
                 words of 5+ letters also match with one typo; rank exact > prefix > typo
  tags           a word with a digit matches on tag boundaries: HPC-1 finds HPC-1 and HPC-1/2, not HPC-10;
                 a plain word matches the head of a tag: HPC finds HPC-1, HPC-2A
  "a b"          exact phrase: words in order, no prefix, no typos; synonyms still apply
  ="a b"         strictly literal: the text as typed (case-insensitive substring), no synonyms
  p1 + p2        every part must appear in the same container (Together in: job / section / sheet)
  - p            drop containers that contain p
  no OR, no regex

SOO: shapes the index marks as sequence-of-operation prose (engine/soo.py) are left out of every part, + and -,
unless search(..., soo=True). Either way the result's soo_hits counts the hits that sit in SOO text when it is
searched, so the UI can offer to turn it on.

Scopes: all jobs, one job, one section (drawing file) of a job, one page (sheet).

usage (CLI, for trying queries):  python -I engine/search.py "\"HPC\" + valve" [--scope all|job:<id>|...] [--together job]
"""
import bisect
import json
import os
import re
import sys
import time

if __package__ in (None, ''):
    sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from engine import text as T  # noqa: E402
from engine.synonyms import Synonyms  # noqa: E402

KINDS = ('exact', 'prefix', 'typo')
LEVELS = {'job': 0, 'section': 1, 'sheet': 2}
SCOPE_LEVEL = {'all': -1, 'job': 0, 'section': 1, 'page': 2, 'sheet': 2}


class QueryError(ValueError):
    pass


class Part:
    def __init__(self, sign, mode, raw):
        self.sign, self.mode, self.raw = sign, mode, raw       # sign '+' / '-'; mode words / phrase / literal
        self.words = T.words(raw) if mode != 'literal' else []
        self.lit = T.norm(raw) if mode == 'literal' else ''

    def __repr__(self):
        return f'Part({self.sign}{self.mode}:{self.raw!r})'


def parse(q):
    """query string -> [Part]; '+' / '-' outside quotes split parts ('-' only at a word start: HPC-1 stays one word)"""
    parts, buf, sign, inq = [], [], '+', False

    def flush(nxt):
        nonlocal buf, sign
        s = ''.join(buf).strip()
        if s:
            parts.append(_part(sign, s))
        buf, sign = [], nxt

    for i, c in enumerate(q):
        if c == '"':
            inq = not inq
            buf.append(c)
        elif not inq and c == '+':
            flush('+')
        elif not inq and c == '-' and (i == 0 or q[i - 1].isspace()) and i + 1 < len(q) \
                and (q[i + 1].isspace() or q[i + 1] in '"=' or q[i + 1].isalnum()):
            flush('-')
        else:
            buf.append(c)
    if inq:
        raise QueryError('unmatched quote')
    s = ''.join(buf).strip()
    if s:
        parts.append(_part(sign, s))
    if not any(p.sign == '+' for p in parts):
        raise QueryError('nothing to search for' if not parts else 'a search needs at least one part that is not excluded')
    return parts


def _part(sign, s):
    if s.startswith('="') and s.endswith('"') and len(s) > 3:
        p = Part(sign, 'literal', s[2:-1])
        if not p.lit:
            raise QueryError('empty literal')
        return p
    if s.startswith('"') and s.endswith('"') and len(s) > 2 and s.count('"') == 2:
        p = Part(sign, 'phrase', s[1:-1])
    else:
        p = Part(sign, 'words', s.replace('"', ' '))
    if not p.words:
        raise QueryError(f'no searchable words in {s!r}')
    return p


class Engine:
    def __init__(self, index, synonyms=None):
        t0 = time.perf_counter()
        self.jobs = index['jobs']
        self.shapes = index['shapes']
        self.syn = synonyms or Synonyms([])
        self.soo = [len(s) > 8 and bool(s[8]) for s in self.shapes]     # older indexes have no flag: nothing is SOO
        self.job_by_id = {j['id']: i for i, j in enumerate(self.jobs)}
        self.sheet_of = [0] * len(self.shapes)       # shape ordinal -> sheet ordinal
        self.sheets = []                             # sheet ordinal -> (job i, section i, sheet dict)
        for ji, j in enumerate(self.jobs):
            for si, sec in enumerate(j['sections']):
                for sh in sec['sheets']:
                    n = len(self.sheets)
                    self.sheets.append((ji, si, sh))
                    a, b = sh['s']
                    for k in range(a, b):
                        self.sheet_of[k] = n
        self.toks = []
        self.normtext = []
        post = {}
        for i, s in enumerate(self.shapes):
            nt = T.norm(s[0])
            self.normtext.append(nt)
            tl = T.words(s[0])
            self.toks.append(tl)
            for t in set(tl):
                post.setdefault(t, []).append(i)
        self.post = post
        self.alpha = sorted(t for t in post if not T.is_tag(t))
        self.tags = sorted(t for t in post if T.is_tag(t))
        self.heads = {}
        for t in self.tags:
            h = T.tag_head(t)
            if h:
                self.heads.setdefault(h, []).append(t)
        self.dels = {}
        for t in self.alpha:
            if len(t) >= 4:
                for d in T.deletes(t) | {t}:
                    self.dels.setdefault(d, []).append(t)
        self.load_seconds = round(time.perf_counter() - t0, 2)

    @classmethod
    def load(cls, library):
        with open(os.path.join(library, 'search', 'index.json'), encoding='utf-8') as f:
            idx = json.load(f)
        return cls(idx, Synonyms.load(library))

    # ---- one word -> {term: kind} ----
    def terms(self, w, exact_only=False):
        out = {}
        if T.is_tag(w):
            lo = bisect.bisect_left(self.tags, w)
            for t in self.tags[lo:bisect.bisect_left(self.tags, w + '￿')]:
                if T.tag_match(w, t):
                    out[t] = 0
            return out
        if w in self.post:
            out[w] = 0
        for t in self.heads.get(w, ()):
            out[t] = 0
        if exact_only:
            return out
        if len(w) >= 2:
            lo = bisect.bisect_left(self.alpha, w)
            for t in self.alpha[lo:bisect.bisect_left(self.alpha, w + '￿')]:
                out.setdefault(t, 1)
        if len(w) >= 5:
            for d in T.deletes(w) | {w}:
                for t in self.dels.get(d, ()):
                    if t not in out and T.osa1(w, t):
                        out[t] = 2
        return out

    def _shapes_for(self, termkinds, rng):
        a, b = rng
        best = {}
        for t, k in termkinds.items():
            pl = self.post.get(t, ())
            lo, hi = bisect.bisect_left(pl, a), bisect.bisect_left(pl, b)
            for s in pl[lo:hi]:
                if best.get(s, 9) > k:
                    best[s] = k
        return best

    def _alt_hits(self, words, phrase, rng):
        """shapes matching one word list -> ({shape: kind}, matched terms)"""
        per, terms = [], set()
        for w in words:
            tk = self.terms(w, exact_only=phrase)
            terms.update(tk)
            per.append((tk, self._shapes_for(tk, rng)))
        per.sort(key=lambda x: len(x[1]))
        hits = dict(per[0][1]) if per else {}
        for _, m in per[1:]:
            hits = {s: max(k, m[s]) for s, k in hits.items() if s in m}
            if not hits:
                break
        if phrase and len(words) > 1:
            sets = [set(self.terms(w, True)) for w in words]
            n = len(words)
            ok = {}
            for s in hits:
                tl = self.toks[s]
                if any(all(tl[i + k] in sets[k] for k in range(n)) for i in range(len(tl) - n + 1)):
                    ok[s] = 0
            hits = ok
        return hits, terms

    def part_hits(self, part, rng):
        """{shape: kind}, matched terms, literal string (for marks), expanded forms,
        {shape: index into forms} for shapes found only through a synonym (the meaning the hit is labelled with)"""
        if part.mode == 'literal':
            a, b = rng
            hits = {s: 0 for s in range(a, b) if part.lit in self.normtext[s]}
            return hits, set(), [part.lit], [part.raw], {}
        alts = self.syn.expand(part.words)
        hits, terms, via = {}, set(), {}
        for ai, alt in enumerate(alts):
            h, t = self._alt_hits(alt, part.mode == 'phrase', rng)
            if h:
                terms |= t
            for s, k in h.items():
                if hits.get(s, 9) > k:
                    hits[s] = k
                    via[s] = ai
                elif hits[s] == k and via.get(s, 0) > ai:
                    via[s] = ai
        return hits, terms, [], [' '.join(a) for a in alts], {s: ai for s, ai in via.items() if ai}

    # ---- scope ----
    def _scope(self, scope):
        if scope in (None, 'all') or (isinstance(scope, dict) and scope.get('level', 'all') == 'all'):
            return 'all', (0, len(self.shapes)), None
        if isinstance(scope, str):
            lvl, _, rest = scope.partition(':')
            bits = rest.split('/') if rest else []
            scope = dict(level=lvl, job=bits[0] if bits else None,
                         section=bits[1] if lvl == 'section' and len(bits) > 1 else None,
                         sheet=bits[1] if lvl in ('page', 'sheet') and len(bits) > 1 else None)
        lvl = scope['level']
        if lvl not in SCOPE_LEVEL:
            raise QueryError(f'unknown scope {lvl!r}')
        ji = self.job_by_id.get(scope.get('job'))
        if ji is None:
            raise QueryError('scope job not found')
        job = self.jobs[ji]
        if lvl == 'job':
            return 'job', tuple(job['s']), ji
        if lvl == 'section':
            sec = next((s for s in job['sections'] if s['file'] == scope.get('section')), None)
            if sec is None:
                raise QueryError('scope section not found')
            return 'section', tuple(sec['s']), ji
        sh = next((x for s in job['sections'] for x in s['sheets'] if x['key'] == scope.get('sheet')), None)
        if sh is None:
            raise QueryError('scope sheet not found')
        return 'page', tuple(sh['s']), ji

    def _container(self, shape, lvl):
        n = self.sheet_of[shape]
        ji, si, _ = self.sheets[n]
        return ji if lvl == 0 else (ji, si) if lvl == 1 else n

    # ---- search ----
    def _combine(self, results, lvl):
        """part results -> [(shape, + part index, kind)]: + part hits in containers holding every + part and no - part"""
        pos = [r for r in results if r[0].sign == '+']
        bad = set()
        for r in results:
            if r[0].sign == '-':
                bad.update(self._container(s, lvl) for s in r[1])
        cont_sets = [{self._container(s, lvl) for s in r[1]} - bad for r in pos]
        ok = set.intersection(*cont_sets) if cont_sets else set()
        return [(s, pidx, k) for pidx, r in enumerate(pos) for s, k in r[1].items() if self._container(s, lvl) in ok]

    def search(self, q, scope='all', together='job', max_items=2000, soo=False):
        """soo: also search sequence-of-operation text (left out by default)"""
        t0 = time.perf_counter()
        parts = parse(q)
        slvl, rng, _ = self._scope(scope)
        if together not in LEVELS:
            raise QueryError(f'unknown together-in level {together!r}')
        lvl = max(LEVELS[together], SCOPE_LEVEL[slvl])
        every = []
        for p in parts:
            every.append((p,) + self.part_hits(p, rng))
        S = self.soo
        with_soo = self._combine(every, lvl)
        soo_hits = sum(1 for s, _, _ in with_soo if S[s])
        if soo:
            results, hits = every, with_soo
        else:
            results = [(p, {s: k for s, k in h.items() if not S[s]}, terms, lits, forms, via)
                       for p, h, terms, lits, forms, via in every]
            hits = self._combine(results, lvl)
        pos = [(i, r) for i, r in enumerate(results) if r[0].sign == '+']
        neg = [r for r in results if r[0].sign == '-']
        out = self._group(hits, [r for _, r in pos], max_items)
        out.update(query=q, scope=slvl, together=together, effective_together=[k for k, v in LEVELS.items() if v == lvl][0],
                   soo=bool(soo), soo_hits=soo_hits,
                   parts=[dict(index=i, sign='+', mode=r[0].mode, text=r[0].raw, forms=r[4])
                          for i, (_, r) in enumerate(pos)] +
                         [dict(index=None, sign='-', mode=r[0].mode, text=r[0].raw, forms=r[4]) for r in neg],
                   ms=round((time.perf_counter() - t0) * 1000, 1))
        return out

    def _marks(self, s, terms, lits):
        nt = self.normtext[s]
        marks = []
        for t, a, b in T.tokens(self.shapes[s][0]):
            if t in terms:
                marks.append([a, b])
        for lit in lits:
            i = nt.find(lit)
            while i >= 0:
                marks.append([i, i + len(lit)])
                i = nt.find(lit, i + 1)
        return nt, sorted(marks)

    def _snippet(self, s, terms, lits, width=160):
        orig = self.shapes[s][0]
        nt, marks = self._marks(s, terms, lits)
        text = orig if len(orig) == len(nt) else nt
        if len(text) <= width:
            return text, marks
        c = marks[0][0] if marks else 0
        a = max(0, min(c - width // 3, len(text) - width))
        b = a + width
        return ('…' if a else '') + text[a:b] + ('…' if b < len(text) else ''), \
            [[x - a + (1 if a else 0), y - a + (1 if a else 0)] for x, y in marks if x >= a and y <= b]

    def _group(self, hits, pos, max_items):
        npart = len(pos)
        jobs = {}
        hits.sort(key=lambda h: (h[0], h[1]))
        total, shown = 0, 0
        for s, pi, k in hits:
            n = self.sheet_of[s]
            ji, si, sh = self.sheets[n]
            job = self.jobs[ji]
            jr = jobs.get(ji)
            if jr is None:
                jr = jobs[ji] = dict(id=job['id'], name=job['name'], hits=0, by_part=[0] * npart, best=2, _secs={})
            sr = jr['_secs'].get(si)
            if sr is None:
                sec = job['sections'][si]
                sr = jr['_secs'][si] = dict(file=sec['file'], label=sec['label'], hits=0, by_part=[0] * npart, _sh={})
            hr = sr['_sh'].get(n)
            if hr is None:
                hr = sr['_sh'][n] = dict(key=sh['key'], page_id=sh['page_id'], label=sh['label'],
                                         pictures=sh.get('pictures', 0), hits=0, by_part=[0] * npart, items=[])
            for r in (jr, sr, hr):
                r['hits'] += 1
                r['by_part'][pi] += 1
            jr['best'] = min(jr['best'], k)
            total += 1
            if shown < max_items:
                shp = self.shapes[s]
                _, _, terms, lits, forms, via = pos[pi]
                snip, marks = self._snippet(s, terms, lits)
                it = dict(part=pi, kind=KINDS[k], el=shp[1], mid=shp[2], top=shp[3], box=shp[4:8],
                          snippet=snip, marks=marks)
                if s in via:
                    it['means'] = forms[via[s]]          # found through a synonym: the meaning it matched
                hr['items'].append(it)
                shown += 1
        for hr in (h for jr in jobs.values() for sr in jr['_secs'].values() for h in sr['_sh'].values()):
            hr['items'].sort(key=lambda it: (KINDS.index(it['kind']), it['box'][1], it['box'][0]))
        order = sorted(jobs.values(), key=lambda j: (j['best'], -j['hits'], j['name'].lower()))
        return dict(total=total, truncated=total > shown, jobs=[_finish(jr) for jr in order])


def _finish(jr):
    """job / section / sheet records in document order (jobs keep their rank order)"""
    secs = jr.pop('_secs')
    jr['best'] = KINDS[jr['best']]
    jr['sections'] = []
    for si in sorted(secs):
        sr = secs[si]
        sh = sr.pop('_sh')
        sr['sheets'] = [sh[n] for n in sorted(sh)]
        jr['sections'].append(sr)
    return jr


def main(argv):
    import argparse
    ap = argparse.ArgumentParser()
    ap.add_argument('query')
    ap.add_argument('--scope', default='all', help='all | job:<id> | section:<id>/<file> | page:<id>/<sheet key>')
    ap.add_argument('--together', default='job', choices=list(LEVELS))
    ap.add_argument('--library')
    a = ap.parse_args(argv)
    from engine import config
    lib = a.library or config.load(need=('library',))['library']
    e = Engine.load(lib)
    r = e.search(a.query, a.scope, a.together)
    print(f"{r['total']} hits in {len(r['jobs'])} jobs, {r['ms']} ms (index load {e.load_seconds} s)")
    for j in r['jobs'][:10]:
        print(f"  {j['name']}: {j['hits']} {j['by_part']} best={j['best']}")


if __name__ == '__main__':
    main(sys.argv[1:])
