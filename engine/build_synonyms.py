"""Seed the synonym list from the team glossary and mine candidate pairs for review (DESIGN.md › Synonym sources).

usage: python -I engine/build_synonyms.py [--no-docs] [--no-props]
       (paths from config.local.json; needs the search index built first)
out:   <library>/synonyms/synonyms.json     the list the search uses (created / extended, never overwritten)
       <library>/synonyms/candidates.json   one review card per (acronym, proposed meaning), decisions kept across runs
       <library>/synonyms/report.md         what each source gave

Seed: only pairs the glossary states. An entry **ACRONYM**: whose definition opens "A/An/The <expansion>" whose
words spell the acronym, plus any long form it names ('The scope's long form is "..."'). _Avoid_ lists are not
synonyms.

Mining: both forms must be written down together, or side by side; initials only check a pair, never create one.
  paren      "HPC (Heat Pump Chiller)" or "Heat Pump Chiller (HPC)", in one shape, part or document line
  tag        a tag whose head is the acronym next to its expansion in one shape: "HPC-1 HEAT PUMP CHILLER"
  nearby     a shape that is just a tag or acronym, and the shape beside or under it on the sheet that spells it out;
  schedule     the same on schedule / BOM sheets
  aligned    one label written both ways across the jobs: "OA Damper" and "Outside Air Damper"
  shape data SystemDraw point names, labels and part descriptions stored on the shapes (raw renders)
  parts      descriptions in the parts catalog
  doc        abbreviation tables in estimates, scopes and specs (engine.doc_dirs): "AHU   Air Handling Unit"
Only acronyms that appear on the sheets are kept. Frequent acronyms (3+ jobs) with no pair get a card with no guess.
"""
import argparse
import collections
import json
import os
import re
import sys

if __package__ in (None, ''):
    sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from engine import config, doctext, sheets, text as T  # noqa: E402

SMALL = {'of', 'and', 'the', 'for', 'to', 'w', 'with', 'a', 'an', '&'}
STOP = {'AND', 'THE', 'FOR', 'NOT', 'ALL', 'ON', 'OFF', 'TO', 'IN', 'OF', 'NO', 'BY', 'AT', 'OR', 'IS', 'IT', 'BE',
        'AS', 'IF', 'AN', 'UP', 'SEE', 'NEW', 'TYP', 'ARE', 'WITH', 'FROM', 'THIS', 'THAT', 'EACH', 'ONE', 'TWO',
        'PER', 'VIA', 'BUT', 'USE', 'ANY', 'MAY', 'SHALL', 'WILL', 'ONLY', 'NOTE', 'NOTES'}
NO_GUESS_MIN_JOBS = 3
NO_GUESS_MAX = 250
_ENTRY = re.compile(r'^\*\*(?P<term>[^*]+)\*\*:\s*\n(?P<body>(?:(?!^\*\*|^#).*\n?)*)', re.M)
_LONG = re.compile(r'long form is\s+["“]([^"”]+)["”]', re.I)
_ACR = re.compile(r'[A-Z][A-Z0-9]{1,7}$')


def initials(words):
    """first letters of the significant words; a hyphenated word gives one letter per part"""
    out = ''
    for w in words:
        for p in re.split(r'[-/]', w):
            if p and p.lower() not in SMALL and p[0].isalpha():
                out += p[0].lower()
    return out


def _parts(words):
    return [p.lower() for w in words for p in re.split(r'[-/]', w) if p and p.lower() not in SMALL and p[0].isalpha()]


def spells(acr, phrase):
    """the acronym is the initials of the phrase's significant words; a word may also give its first two or three
    letters, in order ('CHW' = CHilled Water, 'HHW' = Heating Hot Water)"""
    a, ps = acr.lower(), _parts(phrase.split())
    if not ps or len(ps) > len(a):
        return False
    if ''.join(p[0] for p in ps) == a:
        return True

    def fit(i, k):                   # letters a[i:] from parts ps[k:]
        if k == len(ps):
            return i == len(a)
        return any(a[i:i + n] == ps[k][:n] and fit(i + n, k + 1) for n in (1, 2, 3) if i + n <= len(a))
    return fit(0, 0)


def seed_from_glossary(md):
    groups = []
    for m in _ENTRY.finditer(md):
        term, body = m.group('term').strip(), m.group('body')
        if not re.fullmatch(r'[A-Z][A-Z0-9]{1,7}', term):
            continue
        first = re.split(r'(?<=\.)\s', body.strip(), maxsplit=1)[0]
        d = re.match(r'^(?:an?|the)\s+(.+?)\.?$', first.strip(), re.I)
        forms = []
        if d:
            exp = re.sub(r'\s*\(.*?\)', '', d.group(1)).strip()
            words = exp.split()
            for n in range(len(words), 0, -1):         # the expansion may trail on ("a heat pump used for ...")
                if spells(term, ' '.join(words[:n])):
                    forms.append(' '.join(words[:n]).lower())
                    break
        if forms:
            forms += [x.strip().lower() for x in _LONG.findall(body)]
            groups.append(dict(forms=[term] + list(dict.fromkeys(forms)), source='glossary', approved=True))
    return groups


_P1 = re.compile(r'\b([A-Z][A-Z0-9]{1,7})\s*\(\s*([A-Za-z][A-Za-z &/-]{2,60}?)\s*\)')
_P2 = re.compile(r'\b([A-Za-z][A-Za-z &/-]{2,60}?)\s*\(\s*([A-Z][A-Z0-9]{1,7})\s*\)')
_TAG = re.compile(r'\b([A-Z]{2,6})-?\d+[A-Z]?\b')
_LINE = re.compile(r'^[\s•·*-]*([A-Z][A-Z0-9/&]{1,7})(?:\s*[-–—=:|]\s*|\s+)([A-Za-z][A-Za-z ,&/\'-]{3,80})')
_ONLY = re.compile(r'^\s*([A-Z]{2,6})(?:-?\d+[A-Z]?(?:[-/]\d+[A-Z]?)?)?\s*$')
_SCHED = re.compile(r'schedule|bill of material|\bbom\b|equipment list|legend', re.I)


def _words_only(s):
    """the run of plain words at the edge of s: letters and hyphens only, anything else ends it"""
    return ' '.join(w for w in s.split() if re.fullmatch(r'[A-Za-z][A-Za-z-]*', w))


def _tail_spelling(acr, phrase):
    """the shortest tail of phrase whose initials spell acr ('the new heat pump chiller' -> 'heat pump chiller')"""
    words = phrase.split()
    for n in range(1, len(words) + 1):
        cand = ' '.join(words[-n:])
        if spells(acr, cand):
            return cand
    return ''


def _head_spelling(acr, phrase):
    words = phrase.split()
    for n in range(1, len(words) + 1):
        cand = ' '.join(words[:n])
        if spells(acr, cand):
            return cand
    return ''


class Found(dict):
    """(ACR, expansion) -> dict(kinds, jobs, docs, n, examples)"""

    def add(self, acr, exp, kind, where, txt, doc=False):
        exp = re.sub(r'[\s-]+', ' ', exp).strip().lower()          # 'air-handling unit' = 'air handling unit'
        acr = acr.upper()
        if len(acr) < 2 or len(exp.split()) < 2:
            return
        r = self.get((acr, exp))
        if r is None:
            r = self[(acr, exp)] = dict(kinds=set(), jobs=set(), docs=set(), n=0, examples=[])
        r['kinds'].add(kind)
        (r['docs'] if doc else r['jobs']).add(where)
        r['n'] += 1
        ex = dict(text=re.sub(r'\s+', ' ', txt).strip()[:140], where=where, kind=kind)
        if len(r['examples']) < 3 and all(e['text'] != ex['text'] for e in r['examples']):
            r['examples'].append(ex)


def mine_text(found, txt, where, kind_paren='paren', doc=False, tags=True):
    """the paren form, and (tags=True) a tag next to its spelled-out name, inside one piece of text"""
    for acr, exp in _P1.findall(txt):
        e = _head_spelling(acr, exp)
        if e:
            found.add(acr, e, kind_paren, where, txt, doc)
    for exp, acr in _P2.findall(txt):
        e = _tail_spelling(acr, exp)
        if e:
            found.add(acr, e, kind_paren, where, txt, doc)
    if not tags:
        return
    for m in _TAG.finditer(txt):
        acr = m.group(1)
        after = _words_only(re.split(r'[,;:(|]', txt[m.end():m.end() + 60])[0])
        before = _words_only(re.split(r'[,;:)|]', txt[max(0, m.start() - 60):m.start()])[-1])
        for e in (_head_spelling(acr, after), _tail_spelling(acr, before)):
            if e and len(e.split()) >= 2:
                found.add(acr, e, 'tag', where, txt, doc)


def mine(shape_texts, found=None):
    """shape_texts: iterable of (job name, text) -> Found {(ACR, expansion): record}"""
    found = Found() if found is None else found
    for job, txt in shape_texts:
        mine_text(found, txt, job)
    return found


def mine_lines(found, text, where, kind='doc', doc=True):
    """abbreviation-table lines ('AHU   Air Handling Unit', 'AHU - ...', 'AHU | ...') and the paren form"""
    for line in text.splitlines():
        if len(line) > 400:
            continue
        m = _LINE.match(line)
        if m:
            acr = m.group(1).replace('/', '').replace('&', '')
            if _ACR.match(acr) and acr not in STOP:
                e = _head_spelling(acr, _words_only(re.split(r'[,;:(|]', m.group(2))[0]))
                if e and len(e.split()) >= 2:
                    found.add(acr, e, kind, where, line, doc)
        mine_text(found, line, where, kind, doc, tags=False)


def mine_nearby(found, sheet_shapes, job, sheet_label):
    """sheet_shapes: [(text, x, y, w, h)]. A shape that is only a tag / acronym, and a shape beside it (same row,
    to the right) or right under it whose text starts with the spelled-out form."""
    kind = 'schedule' if _SCHED.search(sheet_label or '') else 'nearby'
    short = []
    for i, (t, x, y, w, h) in enumerate(sheet_shapes):
        m = _ONLY.match(t)
        if m and m.group(1) not in STOP:
            short.append((i, m.group(1)))
    for i, acr in short:
        t, x, y, w, h = sheet_shapes[i]
        cy = y + h / 2
        for j, (u, x2, y2, w2, h2) in enumerate(sheet_shapes):
            if j == i or len(u) > 200:
                continue
            row = abs((y2 + h2 / 2) - cy) < max(h, h2) * 0.6 and 0 <= x2 - (x + w) < 25 * max(h, 6)
            under = abs(x2 - x) < 3 * max(h, 6) and 0 <= y2 - (y + h) < 2 * max(h, h2)
            if not (row or under):
                continue
            e = _head_spelling(acr, _words_only(re.split(r'[,;:(|]', u)[0]))
            if e and len(e.split()) >= 2:
                found.add(acr, e, kind, job, f'{t} | {u}')


_W = re.compile(r'[A-Za-z]+')


def _spellings(words, cap=6):
    """every acronym the words can spell (see spells): initials, or 1-3 leading letters from each word"""
    ps = _parts(words)
    out = {''}
    for p in ps:
        out = {o + p[:n] for o in out for n in (1, 2, 3) if n <= len(p) and len(o) + n <= cap}
    return {o for o in out if 2 <= len(o)} if ps else set()


def mine_aligned(found, phrases):
    """phrases: [(text, where, kind)] short labels. 'OA Damper' + 'Outside Air Damper' -> (OA, outside air): the
    same words around both forms, the expansion's initials spell the acronym."""
    spans = collections.defaultdict(list)          # (prefix, initials, suffix) -> [(expansion, where)]
    acrs = []
    for txt, where, kind in phrases:
        ws = _W.findall(txt)
        if not 2 <= len(ws) <= 8:
            continue
        low = tuple(w.lower() for w in ws)
        for i, w in enumerate(ws):
            if w.isupper() and 2 <= len(w) <= 6 and w not in STOP:
                acrs.append((low[:i], w, low[i + 1:], txt, where, kind))
        for a in range(len(ws)):
            for b in range(a + 2, min(len(ws), a + 6) + 1):
                if low[a] in SMALL or low[b - 1] in SMALL:
                    continue
                exp = ' '.join(low[a:b])
                for ini in _spellings(low[a:b]):
                    spans[(low[:a], ini, low[b:])].append((exp, txt, where))
    for pre, acr, suf, txt, where, kind in acrs:
        ctx = [w for w in pre + suf if w not in SMALL]
        if not ctx:
            continue
        for exp, txt2, where2 in spans.get((pre, acr.lower(), suf), ())[:20]:
            found.add(acr, exp, 'aligned' if kind == 'sheet' else kind, where, f'{txt}  ⇄  {txt2}')


_CP = re.compile(r'<v:cp [^>]*?v:nameU="(PointName|Description|Label|Label3)"[^>]*?v:val="VT4\(([^"]*)\)"')


def shape_props(path):
    """point names, labels and part descriptions stored on the shapes of one raw Visio SVG render"""
    import html
    with open(path, encoding='utf-8', errors='replace') as f:
        s = f.read()
    return list({html.unescape(v).strip() for _, v in _CP.findall(s) if v.strip()})


def merge_plurals(found):
    """'coolant distribution units' joins 'coolant distribution unit' when both were found"""
    for (acr, exp) in list(found):
        if exp.endswith('s') and (acr, exp[:-1]) in found and (acr, exp) in found:
            a, b = found[(acr, exp[:-1])], found.pop((acr, exp))
            for k in ('kinds', 'jobs', 'docs'):
                a[k] |= b[k]
            a['n'] += b['n']
            a['examples'] = (a['examples'] + b['examples'])[:3]


def acronym_jobs(idx):
    """-> (acronym -> jobs whose sheets show it as a word or a tag head, caps word -> jobs for the no-guess cards,
    plain words: 3+ letters written in lower / title case 3+ times)"""
    jobs = collections.defaultdict(set)
    caps = collections.defaultdict(set)
    lower = collections.Counter()
    for ji, j in enumerate(idx['jobs']):
        a, b = j['s']
        for s in idx['shapes'][a:b]:
            t = s[0]
            for tok in set(T.words(t)):
                h = T.tag_head(tok)
                jobs[h or tok].add(ji)
            for w in re.findall(r'\b[A-Za-z]{2,6}\b', t):
                if w.isupper():
                    caps[w].add(ji)
                elif w.islower() or w.istitle():
                    lower[w.lower()] += 1
            for m in _TAG.finditer(t):
                caps[m.group(1)].add(ji)
    words = {w for w, n in lower.items() if n >= 3 and len(w) >= 3}      # 'net', 'red', 'high': words, not acronyms
    return ({k: len(v) for k, v in jobs.items()},
            {k: len(v) for k, v in caps.items() if k.lower() not in words and k not in STOP}, words)


def merge_seed(existing, seed):
    have = {tuple(T.words(f)) for g in existing.get('groups', []) for f in g.get('forms', [])}
    added = 0
    for g in seed:
        if not any(tuple(T.words(f)) in have for f in g['forms']):
            existing.setdefault('groups', []).append(g)
            added += 1
    return added


def plain_words(exp, caps):
    """a guess is spelled-out words: each 3+ letters (small words aside) and none of them an acronym itself
    ('chw return', 'fc c', 'vfd fault dc' are not expansions)"""
    return all(w in SMALL or (len(w) >= 3 and w.upper() not in caps) for w in exp.split())


def cards(found, seen, caps, known, old, words=frozenset()):
    """review cards: one per (acronym, meaning) for acronyms on the sheets, then frequent acronyms with no guess.
    known: acronyms (lower) already in an approved group, for the no-guess list. old: id -> earlier card."""
    out = []
    have = set()
    for (acr, exp), r in found.items():
        n = seen.get(acr.lower(), 0)
        if not n or acr.lower() in words or not plain_words(exp, caps):
            continue
        have.add(acr)
        cid = f'{acr}|{exp}'
        out.append(dict(id=cid, acr=acr, guess=exp, seen=n, kinds=sorted(r['kinds']), jobs=len(r['jobs']),
                        docs=len(r['docs']), n=r['n'], examples=r['examples']))
    extra = sorted(((n, a) for a, n in caps.items() if n >= NO_GUESS_MIN_JOBS and a not in have
                    and a.lower() not in known), reverse=True)[:NO_GUESS_MAX]
    for n, acr in extra:
        out.append(dict(id=f'{acr}|', acr=acr, guess='', seen=n, kinds=[], jobs=0, docs=0, n=0, examples=[]))
    for c in out:
        o = old.get(c['id'], {})
        c['status'] = o.get('status', 'pending')
        if o.get('meaning'):
            c['meaning'] = o['meaning']
    keep = {c['id'] for c in out}
    for cid, o in old.items():                     # a decided card whose evidence went away keeps its decision
        if cid not in keep and o.get('status', 'pending') != 'pending':
            out.append(o)
    out.sort(key=lambda c: (-c.get('seen', 0), c.get('acr', ''), -c.get('n', 0), c.get('guess', '')))
    return out


def read_old(cp):
    if not os.path.exists(cp):
        return {}
    old = {}
    for c in json.load(open(cp, encoding='utf-8')).get('candidates', []):
        cid = c.get('id') or '|'.join(c['forms'][:2])      # cards before v2 had forms [ACR, expansion]
        old[cid] = c if 'id' in c else dict(id=cid, acr=c['forms'][0], guess=c['forms'][1], seen=0, kinds=c['kinds'],
                                            jobs=c['jobs'], docs=0, n=c['shapes'], examples=[], status=c['status'])
    return old


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument('--no-docs', action='store_true', help='skip estimates, scopes and specs')
    ap.add_argument('--no-props', action='store_true', help='skip the shape data in the raw renders')
    a = ap.parse_args(argv)
    cfg = config.load(need=('library',))
    lib = cfg['library']
    d = config.out_dir(cfg, 'synonyms')
    rep = ['# Synonym sources', '']

    sp = os.path.join(d, 'synonyms.json')
    syn = json.load(open(sp, encoding='utf-8')) if os.path.exists(sp) else {
        '_about': 'Synonym groups the search uses; only approved groups count. Edit freely; build_synonyms.py only adds. '
                  'Groups with source "review" are rewritten by the review screen from candidates.json.',
        'groups': []}
    seed = []
    if cfg.get('glossary') and os.path.exists(cfg['glossary']):
        seed = seed_from_glossary(open(cfg['glossary'], encoding='utf-8').read())
    added = merge_seed(syn, seed)
    json.dump(syn, open(sp, 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
    rep.append(f'- glossary: {len(seed)} groups ({added} new)')

    idx = json.load(open(os.path.join(lib, 'search', 'index.json'), encoding='utf-8'))
    found = Found()
    phrases = []

    def counted(label, fn):
        before = len(found)
        fn()
        rep.append(f'- {label}: {len(found) - before} new pairs')
        print(rep[-1], flush=True)

    def sheet_text():
        for j in idx['jobs']:
            for sec in j['sections']:
                for sh in sec['sheets']:
                    a, b = sh['s']
                    rows = [s for s in idx['shapes'][a:b] if not (len(s) > 8 and s[8])]
                    for s in rows:
                        mine_text(found, s[0], j['name'])
                        if len(s[0]) <= 80:
                            phrases.append((s[0], j['name'], 'sheet'))
                    mine_nearby(found, [(s[0], s[4], s[5], s[6], s[7]) for s in rows], j['name'], sh.get('label', ''))
    counted('sheet text (paren, tag, nearby, schedule)', sheet_text)

    def props():
        H = cfg.get('sd_history')
        if not H:
            return
        for j in idx['jobs']:
            for sec in j['sections']:
                for sh in sec['sheets']:
                    p = sheets.raw_svg(H, j['name'], sec['file'], sh['page_id'])
                    if os.path.exists(p):
                        for v in shape_props(p):
                            mine_text(found, v, j['name'], 'shape data')
                            if len(v) <= 80:
                                phrases.append((v, j['name'], 'shape data'))
    if not a.no_props:
        counted('shape data (point names, labels, part descriptions)', props)

    def parts():
        pt = cfg.get('parts_tool')
        p = os.path.join(pt, 'data', 'catalog.json') if pt else ''
        if not os.path.exists(p):
            return
        cat = json.load(open(p, encoding='utf-8'))
        items = cat.get('parts', cat) if isinstance(cat, dict) else cat
        items = items.values() if isinstance(items, dict) else items
        for it in items:
            desc = (it.get('Description') or '') if isinstance(it, dict) else ''
            if desc:
                mine_text(found, desc, 'parts catalog', 'parts', doc=True)
                for seg in desc.split(','):
                    phrases.append((seg, 'parts catalog', 'parts'))
    counted('parts catalog', parts)

    def aligned():
        mine_aligned(found, phrases)
    counted('aligned labels', aligned)

    if not a.no_docs:
        dirs = [x for x in (cfg.get('doc_dirs') or []) if os.path.isdir(x)]
        exe = doctext.find_pdftotext(cfg)

        def docs():
            texts, st = doctext.load_all(dirs, os.path.join(d, 'doccache'), exe)
            rep.append(f'- documents: {st} (pdftotext: {"yes" if exe else "not found, PDFs skipped"})')
            for p, txt in texts:
                mine_lines(found, txt, os.path.basename(p))
        if dirs:
            counted(f'estimates, scopes, specs ({len(dirs)} folders)', docs)
        else:
            rep.append('- documents: engine.doc_dirs not set')

    merge_plurals(found)
    seen, caps, words = acronym_jobs(idx)
    known = {f.lower() for g in syn['groups'] if g.get('approved', True) for f in g.get('forms', [])
             if _ACR.match(f)}
    cp = os.path.join(d, 'candidates.json')
    out = cards(found, seen, caps, known, read_old(cp), words)
    json.dump(dict(_about='Review cards: status pending / approved / unknown; meaning = the meaning typed in review. The review '
                          'screen rewrites the "review" groups of synonyms.json from these.', version=2,
                   candidates=out), open(cp, 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
    guessed = sum(1 for c in out if c['guess'])
    rep += ['', f'cards: {len(out)} ({guessed} with a guess, {len(out) - guessed} acronyms with no guess); '
                f'pending: {sum(c["status"] == "pending" for c in out)}']
    open(os.path.join(d, 'report.md'), 'w', encoding='utf-8').write('\n'.join(rep) + '\n')
    print(rep[-1])


if __name__ == '__main__':
    main()
