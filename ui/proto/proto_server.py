"""PROTOTYPE (#12), throwaway: the real server plus a few read-only JSON routes for the UI prototype page.

usage: python -I ui/proto/proto_server.py      (port from config.local.json; this worktree uses 8791)
open:  http://localhost:8791/proto/?variant=A

Extra routes (never in main)
  /proto/                      ui/proto/index.html
  /proto/aurora?b1=&b2=       landing scene, logo blues swapped in
  /api/proto/jobs              every job: id, name, meta when the library has it, sections > sheets
  /api/proto/sheet?job=&key=   the sheet SVG (library copy, else the raw render)
  /api/proto/search?q=&scope=&together=
  /api/proto/mates?job=        <library>/mates/<job>.json
"""
import json, os, sys, threading
from urllib.parse import urlsplit, parse_qs, unquote

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, ROOT)
import server                                      # noqa: E402
from engine import config as ecfg, sheets          # noqa: E402
from engine.search import Engine, QueryError       # noqa: E402

ECFG = ecfg.load()
LIB = ECFG['library']
_jobs, _eng, _lock = None, None, threading.Lock()


def jobs():
    global _jobs
    with _lock:
        if _jobs is None:
            meta = {}
            p = os.path.join(LIB, 'jobs', 'index.json')
            if os.path.exists(p):
                meta = {j['id']: j for j in json.load(open(p, encoding='utf-8'))}
            out = []
            for j in sheets.all_jobs(ECFG):
                m = meta.get(j['id'], {})
                secs = [dict(file=s['file'], label=s['label'],
                             sheets=[dict(key=x['key'], page_id=x['page_id'], label=x['label'], name=x.get('name', ''), number=x.get('number', ''))
                                     for x in s['sheets']]) for s in j['sections']]
                out.append(dict(id=j['id'], name=j['name'], number=m.get('number', ''),
                                de=m.get('design_engineer_initials', ''), pm=m.get('project_manager', ''),
                                date=m.get('first_issued', '') or m.get('last_saved', ''),
                                thumb=bool(m.get('thumb')), sections=secs))
            _jobs = out
        return _jobs


def engine():
    global _eng
    with _lock:
        if _eng is None:
            _eng = Engine.load(LIB)
        return _eng


def sheet_path(job_id, key):
    lib = os.path.join(LIB, 'jobs', job_id, 'svg', key + '.svg')
    if os.path.exists(lib):
        return lib
    for j in jobs():
        if j['id'] != job_id:
            continue
        for s in j['sections']:
            for x in s['sheets']:
                if x['key'] == key:
                    return sheets.raw_svg(ECFG['sd_history'], j['name'], s['file'], x['page_id'])
    return None


class ProtoHandler(server.Handler):
    def do_GET(self, head=False):
        if not self.host_ok():
            return self.send_error(403)
        u = urlsplit(self.path)
        path, q = unquote(u.path), {k: v[0] for k, v in parse_qs(u.query).items()}
        if path in ('/proto', '/proto/'):
            return self.send_file(os.path.join(server.UI, 'proto', 'index.html'), head)
        if path == '/proto/palette.js':              # the palette tweak bar
            return self.send_file(os.path.join(server.UI, 'proto', 'palette.js'), head)
        if path == '/proto/aurora':                 # the landing scene with its logo recolored
            b1, b2 = q.get('b1', ''), q.get('b2', '')
            if not all(len(b) == 6 and all(c in '0123456789abcdefABCDEF' for c in b) for b in (b1, b2)):
                return self.send_error(400)
            f = os.path.join(server.CFG['data_dir'], 'shapefinder', 'aurora-scene.html')
            t = open(f, encoding='utf-8').read().replace('#3F80D0', '#' + b1).replace('#44B15B', '#' + b2)
            b = t.encode('utf-8')
            self.send_response(200)
            self.send_header('Content-Type', 'text/html; charset=utf-8')
            self.send_header('Content-Length', str(len(b)))
            self.end_headers()
            return None if head else self.wfile.write(b)
        if path == '/api/proto/jobs':
            return self.send_json(jobs())
        if path == '/api/proto/thumb':
            return self.send_file(server.inside(os.path.join(LIB, 'jobs'), f"{q.get('job', '')}/thumb.webp"), head)
        if path == '/api/proto/sheet':
            j, k = q.get('job', ''), q.get('key', '')
            if not (j.isalnum() and k.isalnum()):
                return self.send_error(400)
            return self.send_file(sheet_path(j, k), head)
        if path == '/api/proto/mates':
            return self.send_file(server.inside(os.path.join(LIB, 'mates'), q.get('job', '') + '.json'), head)
        if path == '/api/proto/search':
            try:
                r = engine().search(q.get('q', ''), scope=q.get('scope', 'all'), together=q.get('together', 'job'),
                                    max_items=600)
            except (QueryError, ValueError, KeyError) as e:
                return self.send_json({'error': str(e)}, 400)
            return self.send_json(r)
        return super().do_GET(head)


if __name__ == '__main__':
    server.Handler = ProtoHandler
    threading.Thread(target=jobs, daemon=True).start()
    threading.Thread(target=engine, daemon=True).start()
    server.main()
