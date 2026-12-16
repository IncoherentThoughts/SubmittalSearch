"""GET /api/search for server.py: the search engine (engine/search.py) behind one HTTP route.

The engine loads <data_dir>/search/index.json (and synonyms/synonyms.json, if any) once, on first use or from
warm() at server start, and reloads by itself when either file changes (rebuilt index, edited synonym list).

Query string
  q         the query (DESIGN.md › Search; engine/README.md › Query language)
  scope     all (default) | job | section | page; or the engine's string form job:<id>, section:<id>/<file>,
            page:<id>/<sheet key>
  job       job id                        (scope job / section / page)
  section   section file, e.g. 01 - Plant.vsdx   (scope section)
  sheet     sheet key                     (scope page)
  together  job (default) | section | sheet
  limit     most hit items to list (1..5000, default 2000); counts always cover every hit
  soo       1 = also search sequence-of-operation text (engine/soo.py); left out by default

200 -> Engine.search() result: {query, total, truncated, ms, parts, scope, together, effective_together, soo, soo_hits,
       jobs: [{id, name, hits, by_part, best, sections: [{file, label, hits, by_part,
              sheets: [{key, page_id, label, pictures, hits, by_part, items: [{part, kind, el, mid, top, box,
                                                                                snippet, marks}]}]}]}]}
400 -> {"error": ...}  bad query or parameters
503 -> {"error": ...}  no search index yet (run engine/build_index.py)
"""
import os
import threading
from urllib.parse import parse_qs

from engine.search import Engine, QueryError, LEVELS, SCOPE_LEVEL
from engine.synonyms import Synonyms

DEFAULT_LIMIT, MAX_LIMIT, MAX_QUERY = 2000, 5000, 500

_lock = threading.Lock()
_state = {'lib': None, 'stamp': None, 'engine': None}


def _paths(lib):
    return os.path.join(lib, 'search', 'index.json'), os.path.join(lib, 'synonyms', 'synonyms.json')


def _stamp(lib):
    out = []
    for p in _paths(lib):
        try:
            st = os.stat(p)
            out.append((st.st_mtime_ns, st.st_size))
        except OSError:
            out.append(None)
    return tuple(out)


def engine(lib):
    """the Engine for this library, (re)loaded when index.json or synonyms.json changed; None when no index"""
    with _lock:
        stamp = _stamp(lib)
        if stamp[0] is None:
            _state.update(lib=lib, stamp=None, engine=None)
            return None
        if _state['engine'] is None or _state['lib'] != lib or _state['stamp'] != stamp:
            _state.update(lib=lib, stamp=stamp, engine=Engine.load(lib))
        return _state['engine']


def warm(lib):
    """load the index in the background so the first search doesn't wait for it"""
    def run():
        try:
            engine(lib)
        except Exception:          # a broken index surfaces on the first search instead
            pass
    threading.Thread(target=run, daemon=True).start()


def _scope(p):
    s = p.get('scope', 'all')
    if s == 'all' or ':' in s:
        return s
    if s not in SCOPE_LEVEL:
        raise QueryError(f'unknown scope {s!r}')
    return dict(level=s, job=p.get('job'), section=p.get('section'), sheet=p.get('sheet'))


def handle(lib, query_string):
    """-> (json-able object, HTTP status)"""
    p = {k: v[-1] for k, v in parse_qs(query_string or '', keep_blank_values=True).items()}
    q = p.get('q', '').strip()
    if not q:
        return {'error': 'nothing to search for'}, 400
    if len(q) > MAX_QUERY:
        return {'error': 'query too long'}, 400
    together = p.get('together') or 'job'
    if together not in LEVELS:
        return {'error': f'unknown together-in level {together!r}'}, 400
    try:
        limit = int(p.get('limit') or DEFAULT_LIMIT)
    except ValueError:
        return {'error': 'limit must be a number'}, 400
    limit = max(1, min(limit, MAX_LIMIT))
    try:
        e = engine(lib)
    except (OSError, ValueError, KeyError) as ex:
        return {'error': f'search index could not be read: {ex}'}, 503
    if e is None:
        return {'error': 'no search index yet: run engine/build_index.py'}, 503
    try:
        return e.search(q, _scope(p), together, max_items=limit, soo=p.get('soo') in ('1', 'true', 'on')), 200
    except QueryError as ex:
        return {'error': str(ex)}, 400
