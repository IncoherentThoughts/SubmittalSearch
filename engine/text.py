"""Text normalization and tokenizing shared by the index, the matcher and the synonym tools.

Tokens are lower-case runs of letters / digits:
- a run that contains a digit is a *tag-like* token and stays whole, internal '-', '/', '.' kept
  ("HPC-1" -> "hpc-1", "3/4" -> "3/4", "1.0" -> "1.0"); a letters->digits joint without a separator gets one
  ("HPC1" -> "hpc-1"), so HPC1 and HPC-1 are the same tag;
- a run with no digit is split at '-', '/', '.' ("water-source" -> "water", "source"; "S/S" -> "s", "s").
"""
import re
import unicodedata

_RUN = re.compile(r"[a-z0-9]+(?:[-/.][a-z0-9]+)*")
_HEAD_JOINT = re.compile(r"^([a-z]+)(?=\d)")
_TAG_HEAD = re.compile(r"^([a-z]+)-\d")


def norm(s):
    """lower-case, compatibility-normalized text with collapsed whitespace"""
    s = unicodedata.normalize('NFKC', s or '').replace('�', '°').lower()
    return re.sub(r'\s+', ' ', s).strip()


def canon(tok):
    """canonical form of one token: tag-like tokens get a '-' at the letters->digits joint"""
    if any(c.isdigit() for c in tok):
        return _HEAD_JOINT.sub(r'\1-', tok)
    return tok


def tokens(s):
    """[(token, start, end)] over norm(s); offsets index into norm(s)"""
    out = []
    for m in _RUN.finditer(norm(s)):
        t = m.group(0)
        if any(c.isdigit() for c in t):
            out.append((canon(t), m.start(), m.end()))
        else:
            pos = m.start()
            for part in re.split(r'[-/.]', t):
                if part:
                    out.append((part, pos, pos + len(part)))
                pos += len(part) + 1
    return out


def words(s):
    return [t for t, _, _ in tokens(s)]


def is_tag(tok):
    return any(c.isdigit() for c in tok)


def tag_head(tok):
    """'hpc' for 'hpc-1' / 'hpc-2a'; '' when the token is not letters-dash-digits"""
    m = _TAG_HEAD.match(tok)
    return m.group(1) if m else ''


def tag_match(q, tok):
    """digit-bearing query word vs token, on tag boundaries: 'hpc-1' matches 'hpc-1' and 'hpc-1/2', not 'hpc-10'"""
    if tok == q:
        return True
    return tok.startswith(q) and not tok[len(q)].isalnum()


def osa1(a, b):
    """True when a and b are exactly one edit apart (insert, delete, substitute, or swap of two neighbours)"""
    if a == b or abs(len(a) - len(b)) > 1:
        return False
    if len(a) == len(b):
        diff = [i for i in range(len(a)) if a[i] != b[i]]
        if len(diff) == 1:
            return True
        return len(diff) == 2 and diff[1] == diff[0] + 1 and a[diff[0]] == b[diff[1]] and a[diff[1]] == b[diff[0]]
    if len(a) > len(b):
        a, b = b, a
    i = 0
    while i < len(a) and a[i] == b[i]:
        i += 1
    return a[i:] == b[i + 1:]


def deletes(w):
    """w with each single letter removed (the symmetric-delete neighbourhood used for typo lookup)"""
    return {w[:i] + w[i + 1:] for i in range(len(w))}
