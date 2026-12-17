"""SubmittalSearch local server: the UI from this repo, the data from local folders. Python stdlib only.

usage: python -I server.py [--config config.local.json]

Binds 127.0.0.1 only. Paths come from config.local.json (git-ignored; copy config.example.json).
Routes
  /                      ui/index.html (Shapes, Parts and Field examples tabs: the finder page)
  /finder/<file>         ui/finder/ (the finder page's scripts and styles, one set per tab)
  /fx/, /fx/index.html   redirect to /#fx (Field examples was its own page)
  /fx/<file>             <data_dir>/fx/...          (data.json, svg/<key>.svg)
  /data/shapes.js        <data_dir>/shapefinder/data.js
  /data/site.js          <data_dir>/shapefinder/site.js
  /brand/mark.svg        <data_dir>/shapefinder/mark.svg     (header mark, recoloured for dark mode by the shell)
  /brand/favicon.svg     <data_dir>/shapefinder/favicon.svg  (tab icon; follows the system theme)
  /brand/logo.svg        <data_dir>/shapefinder/logo.svg     (company wordmark on the Jobs home panel, recoloured there)
  /favicon.ico           <data_dir>/shapefinder/favicon.ico  (the same mark as an .ico; also the desktop shortcut icon)
  /<name>-scene.html     <data_dir>/shapefinder/<name>-scene.html
  /fonts/<file>          <data_dir>/fonts/...       (fonts.css is empty when absent: the page falls back to system fonts)
  /catalog.json          <parts_tool>/data/catalog.json, served after the parts tool's freshness check has run
  /standard_parts.json   <data_dir>/standard_parts.json (the company standard parts list; 404 when absent: the Parts tab hides its filter)
  /api/health            {"app": "sd-browser"}
  /api/tags              GET: [{k, t:[...]}];  PUT {k, t:[...]}: set one entry (empty t deletes it)
  /jobs/                 ui/jobs/ (Jobs tab: job list, TOC, sheet viewer)
  /shell/<file>          ui/shell/ (the shared shell every tab is built on: look, header, theme, helpers)
  /api/jobs..., /jobs-data/...   the job library, read-only: see jobsapi.py
  /api/jobs.js           the job list as a script (window.JOBS_PRELOAD), so the Jobs page's first frame has it
  /api/mates/<job id>    cable mates for jump to mate (matesapi.py)
  /api/home-stats        the Jobs home panel's numbers (homeapi.py)
  /api/parts/search      GET ?q=: the Parts tab's search, ranked record numbers (engine/parts_search.py)
  /api/search            GET ?q=&scope=&job=&section=&sheet=&together=&limit=  (engine/search_api.py)
  /api/synonyms          GET the review queue; PUT {id, action: approve|meaning|unknown|pending, meaning} (engine/synreview.py)
  /api/refresh           GET progress; POST [?dry_run=1] start a refresh (refreshapi.py, pipeline/refresh.py)
  /api/copy-shapes       POST {sheet, shapes:[ids]}: put those shapes on the clipboard for Visio (copyapi.py)
"""
import email.utils, json, mimetypes, os, socket, subprocess, sys, threading, time
from http.server import ThreadingHTTPServer, BaseHTTPRequestHandler
from urllib.parse import urlsplit, unquote, parse_qs

HERE = os.path.dirname(os.path.abspath(__file__))
UI = os.path.join(HERE, 'ui')
FX_PAGE = ('/fx', '/fx/', '/fx/index.html')     # the old Field examples page: now the finder's #fx tab
sys.path.insert(0, HERE)                          # -I leaves the script's folder off sys.path
import copyapi  # noqa: E402
import homeapi  # noqa: E402
import jobsapi  # noqa: E402
import matesapi  # noqa: E402
import refreshapi  # noqa: E402
from engine import parts_search, search_api, synreview  # noqa: E402
mimetypes.add_type('text/javascript', '.js')
mimetypes.add_type('image/svg+xml', '.svg')
mimetypes.add_type('image/webp', '.webp')
mimetypes.add_type('image/x-icon', '.ico')
mimetypes.add_type('font/woff2', '.woff2')
mimetypes.add_type('font/ttf', '.ttf')


def load_config(path):
    with open(path, encoding='utf-8') as f:
        c = json.load(f)
    for k in ('data_dir', 'parts_tool'):
        if not c.get(k):
            sys.exit(f'config: "{k}" is required ({path})')
        c[k] = os.path.abspath(os.path.expandvars(os.path.expanduser(c[k])))
    c['port'] = int(c.get('port', 8790))
    c['python'] = c.get('python') or sys.executable
    return c


CFG = None
JOBS = None           # jobsapi.Jobs, set in main()
MATES = None          # matesapi.Mates, set in main()
REFRESH = None        # refreshapi.Refresh, set in main()
COPIER = None         # copyapi.Copier, set in main()
TAGS_LOCK = threading.Lock()
PARTS_READY = threading.Event()
PARTS_NOTE = {'status': 'pending'}


def log(msg):
    line = time.strftime('%Y-%m-%d %H:%M:%S ') + msg
    try:
        print(line, flush=True)
    except Exception:          # pythonw has no console
        pass
    try:
        with open(os.path.join(HERE, 'server.log'), 'a', encoding='utf-8') as f:
            f.write(line + '\n')
    except OSError:
        pass


def parts_check():
    """Run the parts tool's freshness check once; /catalog.json waits for it (it may rebuild the catalog)."""
    tool = CFG['parts_tool']
    try:
        r = subprocess.run([CFG['python'], '-I', 'catalog.py', 'check'], cwd=tool, capture_output=True, text=True,
                           encoding='utf-8', errors='replace', timeout=180,
                           creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0))
        out = (r.stdout + r.stderr).strip()
        PARTS_NOTE.update(status='ok' if r.returncode == 0 else f'exit {r.returncode}', output=out[-2000:])
        log('parts check: ' + (out.splitlines()[-1] if out else f'exit {r.returncode}'))
    except Exception as e:                       # the catalog still serves; the page shows its own meta stamp
        PARTS_NOTE.update(status='error', output=str(e))
        log(f'parts check failed: {e}')
    finally:
        PARTS_READY.set()


def tags_path():
    return os.path.join(CFG['data_dir'], 'tags.json')


def read_tags():
    try:
        with open(tags_path(), encoding='utf-8') as f:
            d = json.load(f)
        return [e for e in d if isinstance(e, dict) and isinstance(e.get('k'), str) and isinstance(e.get('t'), list)]
    except FileNotFoundError:
        return []


def write_tags(entries):
    p = tags_path()
    tmp = p + '.tmp'
    with open(tmp, 'w', encoding='utf-8', newline='\n') as f:
        json.dump(sorted(entries, key=lambda e: e['k']), f, ensure_ascii=False, indent=1)
    os.replace(tmp, p)


def inside(base, rel):
    """base/rel if it stays inside base, else None (no traversal, no absolute paths, no drive letters)."""
    rel = rel.replace('\\', '/')
    if not rel or rel.startswith('/') or ':' in rel or any(part in ('', '.', '..') for part in rel.split('/')):
        return None
    full = os.path.realpath(os.path.join(base, *rel.split('/')))
    root = os.path.realpath(base)
    return full if full == root or full.startswith(root + os.sep) else None


class Handler(BaseHTTPRequestHandler):
    server_version = 'sd-browser'

    def log_message(self, fmt, *args):
        if args and str(args[1])[:1] in '45':     # only errors
            log('%s %s' % (self.address_string(), fmt % args))

    # ---- guards: only this machine, only this origin (blocks DNS rebinding and cross-site writes) ----
    def host_ok(self):
        p = CFG['port']
        return (self.headers.get('Host') or '') in (f'localhost:{p}', f'127.0.0.1:{p}')

    def origin_ok(self):
        o = self.headers.get('Origin')
        p = CFG['port']
        return o is None or o in (f'http://localhost:{p}', f'http://127.0.0.1:{p}')

    def send_json(self, obj, code=200):
        b = json.dumps(obj, ensure_ascii=False).encode('utf-8')
        self.send_response(code)
        self.send_header('Content-Type', 'application/json; charset=utf-8')
        self.send_header('Content-Length', str(len(b)))
        self.send_header('Cache-Control', 'no-store')
        self.end_headers()
        self.wfile.write(b)

    def send_file(self, path, head=False):
        if not path or not os.path.isfile(path):
            return self.send_error(404)
        st = os.stat(path)
        lm = email.utils.formatdate(st.st_mtime, usegmt=True)
        ims = self.headers.get('If-Modified-Since')
        if ims:
            try:
                if int(st.st_mtime) <= email.utils.parsedate_to_datetime(ims).timestamp():
                    self.send_response(304)
                    self.end_headers()
                    return
            except (TypeError, ValueError):
                pass
        ctype = mimetypes.guess_type(path)[0] or 'application/octet-stream'
        if ctype.startswith('text/') or ctype in ('application/json', 'image/svg+xml'):
            ctype += '; charset=utf-8'
        self.send_response(200)
        self.send_header('Content-Type', ctype)
        self.send_header('Content-Length', str(st.st_size))
        self.send_header('Last-Modified', lm)
        self.send_header('Cache-Control', 'no-cache')        # revalidate: data changes on refresh
        self.end_headers()
        if not head:
            with open(path, 'rb') as f:
                while chunk := f.read(1 << 20):
                    self.wfile.write(chunk)

    def route(self, path):
        d = CFG['data_dir']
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
        if path in ('/brand/mark.svg', '/brand/favicon.svg', '/brand/logo.svg'):
            return os.path.join(sf, path[7:])
        if path == '/favicon.ico':
            return os.path.join(sf, 'favicon.ico')
        if path.endswith('-scene.html') and path.count('/') == 1:
            return inside(sf, path[1:])
        if path in ('/jobs', '/jobs/'):
            return os.path.join(UI, 'jobs', 'index.html')
        if path.startswith('/jobs/'):
            return inside(os.path.join(UI, 'jobs'), path[6:])
        if path.startswith('/shell/'):
            return inside(os.path.join(UI, 'shell'), path[7:])
        if path.startswith('/jobs-data/'):
            return JOBS.data_file(path[11:])
        if path.startswith('/fonts/'):
            return inside(os.path.join(d, 'fonts'), path[7:])
        if path == '/standard_parts.json':
            return os.path.join(d, 'standard_parts.json')
        if path == '/data/attached.json':              # shapes parts are attached to in past jobs (engine/build_attached.py)
            return os.path.join(d, 'parts', 'attached.json')
        if path == '/catalog.json':
            PARTS_READY.wait(200)
            return os.path.join(CFG['parts_tool'], 'data', 'catalog.json')
        return None

    def do_GET(self, head=False):
        if not self.host_ok():
            return self.send_error(403)
        path = unquote(urlsplit(self.path).path)
        if path == '/api/health':
            return self.send_json({'app': 'sd-browser', 'parts_check': PARTS_NOTE.get('status')})
        if path == '/api/search':
            return self.send_json(*search_api.handle(CFG['data_dir'], urlsplit(self.path).query))
        if path == '/api/parts/search':
            PARTS_READY.wait(200)
            return self.send_json(*parts_search.handle(os.path.join(CFG['parts_tool'], 'data', 'catalog.json'),
                                                       CFG['data_dir'], urlsplit(self.path).query))
        if path == '/api/home-stats':
            return self.send_json(homeapi.stats(CFG['data_dir']))
        if path == '/api/refresh':
            return self.send_json(REFRESH.status())
        if path == '/api/synonyms':
            return self.send_json(synreview.state(CFG['data_dir']))
        if path == '/api/tags':
            with TAGS_LOCK:
                return self.send_json(read_tags())
        if path.startswith('/api/mates/'):
            r = MATES.job(path[len('/api/mates/'):])
            return self.send_json(r) if r is not None else self.send_error(404)
        if path.startswith('/api/jobs'):
            return self.jobs_api(path, parse_qs(urlsplit(self.path).query), head)
        if path in FX_PAGE:                            # Field examples is a tab on the finder page now
            self.send_response(302)
            self.send_header('Location', '/#fx')
            self.send_header('Content-Length', '0')
            self.end_headers()
            return
        f = self.route(path)
        if path == '/fonts/fonts.css' and (f is None or not os.path.isfile(f)):
            self.send_response(200)                    # no local fonts: system fallbacks in the page's font stacks
            self.send_header('Content-Type', 'text/css; charset=utf-8')
            self.send_header('Content-Length', '0')
            self.end_headers()
            return
        return self.send_file(f, head)

    def jobs_api(self, path, q, head):
        if path == '/api/jobs':
            return self.send_file(JOBS.index_path(), head)
        if path == '/api/jobs.js':                     # the same list as a script: the Jobs page paints its first frame with it
            b = b'window.JOBS_PRELOAD=' + json.dumps(JOBS.index(), ensure_ascii=False).encode('utf-8') + b';\n'
            self.send_response(200)
            self.send_header('Content-Type', 'text/javascript; charset=utf-8')
            self.send_header('Content-Length', str(len(b)))
            self.send_header('Cache-Control', 'no-store')
            self.end_headers()
            return None if head else self.wfile.write(b)
        if path.startswith('/api/jobs/') and path.endswith('/shapes'):
            r = JOBS.shapes(path[len('/api/jobs/'):-len('/shapes')])
            return self.send_json(r) if r is not None else self.send_error(404)
        if path == '/api/jobs/placed':
            return self.send_json(JOBS.placed((q.get('m') or [''])[0]))
        if path == '/api/jobs/fx':
            r = JOBS.fx_example((q.get('m') or [''])[0], (q.get('ex') or ['0'])[0])
        else:
            r = JOBS.manifest(path[len('/api/jobs/'):]) if path.startswith('/api/jobs/') else None
        return self.send_json(r) if r is not None else self.send_error(404)

    def do_HEAD(self):
        return self.do_GET(head=True)

    def do_POST(self):
        if not self.host_ok() or not self.origin_ok():
            return self.send_error(403)
        u = urlsplit(self.path)
        if u.path == '/api/copy-shapes':
            return self.copy_shapes()
        if u.path != '/api/refresh':
            return self.send_error(404)
        dry = (parse_qs(u.query).get('dry_run') or ['0'])[0] in ('1', 'true')
        return self.send_json(*REFRESH.start(dry))

    def copy_shapes(self):
        if not (self.headers.get('Content-Type') or '').startswith('application/json'):
            return self.send_json({'ok': False, 'error': 'bad-request'}, 415)
        n = int(self.headers.get('Content-Length') or 0)
        if n <= 0 or n > 64 * 1024:
            return self.send_json({'ok': False, 'error': 'bad-request'}, 413 if n else 400)
        try:
            body = json.loads(self.rfile.read(n))
        except (ValueError, UnicodeDecodeError):
            return self.send_json({'ok': False, 'error': 'bad-request'}, 400)
        try:
            r, code = COPIER.copy(body if isinstance(body, dict) else {})
        except Exception as e:                       # a drawing the builder can't read: say so, keep serving
            log(f'copy-shapes failed: {e!r}')
            r, code = {'ok': False, 'error': 'build-failed'}, 500
        return self.send_json(r, code)

    def do_PUT(self):
        if not self.host_ok() or not self.origin_ok():
            return self.send_error(403)
        path = urlsplit(self.path).path
        if path not in ('/api/tags', '/api/synonyms'):
            return self.send_error(404)
        if not (self.headers.get('Content-Type') or '').startswith('application/json'):
            return self.send_error(415)
        n = int(self.headers.get('Content-Length') or 0)
        if n <= 0 or n > 64 * 1024:
            return self.send_error(413 if n else 400)
        if path == '/api/synonyms':
            try:
                body = json.loads(self.rfile.read(n))
                cid, act, mean = body['id'], body['action'], body.get('meaning', '')
                if not isinstance(cid, str) or not isinstance(act, str) or not isinstance(mean, str):
                    raise ValueError
            except (ValueError, KeyError, TypeError, json.JSONDecodeError):
                return self.send_error(400)
            c, err = synreview.decide(CFG['data_dir'], cid, act, mean)
            return self.send_json({'ok': True, 'card': c} if c else {'ok': False, 'error': err}, 200 if c else 400)
        try:
            body = json.loads(self.rfile.read(n))
            k, t = body['k'], body['t']
            if not isinstance(k, str) or not 0 < len(k) <= 300 or not isinstance(t, list):
                raise ValueError
            t = [x.strip()[:60] for x in t if isinstance(x, str) and x.strip()][:40]
        except (ValueError, KeyError, TypeError, json.JSONDecodeError):
            return self.send_error(400)
        with TAGS_LOCK:
            entries = [e for e in read_tags() if e['k'] != k]
            if t:
                entries.append({'k': k, 't': t})
            write_tags(entries)
        return self.send_json({'ok': True})


def main():
    global CFG, JOBS, MATES, REFRESH, COPIER
    args = sys.argv[1:]
    cfg = os.path.join(HERE, 'config.local.json')
    if args[:1] == ['--config'] and len(args) > 1:
        cfg = args[1]
    if not os.path.isfile(cfg):
        sys.exit(f'missing {cfg}: copy config.example.json to config.local.json and set the paths')
    CFG = load_config(cfg)
    os.makedirs(CFG['data_dir'], exist_ok=True)
    JOBS = jobsapi.Jobs(CFG['data_dir'], CFG.get('source_root', ''))
    MATES = matesapi.Mates(CFG['data_dir'])
    REFRESH = refreshapi.Refresh(CFG['python'], os.path.abspath(cfg))
    COPIER = copyapi.Copier(CFG['data_dir'], (CFG.get('engine') or {}).get('sd_history') or
                            (CFG.get('pipeline') or {}).get('sd_history', ''))
    threading.Thread(target=parts_check, daemon=True).start()
    search_api.warm(CFG['data_dir'])
    ThreadingHTTPServer.allow_reuse_address = False   # on Windows, reuse would let a second copy share the port
    if hasattr(socket, 'SO_EXCLUSIVEADDRUSE'):
        class Server(ThreadingHTTPServer):
            def server_bind(self):
                self.socket.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
                super().server_bind()
    else:
        Server = ThreadingHTTPServer
    try:
        srv = Server(('127.0.0.1', CFG['port']), Handler)
    except OSError as e:
        log(f'port {CFG["port"]} is busy ({e}); is the app already running?')
        sys.exit(1)
    log(f'serving http://localhost:{CFG["port"]}/ (data: {CFG["data_dir"]})')
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        pass


if __name__ == '__main__':
    main()
