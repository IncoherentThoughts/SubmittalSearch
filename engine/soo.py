"""Sequence-of-operation (SOO) text: which shapes are SOO prose, so search can leave them out by default.

SOO text is long prose that names nearly every point and device of a system, so it turns up for almost any search
and is rarely the hit wanted. It sits mostly on SOO sheets ("AHU Sequence of Operation", "Sequence/Pull Sheet"),
sometimes as a text block on a controller, VFD or device-layout sheet. The index marks such shapes (build_index.py);
the engine skips them unless a search asks for SOO text (the SOO filter).

Rules, per shape:
  - on a sheet whose name says "sequence" (also misspelt "sequene"): a shape of 8+ words is SOO
  - anywhere: a shape that says "sequence of operation" and has 8+ words is SOO
  - anywhere else: 100+ characters with at least 2 distinct SOO cues (below) is SOO. Notes, cautions, wire specs and
    riser notes carry none or one, so they stay searchable.
"""
import re

SHEET = re.compile(r'sequen', re.I)
NAMED = re.compile(r'sequence\s+of\s+operation', re.I)
MIN_WORDS = 8
MIN_CHARS = 100
MIN_CUES = 2

# Phrases typical of control sequences. Each counts once per shape, however often it occurs.
CUES = [re.compile(p, re.I) for p in (
    r'\bshall\b',
    r'\brun conditions?\b',
    r'\(adj\.?\)',
    r'\balarms? (?:will|shall) be (?:provided|generated)',
    r'\bcommanded (?:on|off|open|closed)\b',
    r'\bset ?points?\b',
    r'\b(?:will|shall) (?:modulate|maintain|monitor|stage|start|stop|run|enable|open|close|index|reset)\b',
    r'\b(?:controller|bas|bms|ddc|unit|system) (?:will|shall)\b',
    r'\b(?:occupied|unoccupied) mode\b',
    r'\bupon (?:a )?(?:rise|fall|drop|loss)\b',
    r'\bon (?:rising|falling)\b',
    r'\bin the event\b',
    r'\bwhenever\b',
)]


def cues(text):
    """number of distinct SOO cues in text"""
    return sum(1 for c in CUES if c.search(text))


def is_soo(text, sheet_name=''):
    """True when this shape's text is sequence-of-operation prose"""
    words = len(text.split())
    if words < MIN_WORDS:
        return False
    if SHEET.search(sheet_name or '') or NAMED.search(text):
        return True
    return len(text) >= MIN_CHARS and cues(text) >= MIN_CUES
