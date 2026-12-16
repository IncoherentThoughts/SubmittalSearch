"""Synonym review (DESIGN.md › Synonym sources and review): the cards of candidates.json, one decision at a time.

A card is one (acronym, proposed meaning), or an acronym with no guess. Decisions:
  approve          the guess is right
  meaning <text>   it means <text> instead (the guess, if any, is rejected); several meanings per acronym are fine
  unknown          "I don't know": kept out of search, comes back at the end of the queue
  pending          undo (Back, then a different answer goes through this too)
After each decision the "review" groups of synonyms.json are rebuilt from every card's decision, so any answer can be
changed later; glossary and hand-made groups are never touched. search_api reloads synonyms.json by its mtime.

Card order: pending first, the acronyms that show up in the most jobs first; then the "I don't know" pile.
"""
import json
import os
import re
import threading

LOCK = threading.Lock()
ACTIONS = ('approve', 'meaning', 'unknown', 'pending')


def _paths(library):
    d = os.path.join(library, 'synonyms')
    return os.path.join(d, 'candidates.json'), os.path.join(d, 'synonyms.json')


def _read(p, default):
    if not os.path.exists(p):
        return default
    with open(p, encoding='utf-8') as f:
        return json.load(f)


def _write(p, obj):
    tmp = p + '.tmp'
    with open(tmp, 'w', encoding='utf-8', newline='\n') as f:
        json.dump(obj, f, ensure_ascii=False, indent=1)
    os.replace(tmp, p)


def order(cards):
    """the queue: pending by how many jobs show the acronym, then the "I don't know" pile"""
    pend = [c for c in cards if c.get('status', 'pending') == 'pending']
    unk = [c for c in cards if c.get('status') == 'unknown']
    key = lambda c: (-c.get('seen', 0), c['acr'], -c.get('n', 0), c.get('guess', ''))  # noqa: E731
    return sorted(pend, key=key) + sorted(unk, key=key)


def groups_from(cards):
    """approved meanings -> synonym groups [{forms:[ACR, meaning], source:'review', approved:true}]"""
    out, seen = [], set()
    for c in cards:
        if c.get('status') != 'approved':
            continue
        m = (c.get('meaning') or c.get('guess') or '').strip()
        if not m or (c['acr'].lower(), m.lower()) in seen:
            continue
        seen.add((c['acr'].lower(), m.lower()))
        out.append(dict(forms=[c['acr'], m], source='review', approved=True))
    return out


def state(library):
    """-> {cards: [queue], counts: {...}}"""
    cp, _ = _paths(library)
    cards = _read(cp, {}).get('candidates', [])
    if cards and 'id' not in cards[0]:
        cards = []                                  # an old-format file: build_synonyms.py has not been rerun
    st = [c.get('status', 'pending') for c in cards]
    return dict(cards=[_public(c) for c in order(cards)],
                counts=dict(total=len(cards), pending=st.count('pending'), approved=st.count('approved'),
                            unknown=st.count('unknown')))


def card(library, cid):
    cp, _ = _paths(library)
    for c in _read(cp, {}).get('candidates', []):
        if c.get('id') == cid:
            return _public(c)
    return None


def _public(c):
    return {k: c.get(k) for k in ('id', 'acr', 'guess', 'seen', 'kinds', 'jobs', 'docs', 'n', 'examples', 'status',
                                  'meaning')}


def decide(library, cid, action, meaning=''):
    """-> (card, None) or (None, error text)"""
    if action not in ACTIONS:
        return None, f'unknown action {action!r}'
    meaning = re.sub(r'\s+', ' ', meaning or '').strip()
    if action == 'meaning' and not (1 < len(meaning) <= 80):
        return None, 'type the meaning (2 to 80 characters)'
    cp, sp = _paths(library)
    with LOCK:
        doc = _read(cp, None)
        if not doc:
            return None, 'no candidates.json: run engine/build_synonyms.py'
        c = next((x for x in doc.get('candidates', []) if x.get('id') == cid), None)
        if c is None:
            return None, 'card not found'
        if action == 'approve' and not c.get('guess'):
            return None, 'this card has no guess: type the meaning'
        c.pop('meaning', None)
        if action == 'approve':
            c['status'] = 'approved'
        elif action == 'meaning':
            c['status'] = 'approved'
            c['meaning'] = meaning.lower()
            if c['meaning'] == (c.get('guess') or ''):
                c.pop('meaning')
        else:
            c['status'] = action
        _write(cp, doc)
        syn = _read(sp, {'groups': []})
        syn['groups'] = [g for g in syn.get('groups', []) if g.get('source') != 'review'] + \
            groups_from(doc['candidates'])
        _write(sp, syn)
        return _public(c), None
