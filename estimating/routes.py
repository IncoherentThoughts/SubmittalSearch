"""The Estimating section's routes (DESIGN.md › Estimating › Sections). Mounted by server.py beside Submittals; the two
sections never import each other's code.

Pages and files
  /estimating, /estimating/   redirect to /estimating/estimates/ (the section's one tab)
  /estimating/<tab>/          ui/estimating/<tab>/index.html
  /estimating/<file>          ui/estimating/... (each tab's scripts and styles)
APIs (JSON; writes are same-origin only, as everywhere: server.py checks Host and Origin first)
  GET    /api/estimating/status           {"section": "estimating"}; makes <data_dir>/estimating/ on first use
  GET    /api/estimating/library          the job library for the job pickers: [{id, number, name, first_issued}]
  GET    /api/estimating/estimates        the home list: [{key, job, name, number, estimator, newest, docs, rows, checked}]
  GET    /api/estimating/stats            the home's landing numbers (estimating/stats.py): jobs, documents, points…
  POST   /api/estimating/estimates/preview  multipart `file`: what the drop zone's row prefills (nothing is stored)
  POST   /api/estimating/estimates        multipart `file` + optional `job`, `type`, `of`, `estimator`: add one (201);
                                          a revision's answer has `carry`, its carry-over report (#103)
  GET    /api/estimating/estimates/<id>   {summary, state, parsed, progress, shared, diff}: state's checks, overrides,
                                          comments and recheck are the chain's (shared: the id holding them); diff is
                                          its differences from the job's Base (estimating/revisions.py, #103)
  PUT    /api/estimating/estimates/<id>   JSON {job?, type?, of?, estimator?}
  GET    /api/estimating/jobs/<job>       the Submittals Jobs panel's Estimator row (E17): <job> is a library id or a
                                          job number -> {job, estimator, estimate, label, href} (href: the Base in the
                                          viewer); 404 when the job has no estimate, 400 a bad <job>, 409 a shared number
  PUT    /api/estimating/estimates/<id>/checks  JSON {checks: {row id: true | false}}: check / uncheck rows (the
                                          viewer's checklist; a revision's go to its chain's) -> {id, checks, recheck,
                                          progress}
  PUT    /api/estimating/estimates/<id>/progress  JSON {done: true | false}: the home list's Mark completed / Reset
                                          for the whole job of <id> (every document; <id> alone when it has no job):
                                          every row checked (100%) or none (0%) -> {ok, docs: [{id, checked, rows}]}
  POST   /api/estimating/estimates/<id>/open  open the estimate's workbook in the OS default app (Excel): a read-only
                                          copy of the uploaded file (Store.open_copy); nothing from the client names a
                                          path -> {ok, file}; 404 no-file when the workbook is missing
  DELETE /api/estimating/estimates/<id>   move it to <data_dir>/estimating/trash/
  GET    /api/estimating/parts/search?q=  the part picker (#104): catalog search, standard parts first
  POST   /api/estimating/parts/links      JSON {names, notes}: which device names and note part numbers link to a part
  GET    /api/estimating/aliases          the name -> part map (<data_dir>/estimating/aliases.json)
  PUT    /api/estimating/aliases          JSON: pick a part for a name, use it as typed, or clear it
  (catalog links: estimating/catalog.py)
  PUT    /api/estimating/estimates/<id>/overrides  JSON {target, set | revert | removed}: override, revert, remove
  POST   /api/estimating/estimates/<id>/overrides  JSON {block, kind?, set?, after? | before?}: add a row (201),
                                          at the end of its list or right after / before a row (Insert row above / below)
  POST   /api/estimating/estimates/<id>/comments   JSON {target, text, source?, date?}: add a comment (201)
  PUT    /api/estimating/estimates/<id>/comments/<cid>  JSON {text?, source?, date?}
  DELETE /api/estimating/estimates/<id>/comments/<cid>
                                          each -> {id, overrides, comments, checks, progress} (+ row / comment);
                                          the bodies and rules: estimating/overrides.py (#102)
  /api/estimating/...                     anything else: 404
Storage and rules: estimating/estimates.py. Errors are {ok: false, error: code, message} with a 4xx status.

Hooks as in submittals/routes.py: get / post / put / delete take the request handler and return True when the path is
this section's; file() returns a local path or None.
"""
import json, os

from web import UI, inside
from . import catalog, estimates, overrides, stats

HOME = '/estimating/estimates/'
API = '/api/estimating/'
EST = API + 'estimates'
STORES = {}           # data_dir -> estimates.Store
LINKS = {}            # data_dir -> catalog.Links
PARTS, ALIASES = API + 'parts/', API + 'aliases'
OPEN = getattr(os, 'startfile', None)    # how a file is opened in its default app; tests replace it


def mount(cfg, config_path):
    """Nothing to build yet; <data_dir>/estimating/ is made on first use (store())."""


def store(cfg):
    """<data_dir>/estimating/, made the first time the section needs it."""
    d = os.path.join(cfg['data_dir'], 'estimating')
    os.makedirs(d, exist_ok=True)
    return d


def estimates_store(cfg):
    s = STORES.get(cfg['data_dir'])
    if s is None:
        s = STORES[cfg['data_dir']] = estimates.Store(cfg['data_dir'])
    return s


def links(cfg):
    k = (cfg['data_dir'], cfg['parts_tool'])
    if k not in LINKS:
        LINKS[k] = catalog.Links(os.path.join(cfg['parts_tool'], 'data', 'catalog.json'), cfg['data_dir'])
    return LINKS[k]


def file(cfg, path):
    if not path.startswith('/estimating/'):
        return None
    rel = path[len('/estimating/'):]
    if rel.endswith('/'):                         # a tab's page
        rel += 'index.html'
    return inside(os.path.join(UI, 'estimating'), rel)


def _one_id(path):
    """The <id> of /api/estimating/estimates/<id>, else None (the id itself is checked by the store)."""
    if path.startswith(EST + '/'):
        rest = path[len(EST) + 1:]
        if rest and '/' not in rest:
            return rest
    return None


def _sub_id(path, sub):
    """The <id> of /api/estimating/estimates/<id>/<sub>, else None."""
    tail = '/' + sub
    if path.startswith(EST + '/') and path.endswith(tail):
        return _one_id(path[:-len(tail)])
    return None


def _notes(h, cfg, method, path):
    """Overrides and comments (#102): True when path is one of their routes (answered here)."""
    eid, cid = _sub_id(path, 'overrides'), None
    if eid is None:
        eid = _sub_id(path, 'comments')
        if eid is None and path.startswith(EST + '/') and '/comments/' in path:
            head, cid = path.rsplit('/comments/', 1)
            eid = _one_id(head) if cid and '/' not in cid else None
        if eid is None or (cid is None) != (method == 'POST'):
            return False
        run = lambda p, st, b: overrides.handle_comments(p, st, method, cid, b)
    elif method in ('PUT', 'POST'):
        run = lambda p, st, b: overrides.handle_overrides(p, st, method, b)
    else:
        return False
    try:
        body = _json(h) if method != 'DELETE' else None
        out = estimates_store(cfg).change(eid, lambda p, st: run(p, st, body))
        h.send_json(out, 201 if method == 'POST' else 200)
    except estimates.Refused as e:
        _refused(h, e)
    return True


def _json(h):
    if not (h.headers.get('Content-Type') or '').startswith('application/json'):
        raise estimates.Refused(415, 'not-json', 'Send JSON.')
    try:
        return json.loads(_body(h, 256 * 1024))
    except (ValueError, UnicodeDecodeError):
        raise estimates.Refused(400, 'bad-request', 'Not JSON.') from None


def _refused(h, e):
    return h.send_json({'ok': False, 'error': e.code, 'message': e.msg}, e.status)


def _body(h, limit):
    n = int(h.headers.get('Content-Length') or 0)
    if n <= 0:
        raise estimates.Refused(400, 'bad-request', 'Nothing was sent.')
    if n > limit:
        raise estimates.Refused(413, 'too-large', 'The file is over %d MB.' % (estimates.MAX_BYTES // (1024 * 1024)))
    return h.rfile.read(n)


def get(h, cfg, path, query, head):
    if path in ('/estimating', '/estimating/'):
        return h.redirect(HOME) or True
    if not (path == API.rstrip('/') or path.startswith(API)):
        return False
    store(cfg)
    s = estimates_store(cfg)
    try:
        if path == API + 'status':
            return h.send_json({'section': 'estimating'}) or True
        if path == API + 'library':
            return h.send_json(s.library.jobs()) or True
        if path == EST:
            return h.send_json(s.home()) or True
        if path == API + 'stats':
            return h.send_json(stats.stats(s)) or True
        if path == PARTS + 'search':
            return h.send_json(links(cfg).search(catalog.search_query(query))) or True
        if path == ALIASES:
            return h.send_json({'names': links(cfg).aliases()}) or True
        eid = _one_id(path)
        if eid is not None:
            return h.send_json(s.one(eid)) or True
        if path.startswith(API + 'jobs/'):
            return h.send_json(s.for_job(path[len(API + 'jobs/'):])) or True
    except estimates.Refused as e:
        return _refused(h, e) or True
    return h.send_error(404) or True


def post(h, cfg, path, query):
    if not path.startswith(API):
        return False
    store(cfg)
    if _notes(h, cfg, 'POST', path):
        return True
    if path == PARTS + 'links':
        try:
            return h.send_json(links(cfg).links(*catalog.links_body(_json(h)))) or True
        except estimates.Refused as e:
            return _refused(h, e) or True
    eid = _sub_id(path, 'open')
    if eid is not None:
        try:
            f = estimates_store(cfg).open_copy(eid)
            if OPEN is None:
                raise estimates.Refused(501, 'no-open', 'Opening files is only supported on Windows.')
            try:
                OPEN(f)
            except OSError:
                raise estimates.Refused(500, 'open-failed', 'Windows could not open the workbook.') from None
            return h.send_json({'ok': True, 'file': os.path.basename(f)}) or True
        except estimates.Refused as e:
            return _refused(h, e) or True
    if path not in (EST, EST + '/preview'):
        return h.send_error(404) or True
    s = estimates_store(cfg)
    try:
        fields, files = estimates.parse_multipart(h.headers.get('Content-Type'), _body(h, estimates.MAX_BYTES + 64 * 1024))
        up = [f for f in files if f[0] == 'file']
        if len(up) != 1:
            raise estimates.Refused(400, 'no-file', 'Send one file in the `file` field.')
        _, name, data = up[0]
        if path == EST + '/preview':
            return h.send_json(s.preview(name, data)) or True
        out = s.add(name, data, job_id=fields.get('job') or None, typ=fields.get('type') or None,
                    of=fields.get('of') or None, estimator=fields.get('estimator'))
        return h.send_json(out, 201) or True
    except estimates.Refused as e:
        return _refused(h, e) or True


def put(h, cfg, path):
    if not path.startswith(API):
        return False
    store(cfg)
    if _notes(h, cfg, 'PUT', path):
        return True
    if path == ALIASES:
        try:
            return h.send_json(links(cfg).set_alias(_json(h))) or True
        except estimates.Refused as e:
            return _refused(h, e) or True
    eid, checks, done = _one_id(path), _sub_id(path, 'checks'), _sub_id(path, 'progress')
    if eid is None and checks is None and done is None:
        return h.send_error(404) or True
    try:
        body = _json(h)
        if checks is not None:
            return h.send_json(estimates_store(cfg).check(checks, body)) or True
        if done is not None:
            return h.send_json(estimates_store(cfg).complete(done, body)) or True
        return h.send_json(estimates_store(cfg).update(eid, body)) or True
    except estimates.Refused as e:
        return _refused(h, e) or True


def delete(h, cfg, path):
    if not path.startswith(API):
        return False
    store(cfg)
    if _notes(h, cfg, 'DELETE', path):
        return True
    eid = _one_id(path)
    if eid is None:
        return h.send_error(404) or True
    try:
        return h.send_json(estimates_store(cfg).delete(eid)) or True
    except estimates.Refused as e:
        return _refused(h, e) or True
