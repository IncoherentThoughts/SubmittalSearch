"""SubmittalSearch local server: the UI from this repo, the data from local folders. Python stdlib only.

usage: python -I server.py [--config config.local.json]

Binds 127.0.0.1 only. Paths come from config.local.json (git-ignored; copy config.example.json).
A thin router: the routes both sections share are here; each section mounts the rest (DESIGN.md › Estimating › Sections).
  Submittals   submittals/routes.py   /, /finder/, /fx/, /jobs/, /jobs-data/, /data/..., /api/jobs..., /api/search, ...
  Estimating   estimating/routes.py   /estimating/<tab>/, /api/estimating/...
Shared routes
  /shell/<file>          ui/shell/ (the shared shell every tab is built on: look, header, section switch, theme, helpers)
  /brand/mark.svg        <data_dir>/shapefinder/mark.svg     (header mark, recoloured for dark mode by the shell)
  /brand/favicon.svg     <data_dir>/shapefinder/favicon.svg  (tab icon; follows the system theme)
  /brand/logo.svg        <data_dir>/shapefinder/logo.svg     (company wordmark on the Jobs home panel, recoloured there)
  /favicon.ico           <data_dir>/shapefinder/favicon.ico  (the same mark as an .ico; also the desktop shortcut icon)
  /fonts/<file>          <data_dir>/fonts/...       (fonts.css is empty when absent: the page falls back to system fonts)
  /catalog.json          <parts_tool>/data/catalog.json, served after the parts tool's freshness check has run
  /standard_parts.json   <data_dir>/standard_parts.json (the company standard parts list; 404 when absent: the Parts tab hides its filter)
  /api/health            {"app": "sd-browser"}
  /api/parts/search      GET ?q=: the Parts tab's search, ranked record numbers (engine/parts_search.py)
"""
import email.utils, json, mimetypes, os, socket, subprocess, sys, threading
from http.server import ThreadingHTTPServer, BaseHTTPRequestHandler
from urllib.parse import urlsplit, unquote

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)                          # -I leaves the script's folder off sys.path
from web import UI, inside, log  # noqa: E402,F401
from engine import parts_search  # noqa: E402
from submittals import routes as submittals  # noqa: E402
from estimating import routes as estimating  # noqa: E402

SECTIONS = (submittals, estimating)               # each: mount, file, get, post, put, delete (see submittals/routes.py)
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
PARTS_READY = threading.Event()
PARTS_NOTE = {'status': 'pending'}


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


DRAIN_MAX = 32 * 1024 * 1024                     # a refused write's unread body up to this is read and dropped


class _Counted:
    """The request body stream, counting what a route reads (see Handler.write)."""
    def __init__(self, f):
        self.f, self.got = f, 0

    def read(self, n=-1):
        b = self.f.read(n)
        self.got += len(b)
        return b

    def __getattr__(self, name):                  # close(), readline() … go to the stream itself
        return getattr(self.f, name)


class Handler(BaseHTTPRequestHandler):
    server_version = 'sd-browser'

    def write(self, hook, *args):
        """Run a POST / PUT / DELETE: the guards, then each section's hook, then 404. A refusal answers before the body
        is read; the unread body is then read and dropped, because closing a socket with unread data makes Windows
        reset the connection, and the client would get a reset instead of the refusal."""
        try:
            n = max(0, int(self.headers.get('Content-Length') or 0))
        except ValueError:
            n = 0
        self.rfile = _Counted(getattr(self.rfile, 'f', self.rfile))
        try:
            if not self.host_ok() or not self.origin_ok():
                return self.send_error(403)
            for s in SECTIONS:
                if getattr(s, hook)(self, CFG, *args):
                    return
            return self.send_error(404)
        finally:
            left = n - self.rfile.got
            if 0 < left <= DRAIN_MAX:
                while left > 0:
                    b = self.rfile.read(min(left, 1 << 16))
                    if not b:
                        break
                    left -= len(b)
            elif left > 0:
                self.close_connection = True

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

    def redirect(self, location):
        self.send_response(302)
        self.send_header('Location', location)
        self.send_header('Content-Length', '0')
        self.end_headers()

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
        """The local file a GET path names (shared routes, then each section's), else None."""
        d = CFG['data_dir']
        sf = os.path.join(d, 'shapefinder')
        if path.startswith('/shell/'):
            return inside(os.path.join(UI, 'shell'), path[7:])
        if path in ('/brand/mark.svg', '/brand/favicon.svg', '/brand/logo.svg'):
            return os.path.join(sf, path[7:])
        if path == '/favicon.ico':
            return os.path.join(sf, 'favicon.ico')
        if path.startswith('/fonts/'):
            return inside(os.path.join(d, 'fonts'), path[7:])
        if path == '/standard_parts.json':
            return os.path.join(d, 'standard_parts.json')
        if path == '/catalog.json':
            PARTS_READY.wait(200)
            return os.path.join(CFG['parts_tool'], 'data', 'catalog.json')
        for s in SECTIONS:
            f = s.file(CFG, path)
            if f is not None:
                return f
        return None

    def do_GET(self, head=False):
        if not self.host_ok():
            return self.send_error(403)
        u = urlsplit(self.path)
        path = unquote(u.path)
        if path == '/api/health':
            return self.send_json({'app': 'sd-browser', 'parts_check': PARTS_NOTE.get('status')})
        if path == '/api/parts/search':
            PARTS_READY.wait(200)
            return self.send_json(*parts_search.handle(os.path.join(CFG['parts_tool'], 'data', 'catalog.json'),
                                                       CFG['data_dir'], u.query))
        for s in SECTIONS:
            if s.get(self, CFG, path, u.query, head):
                return
        f = self.route(path)
        if path == '/fonts/fonts.css' and (f is None or not os.path.isfile(f)):
            self.send_response(200)                    # no local fonts: system fallbacks in the page's font stacks
            self.send_header('Content-Type', 'text/css; charset=utf-8')
            self.send_header('Content-Length', '0')
            self.end_headers()
            return
        return self.send_file(f, head)

    def do_HEAD(self):
        return self.do_GET(head=True)

    def do_POST(self):
        u = urlsplit(self.path)
        return self.write('post', u.path, u.query)

    def do_PUT(self):
        return self.write('put', urlsplit(self.path).path)

    def do_DELETE(self):
        return self.write('delete', urlsplit(self.path).path)


def main():
    global CFG
    args = sys.argv[1:]
    cfg = os.path.join(HERE, 'config.local.json')
    if args[:1] == ['--config'] and len(args) > 1:
        cfg = args[1]
    if not os.path.isfile(cfg):
        sys.exit(f'missing {cfg}: copy config.example.json to config.local.json and set the paths')
    CFG = load_config(cfg)
    os.makedirs(CFG['data_dir'], exist_ok=True)
    threading.Thread(target=parts_check, daemon=True).start()
    for s in SECTIONS:
        s.mount(CFG, os.path.abspath(cfg))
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
