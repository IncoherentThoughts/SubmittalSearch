"""The Submittals section's routes (DESIGN.md › Estimating › Sections): the finder page (Shapes, Parts, Field examples),
the Jobs page and their APIs. Mounted by server.py, which keeps only the routes both sections share.

Pages and files
  /, /index.html         ui/index.html (Shapes, Parts and Field examples tabs: the finder page)
  /finder/<file>         ui/finder/ (the finder page's scripts and styles, one set per tab)
  /fx/, /fx/index.html   redirect to /#fx (Field examples was its own page)
  /fx/<file>             <data_dir>/fx/...          (data.json, svg/<key>.svg)
  /data/shapes.js        <data_dir>/shapefinder/data.js
  /data/site.js          <data_dir>/shapefinder/site.js
  /data/attached.json    <data_dir>/parts/attached.json (shapes parts are attached to in past jobs: engine/build_attached.py)
  /<name>-scene.html     <data_dir>/shapefinder/<name>-scene.html
  /jobs/                 ui/jobs/ (Jobs tab: job list, TOC, sheet viewer)
  /jobs-data/...         the job library's sheet files, read-only: see jobsapi.py
APIs
  /api/jobs...           the job library, read-only: see jobsapi.py
  /api/jobs.js           the job list as a script (window.JOBS_PRELOAD), so the Jobs page's first frame has it
  /api/mates/<job id>    cable mates for jump to mate (matesapi.py)
  /api/home-stats        the Jobs home panel's numbers (homeapi.py)
  /api/search            GET ?q=&scope=&job=&section=&sheet=&together=&limit=  (engine/search_api.py)
  /api/synonyms          GET the review queue; PUT {id, action: approve|meaning|unknown|pending, meaning} (engine/synreview.py)
  /api/tags              GET: [{k, t:[...]}];  PUT {k, t:[...]}: set one entry (empty t deletes it)
  /api/refresh           GET progress; POST [?dry_run=1] start a refresh (refreshapi.py, pipeline/refresh.py)
  /api/copy-shapes       POST {sheet, shapes:[ids]}: put those shapes on the clipboard for Visio (copyapi.py)

Each hook takes the request handler `h` (server.Handler: send_json, send_file, send_error, redirect, headers, rfile) and
returns True when the path is this section's; file() returns a local path or None.
"""
import json, os, threading
from urllib.parse import parse_qs

from engine import search_api, synreview
from web import UI, inside, log
from . import copyapi, homeapi, jobsapi, matesapi, refreshapi

FX_PAGE = ('/fx', '/fx/', '/fx/index.html')     # the old Field examples page: now the finder's #fx tab

JOBS = None           # jobsapi.Jobs, set by mount()
MATES = None          # matesapi.Mates
REFRESH = None        # refreshapi.Refresh
COPIER = None         # copyapi.Copier
TAGS_LOCK = threading.Lock()


def mount(cfg, config_path):
    """Build the section's state from the server's config (called once, at start)."""
    global JOBS, MATES, REFRESH, COPIER
    JOBS = jobsapi.Jobs(cfg['data_dir'], cfg.get('source_root', ''))
    MATES = matesapi.Mates(cfg['data_dir'])
    REFRESH = refreshapi.Refresh(cfg['python'], config_path)
    COPIER = copyapi.Copier(cfg['data_dir'], (cfg.get('engine') or {}).get('sd_history') or
                            (cfg.get('pipeline') or {}).get('sd_history', ''))
    search_api.warm(cfg['data_dir'])


# ---- files ----
def file(cfg, path):
    d = cfg['data_dir']
    sf = os.path.join(d, 'shapefinder')
    if path in ('/', '/index.html'):
        return os.path.join(UI, 'index.html')
    if path.startswith('/finder/'):
        return inside(os.path.join(UI, 'finder'), path[8:])
    if path.startswith('/fx/'):
        return inside(os.path.join(d, 'fx'), path[4:])
    if path == '/data/shapes.js':
        return os.path.join(sf, 'data.js')
    if path == '/data/site.js':
        return os.path.join(sf, 'site.js')
    if path.endswith('-scene.html') and path.count('/') == 1:
        return inside(sf, path[1:])
    if path in ('/jobs', '/jobs/'):
        return os.path.join(UI, 'jobs', 'index.html')
    if path.startswith('/jobs/'):
        return inside(os.path.join(UI, 'jobs'), path[6:])
    if path.startswith('/jobs-data/'):
        return JOBS.data_file(path[11:]) if JOBS else None
    if path == '/data/attached.json':              # shapes parts are attached to in past jobs (engine/build_attached.py)
        return os.path.join(d, 'parts', 'attached.json')
    return None


# ---- GET ----
def get(h, cfg, path, query, head):
    if path == '/api/search':
        return h.send_json(*search_api.handle(cfg['data_dir'], query)) or True
    if path == '/api/home-stats':
        return h.send_json(homeapi.stats(cfg['data_dir'])) or True
    if path == '/api/refresh':
        return h.send_json(REFRESH.status()) or True
    if path == '/api/synonyms':
        return h.send_json(synreview.state(cfg['data_dir'])) or True
    if path == '/api/tags':
        with TAGS_LOCK:
            return h.send_json(read_tags(cfg)) or True
    if path.startswith('/api/mates/'):
        r = MATES.job(path[len('/api/mates/'):])
        return (h.send_json(r) if r is not None else h.send_error(404)) or True
    if path.startswith('/api/jobs'):
        return jobs_api(h, path, parse_qs(query), head) or True
    if path in FX_PAGE:                            # Field examples is a tab on the finder page now
        return h.redirect('/#fx') or True
    return False


def jobs_api(h, path, q, head):
    if path == '/api/jobs':
        return h.send_file(JOBS.index_path(), head)
    if path == '/api/jobs.js':                     # the same list as a script: the Jobs page paints its first frame with it
        b = b'window.JOBS_PRELOAD=' + json.dumps(JOBS.index(), ensure_ascii=False).encode('utf-8') + b';\n'
        h.send_response(200)
        h.send_header('Content-Type', 'text/javascript; charset=utf-8')
        h.send_header('Content-Length', str(len(b)))
        h.send_header('Cache-Control', 'no-store')
        h.end_headers()
        return None if head else h.wfile.write(b)
    if path.startswith('/api/jobs/') and path.endswith('/shapes'):
        r = JOBS.shapes(path[len('/api/jobs/'):-len('/shapes')])
        return h.send_json(r) if r is not None else h.send_error(404)
    if path == '/api/jobs/placed':
        return h.send_json(JOBS.placed((q.get('m') or [''])[0]))
    if path == '/api/jobs/fx':
        r = JOBS.fx_example((q.get('m') or [''])[0], (q.get('ex') or ['0'])[0])
    else:
        r = JOBS.manifest(path[len('/api/jobs/'):]) if path.startswith('/api/jobs/') else None
    return h.send_json(r) if r is not None else h.send_error(404)


# ---- POST ----
def post(h, cfg, path, query):
    if path == '/api/copy-shapes':
        return copy_shapes(h) or True
    if path == '/api/refresh':
        dry = (parse_qs(query).get('dry_run') or ['0'])[0] in ('1', 'true')
        return h.send_json(*REFRESH.start(dry)) or True
    return False


def copy_shapes(h):
    if not (h.headers.get('Content-Type') or '').startswith('application/json'):
        return h.send_json({'ok': False, 'error': 'bad-request'}, 415)
    n = int(h.headers.get('Content-Length') or 0)
    if n <= 0 or n > 64 * 1024:
        return h.send_json({'ok': False, 'error': 'bad-request'}, 413 if n else 400)
    try:
        body = json.loads(h.rfile.read(n))
    except (ValueError, UnicodeDecodeError):
        return h.send_json({'ok': False, 'error': 'bad-request'}, 400)
    try:
        r, code = COPIER.copy(body if isinstance(body, dict) else {})
    except Exception as e:                       # a drawing the builder can't read: say so, keep serving
        log(f'copy-shapes failed: {e!r}')
        r, code = {'ok': False, 'error': 'build-failed'}, 500
    return h.send_json(r, code)


# ---- PUT ----
def put(h, cfg, path):
    if path not in ('/api/tags', '/api/synonyms'):
        return False
    put_json(h, cfg, path)
    return True


def delete(h, cfg, path):
    return False                                   # nothing in Submittals is deleted over HTTP


def put_json(h, cfg, path):
    if not (h.headers.get('Content-Type') or '').startswith('application/json'):
        return h.send_error(415)
    n = int(h.headers.get('Content-Length') or 0)
    if n <= 0 or n > 64 * 1024:
        return h.send_error(413 if n else 400)
    if path == '/api/synonyms':
        try:
            body = json.loads(h.rfile.read(n))
            cid, act, mean = body['id'], body['action'], body.get('meaning', '')
            if not isinstance(cid, str) or not isinstance(act, str) or not isinstance(mean, str):
                raise ValueError
        except (ValueError, KeyError, TypeError, json.JSONDecodeError):
            return h.send_error(400)
        c, err = synreview.decide(cfg['data_dir'], cid, act, mean)
        return h.send_json({'ok': True, 'card': c} if c else {'ok': False, 'error': err}, 200 if c else 400)
    try:
        body = json.loads(h.rfile.read(n))
        k, t = body['k'], body['t']
        if not isinstance(k, str) or not 0 < len(k) <= 300 or not isinstance(t, list):
            raise ValueError
        t = [x.strip()[:60] for x in t if isinstance(x, str) and x.strip()][:40]
    except (ValueError, KeyError, TypeError, json.JSONDecodeError):
        return h.send_error(400)
    with TAGS_LOCK:
        entries = [e for e in read_tags(cfg) if e['k'] != k]
        if t:
            entries.append({'k': k, 't': t})
        write_tags(cfg, entries)
    return h.send_json({'ok': True})


# ---- tags (<data_dir>/tags.json) ----
def tags_path(cfg):
    return os.path.join(cfg['data_dir'], 'tags.json')


def read_tags(cfg):
    try:
        with open(tags_path(cfg), encoding='utf-8') as f:
            d = json.load(f)
        return [e for e in d if isinstance(e, dict) and isinstance(e.get('k'), str) and isinstance(e.get('t'), list)]
    except FileNotFoundError:
        return []


def write_tags(cfg, entries):
    p = tags_path(cfg)
    tmp = p + '.tmp'
    with open(tmp, 'w', encoding='utf-8', newline='\n') as f:
        json.dump(sorted(entries, key=lambda e: e['k']), f, ensure_ascii=False, indent=1)
    os.replace(tmp, p)
