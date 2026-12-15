"""Seed the synonym list from the team glossary and mine candidate pairs from the job text (DESIGN.md › Synonyms).

usage: python -I engine/build_synonyms.py      (paths from config.local.json; needs the search index built first)
out:   <library>/synonyms/synonyms.json     the list the search uses (created / extended, never overwritten)
       <library>/synonyms/candidates.json   mined pairs waiting for review (status "pending")

Seed: only pairs the glossary states. An entry **ACRONYM**: whose definition opens "A/An/The <expansion>" whose
words spell the acronym, plus any long form it names ('The scope's long form is "..."'). _Avoid_ lists are not
synonyms.

Mining: both forms must be written together in one shape's text; initials only check the pair, never create one.
  paren   "HPC (Heat Pump Chiller)" or "Heat Pump Chiller (HPC)"
  tag     a tag whose head is the acronym next to its expansion: "HPC-1 HEAT PUMP CHILLER"
Each candidate carries how many jobs / shapes show it, and a few examples.
"""
import collections
import json
import os
import re
import sys

if __package__ in (None, ''):
    sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from engine import config, text as T  # noqa: E402

SMALL = {'of', 'and', 'the', 'for', 'to', 'w', 'with', 'a', 'an', '&'}
_ENTRY = re.compile(r'^\*\*(?P<term>[^*]+)\*\*:\s*\n(?P<body>(?:(?!^\*\*|^#).*\n?)*)', re.M)
_LONG = re.compile(r'long form is\s+["“]([^"”]+)["”]', re.I)


def initials(words):
    """first letters of the significant words; a hyphenated word gives one letter per part"""
    out = ''
    for w in words:
        for p in re.split(r'[-/]', w):
            if p and p.lower() not in SMALL and p[0].isalpha():
                out += p[0].lower()
    return out


def spells(acr, phrase):
    return initials(phrase.split()) == acr.lower()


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


def mine(shape_texts):
    """shape_texts: iterable of (job name, text) -> {(ACR, expansion): dict(kind, jobs, shapes, examples)}"""
    found = collections.defaultdict(lambda: dict(kinds=set(), jobs=set(), shapes=0, examples=[]))

    def add(acr, exp, kind, job, txt):
        exp = re.sub(r'\s+', ' ', exp).strip().lower()
        if len(acr) < 2 or not exp or exp == acr.lower():
            return
        r = found[(acr.upper(), exp)]
        r['kinds'].add(kind)
        r['jobs'].add(job)
        r['shapes'] += 1
        if len(r['examples']) < 3 and txt not in r['examples']:
            r['examples'].append(txt[:120])

    for job, txt in shape_texts:
        for acr, exp in _P1.findall(txt):
            e = _head_spelling(acr, exp)
            if e:
                add(acr, e, 'paren', job, txt)
        for exp, acr in _P2.findall(txt):
            e = _tail_spelling(acr, exp)
            if e:
                add(acr, e, 'paren', job, txt)
        for m in _TAG.finditer(txt):
            acr = m.group(1)
            after = _words_only(re.split(r'[,;:(|]', txt[m.end():m.end() + 60])[0])
            before = _words_only(re.split(r'[,;:)|]', txt[max(0, m.start() - 60):m.start()])[-1])
            for e in (_head_spelling(acr, after), _tail_spelling(acr, before)):
                if e and len(e.split()) >= 2:
                    add(acr, e, 'tag', job, txt)
    return found


def merge_seed(existing, seed):
    have = {tuple(T.words(f)) for g in existing.get('groups', []) for f in g.get('forms', [])}
    added = 0
    for g in seed:
        if not any(tuple(T.words(f)) in have for f in g['forms']):
            existing.setdefault('groups', []).append(g)
            added += 1
    return added


def main():
    cfg = config.load(need=('library',))
    lib = cfg['library']
    d = config.out_dir(cfg, 'synonyms')
    sp = os.path.join(d, 'synonyms.json')
    syn = json.load(open(sp, encoding='utf-8')) if os.path.exists(sp) else {
        '_about': 'Synonym groups the search uses; only approved groups count. Edit freely; build_synonyms.py only adds.',
        'groups': []}
    seed = []
    if cfg.get('glossary') and os.path.exists(cfg['glossary']):
        seed = seed_from_glossary(open(cfg['glossary'], encoding='utf-8').read())
    added = merge_seed(syn, seed)
    json.dump(syn, open(sp, 'w', encoding='utf-8'), ensure_ascii=False, indent=1)

    idx = json.load(open(os.path.join(lib, 'search', 'index.json'), encoding='utf-8'))
    texts = []
    for j in idx['jobs']:
        a, b = j['s']
        texts += [(j['name'], s[0]) for s in idx['shapes'][a:b]]
    found = mine(texts)
    known = {tuple(T.words(f)) for g in syn['groups'] for f in g['forms']}
    cands = []
    for (acr, exp), r in found.items():
        if tuple(T.words(acr)) in known and tuple(T.words(exp)) in known:
            continue
        cands.append(dict(forms=[acr, exp], kinds=sorted(r['kinds']), jobs=len(r['jobs']), shapes=r['shapes'],
                          examples=r['examples'], status='pending'))
    cands.sort(key=lambda c: (-c['jobs'], -c['shapes'], c['forms'][0]))
    cp = os.path.join(d, 'candidates.json')
    old = {tuple(c['forms']): c['status'] for c in json.load(open(cp, encoding='utf-8')).get('candidates', [])} \
        if os.path.exists(cp) else {}
    for c in cands:
        c['status'] = old.get(tuple(c['forms']), 'pending')
    json.dump(dict(_about='Mined synonym pairs. Review: set status to approved / rejected; approved pairs are copied '
                          'into synonyms.json by the review screen.', candidates=cands),
              open(cp, 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
    print(f"seed: {len(seed)} glossary pairs ({added} new); groups in list: {len(syn['groups'])}; "
          f"candidates: {len(cands)} ({sum(c['jobs'] >= 2 for c in cands)} seen in 2+ jobs)")


if __name__ == '__main__':
    main()
