"""Render the drawings the job library still needs, in hidden Visio (local job copies only, opened read-only).

usage: python render_missing.py [--dry-run] [--workers 1|2] [--limit N]
(refresh.py calls render() for just the drawings that changed)
- the to-do list comes from coverage.Plan.render_todo(): drawings with kept pages and no pages.json yet, so a rerun
  resumes where the last one stopped;
- every drawing is one call of the existing render script, launched through run-hidden.ps1 (hidden desktop + popup
  guard), never a bare COM script; each worker has its own hidden desktop;
- at most 2 hidden Visio sessions at once (what the machine can handle).
Progress: <library>/_render/progress.log (one line per drawing) and a per-drawing log beside it.
"""
import argparse, os, queue, subprocess, sys, threading, time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import config, coverage  # noqa: E402

MAX_VISIO = 2

# A render that dies on a COM error can leave its invisible Visio behind (no popup guard watching it any more).
# Kill only invisible automation Visios with no window title that no live popguard is watching; never the user's Visio.
ORPHANS_PS = r'''
$guarded = @(Get-CimInstance Win32_Process -Filter "Name='python.exe'" | Where-Object { $_.CommandLine -match 'popguard\.py\s+(\d+)' } |
  ForEach-Object { [int]([regex]::Match($_.CommandLine, 'popguard\.py\s+(\d+)').Groups[1].Value) })
Get-CimInstance Win32_Process -Filter "Name='VISIO.EXE'" | Where-Object { $_.CommandLine -match '/Invisible' -and $guarded -notcontains [int]$_.ProcessId } |
  ForEach-Object { $p = Get-Process -Id $_.ProcessId -ErrorAction SilentlyContinue
    if ($p -and -not $p.MainWindowTitle -and ((Get-Date) - $p.StartTime).TotalSeconds -gt 20) { Stop-Process -Id $p.Id -Force; "killed $($p.Id)" } }
'''


def kill_orphans():
    r = subprocess.run(['powershell', '-NoProfile', '-Command', ORPHANS_PS], capture_output=True, text=True)
    return r.stdout.split()


def render(cfg, plan, todo, workers=MAX_VISIO, timeout=600, retries=1, log=print):
    """Render [(job, file, [page names] or None, n pages)] in hidden Visio, at most MAX_VISIO at once.
    log(msg) gets one line per drawing (also appended to <library>/_render/progress.log).
    -> {(job, file): True if pages.json was written, else False}"""
    logdir = os.path.join(cfg['library'], '_render')
    os.makedirs(os.path.join(logdir, 'args'), exist_ok=True)
    prog = os.path.join(logdir, 'progress.log')
    run_hidden = os.path.join(cfg['sd_markup'], 'run-hidden.ps1')
    render_py = os.path.join(cfg['sd_history'], 'render.py')
    q = queue.Queue()
    for t in sorted(todo, key=lambda t: -t[3]):          # biggest first, so the two workers finish together
        q.put((t, 0))
    lock = threading.Lock()
    done = [0]
    result = {}

    def say(msg):
        with lock:
            line = time.strftime('%H:%M:%S ') + msg
            log(line)
            open(prog, 'a', encoding='utf-8').write(line + '\n')

    def worker(w):
        desk = f'sdbrowse{w}'
        while True:
            try:
                (job, f, names, n), tries = q.get_nowait()
            except queue.Empty:
                return
            key = f'{job}__{f[:-5]}'.replace(' ', '_').replace('&', 'and')
            af, lf = os.path.join(logdir, 'args', key + '.txt'), os.path.join(logdir, 'args', key + '.log')
            src = os.path.join(cfg['sd_history'], '_mirror', job, f)
            lines = [render_py, src, plan.render_dir(job, f)] + (names or [])
            open(af, 'w', encoding='utf-8').write('\n'.join(lines) + '\n')
            t0 = time.time()
            r = subprocess.run(['powershell', '-NoProfile', '-ExecutionPolicy', 'Bypass', '-File', run_hidden, '-Log', lf,
                                '-ArgsFile', af, '-TimeoutSec', str(timeout), '-Desk', desk],
                               capture_output=True, text=True, encoding='utf-8', errors='replace',
                               creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0))
            out = r.stdout.strip().splitlines()
            ok = os.path.exists(os.path.join(plan.render_dir(job, f), 'pages.json'))
            with lock:
                result[(job, f)] = ok
            status = 'ok' if ok else ('TIMEOUT' if 'TIMEOUT' in r.stdout else 'FAIL')
            if not ok:
                with lock:
                    killed = kill_orphans()
                if killed:
                    out.append('orphan Visio cleanup: ' + ' '.join(killed))
                if tries < retries:
                    q.put(((job, f, names, n), tries + 1))
                    status += ' (requeued)'
            with lock:
                if ok or tries >= retries:
                    done[0] += 1
                k = done[0]
            say(f'[{k}/{len(todo)}] w{w} {status} {time.time() - t0:5.0f}s {n:3}p {job} / {f}' +
                ('' if ok else ' :: ' + ' | '.join(out[-6:])))

    ts = [threading.Thread(target=worker, args=(i + 1,)) for i in range(max(1, min(workers, MAX_VISIO, len(todo) or 1)))]
    for t in ts:
        t.start()
    for t in ts:
        t.join()
    say('ALL DONE')
    return result


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--dry-run', action='store_true')
    ap.add_argument('--workers', type=int, default=MAX_VISIO)
    ap.add_argument('--limit', type=int, default=0)
    ap.add_argument('--timeout', type=int, default=600, help='seconds per drawing before run-hidden kills it')
    ap.add_argument('--retries', type=int, default=1, help='times a failed drawing goes back in the queue')
    a = ap.parse_args()
    cfg = config.load()
    plan = coverage.Plan(cfg)
    todo = plan.render_todo()
    if a.limit:
        todo = todo[:a.limit]
    print(f'{len(todo)} drawings, {sum(t[3] for t in todo)} pages to render')
    if a.dry_run:
        for job, f, names, n in todo:
            print(f'  {n:3} {"(named pages)" if names else "(all)":13} {job} / {f}')
        return
    render(cfg, plan, todo, a.workers, a.timeout, a.retries, log=lambda m: print(m, flush=True))


if __name__ == '__main__':
    main()
