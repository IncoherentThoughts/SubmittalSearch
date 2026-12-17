"""Refresh: bring the job library up to date with the source drawings, redoing only what changed (DESIGN.md ›
Keeping it current). Manual only: nothing schedules it.

usage: python -I pipeline/refresh.py [--dry-run] [--json] [--job "<job name>" ...] [--workers 1|2]
  --dry-run  compare and report; writes nothing anywhere
  --json     one JSON object per line on stdout (the server's Refresh button reads these)

Compare: every job folder under config `source_root` (top-level .vsdx files, issued PDFs under Submittals) against
the local copies in <sd_history>/_mirror, by file time and size. Source folders are only listed (os.scandir /
os.stat) and read to copy; nothing there is ever written, renamed or touched.

Then, for the drawings that are new or changed only:
  1 copy      source -> _mirror/<job>/ (copy2 to a temp file, then replace; file times kept, so the next compare
              sees them equal); a drawing gone from the source moves to _mirror_removed/<job>/
  2 jobs      jobs.json: new jobs added, in-progress jobs (drawings, no issued submittal yet) included and flagged
  3 index     idx/<job>.json: only the changed drawings are read again (sd_history index_vsdx.index_file)
  4 meta      out/jobs_meta.json (sd_history jobs_meta)
  5 render    hidden Visio through render_missing.render(): only the changed drawings, at most 2 at once; the old
              render is kept aside and put back if the new one fails
  6 library   build_library.build() for the touched jobs: re-slim (only renders that are newer), manifest, thumbnail
  7 mates     engine build_mates for the touched jobs, then build_shapes (shape names for the Shape panel)
              and build_attached (the Parts tab's "Often attached to")
  8 search    engine build_index: the touched jobs are read again, every other job is copied from the last index
The running server reloads manifests, mates and the search index when their files change: no restart.
"""
import argparse, contextlib, re, datetime as dt, importlib.util, io, json, os, shutil, sys, time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
import config, coverage  # noqa: E402

TOL = 2.0                     # seconds: file times that differ by less are the same (copies, FAT rounding)
IN_PROGRESS = 'no issued submittal'


# ---------------------------------------------------------------- compare (read-only) ----
def stat_files(folder, want=lambda n: n.lower().endswith('.vsdx') and not n.startswith('~$')):
    """{file name: (size, mtime)} of the top-level files of folder that want() accepts; {} if no folder"""
    out = {}
    try:
        with os.scandir(folder) as it:
            for e in it:
                if e.is_file() and want(e.name):
                    st = e.stat()
                    out[e.name] = (st.st_size, st.st_mtime)
    except OSError:
        pass
    return out


def issued_pdfs(job_folder):
    """issued submittal PDFs (paths under the job's Submittals folder), as the job survey lists them"""
    out = []
    with os.scandir(job_folder) as it:
        subs = [e.path for e in it if e.is_dir() and e.name.lower() == 'submittals']
    for s in subs:
        for root, _, files in os.walk(s):
            out += [os.path.relpath(os.path.join(root, f), s).replace('/', '\\') for f in files if f.lower().endswith('.pdf')]
    return sorted(out)


def scan_source(root):
    """{job folder name: {'vsdx': {file: (size, mtime)}, 'subs': [issued PDFs]}} for every folder with drawings"""
    out = {}
    with os.scandir(root) as it:
        dirs = [e for e in it if e.is_dir()]
    for e in sorted(dirs, key=lambda e: e.name):
        v = stat_files(e.path)
        if v:
            out[e.name] = dict(vsdx=v, subs=issued_pdfs(e.path))
    return out


def diff_drawings(src, local, tol=TOL):
    """src / local: {file: (size, mtime)} -> {new, changed, removed, same}: sorted file lists.
    changed = size differs or the file times differ by more than tol (either way: a restored older copy counts)."""
    new = sorted(f for f in src if f not in local)
    removed = sorted(f for f in local if f not in src)
    changed, same = [], []
    for f in sorted(set(src) & set(local)):
        (ss, sm), (ls, lm) = src[f], local[f]
        (changed if ss != ls or abs(sm - lm) > tol else same).append(f)
    return dict(new=new, changed=changed, removed=removed, same=same)


def job_rule(known):
    """(include, reason) for a source job from its jobs.json entry (None for a new job). A job left out on purpose
    (training, test, placeholder ...) stays out; one left out only for having no issued submittal is in-progress
    and comes in."""
    if known is None or known.get('include') or known.get('reason') in ('', IN_PROGRESS):
        return True, ''
    return False, known.get('reason') or 'excluded'


def day(t):
    return dt.datetime.fromtimestamp(t).strftime('%Y-%m-%d %H:%M') if t else ''


def make_plan(cfg, source=None, only=()):
    """What a refresh would do. source = scan_source() result (scanned now when None). Writes nothing.
    -> {jobs: [{name, state, in_progress, reason, drawings: [{file, state, source_saved, local_saved}],
                subs_changed}], totals}"""
    H = cfg['sd_history']
    if source is None:
        if not cfg.get('source_root') or not os.path.isdir(cfg['source_root']):
            raise SystemExit(f"source_root is not a folder: {cfg.get('source_root')!r}")
        source = scan_source(cfg['source_root'])
    try:
        known = read_json(os.path.join(H, 'jobs.json'))
    except FileNotFoundError:
        known = {}
    jobs, totals = [], dict(jobs_new=0, jobs_changed=0, jobs_same=0, jobs_excluded=0, jobs_missing=0,
                            drawings_new=0, drawings_changed=0, drawings_removed=0, drawings_same=0)
    for name in sorted(set(source) | {k for k, v in known.items() if v.get('include')}):
        if only and name not in only:
            continue
        k = known.get(name)
        if name not in source:
            jobs.append(dict(name=name, state='missing', in_progress=bool(k.get('in_progress')), reason='not in source',
                             drawings=[], subs_changed=False))
            totals['jobs_missing'] += 1
            continue
        s = source[name]
        include, reason = job_rule(k)
        if not include:
            jobs.append(dict(name=name, state='excluded', in_progress=False, reason=reason, drawings=[],
                             subs_changed=False))
            totals['jobs_excluded'] += 1
            continue
        local = stat_files(os.path.join(H, '_mirror', name))
        d = diff_drawings(s['vsdx'], local)
        rows = []
        for st in ('new', 'changed', 'removed', 'same'):
            for f in d[st]:
                rows.append(dict(file=f, state=st, source_saved=day(s['vsdx'].get(f, (0, 0))[1]),
                                 local_saved=day(local.get(f, (0, 0))[1])))
                totals['drawings_' + st] += 1
        rows.sort(key=lambda r: coverage.natural_key(r['file']))
        in_progress = not s['subs']
        subs_changed = bool(k and k.get('include')) and (sorted(k.get('subs', [])) != s['subs'] or
                                          bool(k.get('in_progress')) != in_progress)
        if k is None or not os.path.exists(os.path.join(H, 'idx', name + '.json')):
            state = 'new'
        elif d['new'] or d['changed'] or d['removed'] or subs_changed:
            state = 'changed'
        else:
            state = 'same'
        totals['jobs_' + state] += 1
        jobs.append(dict(name=name, state=state, in_progress=in_progress, reason=IN_PROGRESS if in_progress else '',
                         drawings=rows, subs_changed=subs_changed, subs=s['subs'],
                         vsdx=sorted(s['vsdx'], key=coverage.natural_key)))
    return dict(made=dt.datetime.now().isoformat(timespec='seconds'), jobs=jobs, totals=totals)


# ---------------------------------------------------------------- apply ----
def load_tool(cfg, name):
    """a module of the existing index / render tools (sd_history), loaded from its file"""
    spec = importlib.util.spec_from_file_location('sdh_' + name, os.path.join(cfg['sd_history'], name + '.py'))
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


def read_json(path):
    with open(path, encoding='utf-8') as f:
        return json.load(f)


def write_json(path, obj, **kw):
    tmp = path + '.tmp'
    with open(tmp, 'w', encoding='utf-8') as f:
        json.dump(obj, f, **kw)
    os.replace(tmp, path)


class Lock:
    """<library>/_refresh.lock: one refresh at a time (the server also allows only one)"""
    STALE = 12 * 3600

    def __init__(self, lib):
        self.p = os.path.join(lib, '_refresh.lock')

    def __enter__(self):
        os.makedirs(os.path.dirname(self.p), exist_ok=True)
        if os.path.exists(self.p) and time.time() - os.path.getmtime(self.p) > self.STALE:
            os.remove(self.p)
        try:
            fd = os.open(self.p, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
        except FileExistsError:
            raise SystemExit(f'another refresh is running ({self.p}; delete it if none is)')
        os.write(fd, str(os.getpid()).encode())
        os.close(fd)
        return self

    def __exit__(self, *exc):
        with contextlib.suppress(OSError):
            os.remove(self.p)


def default_steps():
    """the heavy steps, so tests can stand in for Visio and the builders"""
    import render_missing, build_library
    from engine import build_attached, build_index, build_mates, build_shapes
    return dict(render=render_missing.render, library=build_library.build, mates=build_mates.build,
                shapes=build_shapes.build, attached=build_attached.build, index=build_index)


def apply(cfg, plan, emit, workers=2, steps=None):
    """Do what plan (make_plan) says, for jobs in state new / changed. -> summary dict"""
    steps = steps or default_steps()
    H = cfg['sd_history']
    todo = [j for j in plan['jobs'] if j['state'] in ('new', 'changed')]
    summary = dict(jobs_new=[], jobs_changed=[], drawings_copied=[], drawings_removed=[], rendered=[],
                   render_failed=[], not_rendered=[], seconds=0)
    t0 = time.time()
    if not todo:
        emit('step', step='done', msg='nothing changed')
        return summary
    names = [j['name'] for j in todo]

    # 1 copy
    copies = [(j['name'], r['file']) for j in todo for r in j['drawings'] if r['state'] in ('new', 'changed')]
    for i, (job, f) in enumerate(copies, 1):
        emit('step', step='copy', i=i, n=len(copies), msg=f'{job} / {f}')
        src = os.path.join(cfg['source_root'], job, f)
        dst = os.path.join(H, '_mirror', job, f)
        os.makedirs(os.path.dirname(dst), exist_ok=True)
        shutil.copy2(src, dst + '.part')
        os.replace(dst + '.part', dst)
        summary['drawings_copied'].append(f'{job} / {f}')
    for j in todo:
        for r in j['drawings']:
            if r['state'] == 'removed':
                old = os.path.join(H, '_mirror', j['name'], r['file'])
                aside = os.path.join(H, '_mirror_removed', j['name'], r['file'])
                os.makedirs(os.path.dirname(aside), exist_ok=True)
                os.replace(old, aside)
                summary['drawings_removed'].append(f"{j['name']} / {r['file']}")

    # 2 jobs.json
    emit('step', step='jobs', msg=f'{len(todo)} jobs')
    jp = os.path.join(H, 'jobs.json')
    known = read_json(jp) if os.path.exists(jp) else {}
    for j in todo:
        (summary['jobs_new'] if j['state'] == 'new' else summary['jobs_changed']).append(j['name'])
        e = known.get(j['name'], {})
        e.update(include=True, reason='', vsdx=j['vsdx'], subs=j['subs'], in_progress=j['in_progress'])
        known[j['name']] = e
    write_json(jp, dict(sorted(known.items())), indent=1)

    # 3 index (only the changed drawings are read again)
    ix = load_tool(cfg, 'index_vsdx')
    os.makedirs(os.path.join(H, 'idx'), exist_ok=True)
    for i, j in enumerate(todo, 1):
        emit('step', step='index', i=i, n=len(todo), msg=j['name'])
        p = os.path.join(H, 'idx', j['name'] + '.json')
        idx = read_json(p) if os.path.exists(p) else dict(job=j['name'], files={})
        mirror = os.path.join(H, '_mirror', j['name'])
        on_disk = {f for f in os.listdir(mirror) if f.lower().endswith('.vsdx')} if os.path.isdir(mirror) else set()
        redo = {r['file'] for r in j['drawings'] if r['state'] in ('new', 'changed')} | (on_disk - set(idx['files']))
        files = {f: v for f, v in idx['files'].items() if f in on_disk and f not in redo}
        for f in sorted(redo & on_disk):
            try:
                files[f] = ix.index_file(os.path.join(mirror, f))
            except Exception as e:                         # same as the index tool: keep going, note it
                files[f] = dict(error=repr(e))
                emit('warn', msg=f"index failed: {j['name']} / {f}: {e}")
        idx['files'] = dict(sorted(files.items()))
        write_json(p, idx, separators=(',', ':'))

    # 4 job metadata (engineers, issued dates) for every job: quick, it reads document.xml only
    emit('step', step='meta', msg='job info')
    jm = load_tool(cfg, 'jobs_meta')
    jm.HERE = H
    os.makedirs(os.path.join(H, 'out'), exist_ok=True)
    with contextlib.redirect_stdout(io.StringIO()):
        jm.main()

    # 5 render, only the changed drawings
    pl = coverage.Plan(cfg)
    items = []
    for j in todo:
        for r in j['drawings']:
            if r['state'] not in ('new', 'changed'):
                continue
            it = pl.render_item(j['name'], r['file'])
            (items.append(it) if it else summary['not_rendered'].append(f"{j['name']} / {r['file']}"))
    aside = {}
    for job, f, _, _ in items:                    # keep the old render until the new one is there
        d = pl.render_dir(job, f)
        if os.path.isdir(d):
            prev = d + '.prev'
            shutil.rmtree(prev, ignore_errors=True)
            os.replace(d, prev)
            aside[(job, f)] = prev
    if items:
        emit('step', step='render', i=0, n=len(items), msg=f'{len(items)} drawings, {sum(t[3] for t in items)} pages')
        k = [0]

        def rlog(line):
            if ' ok ' in line or ' FAIL' in line or ' TIMEOUT' in line:
                if '(requeued)' not in line:
                    k[0] += 1
            emit('step', step='render', i=k[0], n=len(items), msg=re.sub(r'^\S+ (\[\d+/\d+\] w\d )?', '', line))
        res = steps['render'](cfg, pl, items, workers=workers, log=rlog)
    else:
        res = {}
    for job, f, _, n in items:
        d, prev = pl.render_dir(job, f), aside.get((job, f))
        if res.get((job, f)):
            summary['rendered'].append(dict(drawing=f'{job} / {f}', pages=n))
            if prev:
                shutil.rmtree(prev, ignore_errors=True)
        else:
            summary['render_failed'].append(f'{job} / {f}')
            if prev:                               # failed: the old sheets stay in the library
                shutil.rmtree(d, ignore_errors=True)
                os.replace(prev, d)

    # 6 library: slim, manifest, thumbnail for the touched jobs
    emit('step', step='library', msg=', '.join(names))
    steps['library'](cfg, names, log=lambda m: emit('log', msg=m))
    # 7 mates
    emit('step', step='mates', msg=', '.join(names))
    steps['mates'](cfg, only=set(names), log=lambda m: emit('log', msg=m))
    # 7b shape names for the viewer's Shape panel
    if steps.get('shapes'):
        emit('step', step='shapes', msg=', '.join(names))
        steps['shapes'](cfg, only=set(names), log=lambda m: emit('log', msg=m))
    # 7c the shapes each part is attached to (counts across jobs, so rebuilt whole)
    if steps.get('attached'):
        emit('step', step='attached', msg='parts attached to shapes')
        steps['attached'](cfg, log=lambda m: emit('log', msg=m))
    # 8 search index: the touched jobs read again, the rest copied
    emit('step', step='search', msg='search index')
    bi = steps['index']
    idx, missing = bi.build(cfg, log=lambda m: emit('log', msg=m), only=set(names), prev=bi.load_prev(cfg))
    bi.write(cfg, idx, missing)
    summary['seconds'] = round(time.time() - t0)
    return summary


# ---------------------------------------------------------------- CLI ----
def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument('--dry-run', action='store_true')
    ap.add_argument('--json', action='store_true')
    ap.add_argument('--job', action='append', default=[])
    ap.add_argument('--workers', type=int, default=2)
    a = ap.parse_args(argv)

    def emit(event, **kw):
        if a.json:
            print(json.dumps(dict(event=event, **kw), ensure_ascii=False), flush=True)
        elif event == 'step':
            n = f" [{kw['i']}/{kw['n']}]" if kw.get('n') else ''
            print(f"{kw['step']:8}{n} {kw.get('msg', '')}", flush=True)
        elif event != 'plan':
            print(f"{event}: {kw.get('msg', kw)}", flush=True)

    cfg = config.load()
    emit('step', step='compare', msg=cfg.get('source_root', ''))
    plan = make_plan(cfg, only=set(a.job))
    emit('plan', **plan)
    if not a.json:
        t = plan['totals']
        print(f"jobs: {t['jobs_new']} new, {t['jobs_changed']} changed, {t['jobs_same']} unchanged, "
              f"{t['jobs_excluded']} left out, {t['jobs_missing']} not in source")
        print(f"drawings: {t['drawings_new']} new, {t['drawings_changed']} changed, {t['drawings_removed']} removed, "
              f"{t['drawings_same']} unchanged")
        for j in plan['jobs']:
            if j['state'] in ('new', 'changed', 'missing'):
                print(f"  {j['state']:8} {j['name']}" + (' (in progress)' if j['in_progress'] else '') +
                      (' (issued submittals changed)' if j['subs_changed'] else ''))
                for r in j['drawings']:
                    if r['state'] != 'same':
                        print(f"           {r['state']:8} {r['file']}  source {r['source_saved']}  local {r['local_saved']}")
    if a.dry_run:
        emit('summary', dry_run=True, totals=plan['totals'])
        return 0
    with Lock(cfg['library']):
        s = apply(cfg, plan, emit, workers=max(1, min(a.workers, 2)))
    emit('summary', dry_run=False, totals=plan['totals'], **s)
    if not a.json:
        print(json.dumps(s, indent=1, ensure_ascii=False))
    return 0


if __name__ == '__main__':
    sys.exit(main())
