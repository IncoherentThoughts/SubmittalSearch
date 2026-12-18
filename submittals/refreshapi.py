"""Refresh button backend: runs pipeline/refresh.py as a child process and keeps its progress for the page.

Routes (dispatched from submittals/routes.py)
  GET  /api/refresh             {state: idle|running|done|error, dry_run, started, finished, step, plan, summary,
                                 log: [last lines], error}
  POST /api/refresh?dry_run=1   compare only (fast, writes nothing); without dry_run: refresh what changed.
                                409 while one is running.
Manual only: nothing here runs on a timer. One refresh at a time (refresh.py also takes a lock file).
The child gets SDB_CONFIG = the server's config file, so a scratch config refreshes a scratch library.
"""
import json, os, subprocess, threading, time

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))   # the repo root: refresh.py runs from there
SCRIPT = os.path.join(HERE, 'pipeline', 'refresh.py')
LOG_LINES = 200


class Refresh:
    def __init__(self, python, config_path, argv=None):
        self.python, self.config_path = python, config_path
        self.argv = argv or [python, '-I', SCRIPT, '--json']     # tests swap in a stand-in script
        self.lock = threading.Lock()
        self.st = dict(state='idle', dry_run=None, started=None, finished=None, step=None, plan=None, summary=None,
                       log=[], error=None)

    def status(self):
        with self.lock:
            return json.loads(json.dumps(self.st))

    def start(self, dry_run):
        """-> (body, http code)"""
        with self.lock:
            if self.st['state'] == 'running':
                return dict(self.st, log=self.st['log'][-20:]), 409
            plan = self.st['plan'] if not dry_run else None      # a real run keeps the last check's list on show
            self.st = dict(state='running', dry_run=bool(dry_run), started=time.strftime('%Y-%m-%dT%H:%M:%S'),
                           finished=None, step=dict(step='start', msg='starting'), plan=plan, summary=None, log=[],
                           error=None)
        threading.Thread(target=self._run, args=(bool(dry_run),), daemon=True).start()
        return self.status(), 202

    def _event(self, e):
        ev = e.pop('event', '')
        with self.lock:
            if ev == 'plan':
                self.st['plan'] = e
            elif ev == 'step':
                self.st['step'] = e
                self._log(f"{e.get('step')}: {e.get('msg', '')}")
            elif ev == 'summary':
                self.st['summary'] = e
            else:
                self._log(f"{ev}: {e.get('msg', '')}")

    def _log(self, line):
        self.st['log'].append(line)
        del self.st['log'][:-LOG_LINES]

    def _run(self, dry_run):
        env = dict(os.environ, SDB_CONFIG=self.config_path)
        args = self.argv + (['--dry-run'] if dry_run else [])
        err = []
        try:
            p = subprocess.Popen(args, cwd=HERE, env=env, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
                                 encoding='utf-8', errors='replace',
                                 creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0))
            t = threading.Thread(target=lambda: err.extend(p.stderr), daemon=True)
            t.start()
            for line in p.stdout:
                line = line.strip()
                if not line:
                    continue
                try:
                    self._event(json.loads(line))
                except ValueError:
                    with self.lock:
                        self._log(line)
            code = p.wait()
            t.join(5)
        except OSError as e:
            code, err = -1, [str(e)]
        with self.lock:
            self.st['finished'] = time.strftime('%Y-%m-%dT%H:%M:%S')
            if code == 0 and self.st['summary'] is not None:
                self.st['state'] = 'done'
            else:
                self.st['state'] = 'error'
                tail = ''.join(err).strip().splitlines()
                self.st['error'] = (tail[-1] if tail else f'exit {code}')
                for x in tail[-15:]:
                    self._log(x)
