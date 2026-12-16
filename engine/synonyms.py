"""The synonym list the search uses: groups of equivalent forms ("HPC" = "heat pump chiller").

File: <library>/synonyms/synonyms.json  {"groups": [{"forms": [...], "source": "...", "approved": true}, ...]}
Only approved groups are used. A query part expands by replacing any run of its words that equals one form with each
other form of the same group (up to two replacements, at most 16 variants), so "HPC valve" also searches
"heat pump chiller valve".
"""
import json
import os

from engine import text as T

MAX_VARIANTS = 16


class Synonyms:
    def __init__(self, groups):
        self.groups = []
        for g in groups:
            forms = [tuple(T.words(f)) for f in (g.get('forms', g) if isinstance(g, dict) else g)]
            forms = [f for f in dict.fromkeys(forms) if f]
            if len(forms) > 1 and (not isinstance(g, dict) or g.get('approved', True)):
                self.groups.append(forms)

    @classmethod
    def load(cls, library):
        p = os.path.join(library, 'synonyms', 'synonyms.json')
        if not os.path.exists(p):
            return cls([])
        with open(p, encoding='utf-8') as f:
            return cls(json.load(f).get('groups', []))

    def _once(self, words):
        out = []
        for forms in self.groups:
            for f in forms:
                n = len(f)
                for i in range(len(words) - n + 1):
                    if tuple(words[i:i + n]) == f:
                        for g in forms:
                            if g != f:
                                out.append(list(words[:i]) + list(g) + list(words[i + n:]))
        return out

    def expand(self, words):
        """[word list]: the original first, then each synonym variant"""
        seen = {tuple(words)}
        out = [list(words)]
        frontier = [list(words)]
        for _ in range(2):
            nxt = []
            for w in frontier:
                for v in self._once(w):
                    if tuple(v) not in seen and len(out) < MAX_VARIANTS:
                        seen.add(tuple(v))
                        out.append(v)
                        nxt.append(v)
            frontier = nxt
        return out
