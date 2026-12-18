"""Refresh (#9): change detection, what gets redone, and the server's progress API. Synthetic folders only."""
import hashlib
import json
import os
import sys
import tempfile
import time
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, 'pipeline'))
import refresh  # noqa: E402
from submittals import refreshapi  # noqa: E402
from engine import build_index  # noqa: E402
from tests.fixtures import make_index, SPEC  # noqa: E402

T0 = 1_700_000_000          # a fixed file time


def load(path):
    with open(path, encoding='utf-8') as f:
        return json.load(f)


def write(path, text='x', mtime=T0):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, 'w', encoding='utf-8') as f:
        f.write(text)
    os.utime(path, (mtime, mtime))


def sha(p):
    with open(p, 'rb') as f:
        return hashlib.sha1(f.read()).hexdigest()


def snapshot(folder):
    """{rel path: (size, mtime_ns, sha1)} of every file and the folder list: to prove nothing changed there"""
    out = {}
    for root, dirs, files in os.walk(folder):
        out[os.path.relpath(root, folder) + '/'] = None
        for f in files:
            p = os.path.join(root, f)
            st = os.stat(p)
            out[os.path.relpath(p, folder)] = (st.st_size, st.st_mtime_ns, sha(p))
    return out


# stand-ins for the existing index / render tools (sd_history), same entry points
FAKE_INDEX_VSDX = '''
import json
CALLS = []
def index_file(path):
    CALLS.append(path)
    pages = json.load(open(path, encoding='utf-8'))
    return dict(pages=[dict(id=str(i + 1), name=n, background=False, shapes=[{"id": "1", "text": n}]) for i, n in enumerate(pages)])
'''
FAKE_JOBS_META = '''
import json, os
HERE = None
def main():
    jobs = json.load(open(os.path.join(HERE, 'jobs.json')))
    json.dump({j: {"JobNumber": ""} for j, v in jobs.items() if v['include']}, open(os.path.join(HERE, 'out', 'jobs_meta.json'), 'w'))
    print('table')
'''


class Setup(unittest.TestCase):
    """source/<job>/*.vsdx (drawings are JSON page-name lists the fake indexer reads), sd_history with jobs.json,
    qc.json, _mirror copies and idx; library."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        t = self.tmp.name
        self.src, self.H, self.lib = (os.path.join(t, x) for x in ('source', 'history', 'library'))
        self.cfg = dict(source_root=self.src, sd_history=self.H, library=self.lib, sd_markup=t,
                        jobs_dir=os.path.join(self.lib, 'jobs'))
        for d in (self.src, self.lib, os.path.join(self.H, 'idx'), os.path.join(self.H, 'out')):
            os.makedirs(d, exist_ok=True)
        write(os.path.join(self.H, 'index_vsdx.py'), FAKE_INDEX_VSDX)
        write(os.path.join(self.H, 'jobs_meta.py'), FAKE_JOBS_META)
        write(os.path.join(self.H, 'qc.json'), json.dumps({'exclude_files': []}))
        # Job A: built before, three drawings; Training Job: left out on purpose; Draft Job: no issued submittal
        drawings = {'01 - Submittal Drawing.vsdx': ['Cover', 'Table of Contents', 'BOM'],
                    '02 - Plant.vsdx': ['Plant 1', 'Plant 2'], '03 - AHU.vsdx': ['AHU-1']}
        jobs = {'Job A': dict(include=True, reason='', vsdx=sorted(drawings), subs=['Job A_Submittal.pdf']),
                'Training Job': dict(include=False, reason='training folder', vsdx=['01 - X.vsdx'], subs=[]),
                'Draft Job': dict(include=False, reason='no issued submittal', vsdx=['01 - Y.vsdx'], subs=[])}
        write(os.path.join(self.H, 'jobs.json'), json.dumps(jobs))
        idx = dict(job='Job A', files={})
        for f, pages in drawings.items():
            body = json.dumps(pages)
            write(os.path.join(self.src, 'Job A', f), body)
            write(os.path.join(self.H, '_mirror', 'Job A', f), body)          # copy2 keeps the time: equal
            idx['files'][f] = dict(pages=[dict(id=str(i + 1), name=n, background=False, shapes=[]) for i, n in enumerate(pages)])
            os.makedirs(os.path.join(self.H, 'render', 'Job A', f[:-5]))
            write(os.path.join(self.H, 'render', 'Job A', f[:-5], 'pages.json'), '[]')
        write(os.path.join(self.H, 'idx', 'Job A.json'), json.dumps(idx))
        write(os.path.join(self.src, 'Job A', 'Submittals', 'Job A_Submittal.pdf'))
        write(os.path.join(self.src, 'Job A', '~$02 - Plant.vsdx'))                 # Visio lock file: ignored
        write(os.path.join(self.src, 'Job A', 'notes.txt'))
        write(os.path.join(self.src, 'Training Job', '01 - X.vsdx'), '["X"]')
        write(os.path.join(self.src, 'Draft Job', '01 - Y.vsdx'), '["Y 1", "Y 2"]')
        os.makedirs(os.path.join(self.src, 'Empty Folder', 'Worksheets'))

    def tearDown(self):
        self.tmp.cleanup()

    def touch(self, job, f, dt=3600):
        p = os.path.join(self.src, job, f)
        st = os.stat(p)
        os.utime(p, (st.st_atime, st.st_mtime + dt))

    def plan(self, **kw):
        return refresh.make_plan(self.cfg, **kw)


class DiffTest(unittest.TestCase):
    def test_states(self):
        src = {'a.vsdx': (10, T0), 'b.vsdx': (10, T0 + 60), 'c.vsdx': (11, T0), 'd.vsdx': (10, T0 + 1.5), 'n.vsdx': (1, T0)}
        loc = {'a.vsdx': (10, T0), 'b.vsdx': (10, T0), 'c.vsdx': (10, T0), 'd.vsdx': (10, T0), 'gone.vsdx': (1, T0)}
        d = refresh.diff_drawings(src, loc)
        self.assertEqual(d, dict(new=['n.vsdx'], changed=['b.vsdx', 'c.vsdx'], removed=['gone.vsdx'],
                                 same=['a.vsdx', 'd.vsdx']))

    def test_older_source_counts_as_changed(self):
        d = refresh.diff_drawings({'a.vsdx': (10, T0 - 600)}, {'a.vsdx': (10, T0)})
        self.assertEqual(d['changed'], ['a.vsdx'])

    def test_job_rule(self):
        self.assertEqual(refresh.job_rule(None), (True, ''))
        self.assertEqual(refresh.job_rule(dict(include=True, reason='')), (True, ''))
        self.assertEqual(refresh.job_rule(dict(include=False, reason=refresh.IN_PROGRESS)), (True, ''))
        self.assertEqual(refresh.job_rule(dict(include=False, reason='test')), (False, 'test'))


class PlanTest(Setup):
    def test_scan_source(self):
        s = refresh.scan_source(self.src)
        self.assertEqual(sorted(s), ['Draft Job', 'Job A', 'Training Job'])      # no drawings, no job
        self.assertEqual(sorted(s['Job A']['vsdx']), ['01 - Submittal Drawing.vsdx', '02 - Plant.vsdx', '03 - AHU.vsdx'])
        self.assertEqual(s['Job A']['subs'], ['Job A_Submittal.pdf'])
        self.assertEqual(s['Draft Job']['subs'], [])

    def test_nothing_changed(self):
        p = self.plan()
        by = {j['name']: j for j in p['jobs']}
        self.assertEqual(by['Job A']['state'], 'same')
        self.assertEqual(by['Training Job']['state'], 'excluded')
        self.assertEqual(by['Draft Job']['state'], 'new')            # in-progress jobs come in
        self.assertTrue(by['Draft Job']['in_progress'])
        self.assertEqual(p['totals']['drawings_changed'], 0)

    def test_touch_one_drawing(self):
        self.touch('Job A', '02 - Plant.vsdx')
        j = next(j for j in self.plan()['jobs'] if j['name'] == 'Job A')
        self.assertEqual(j['state'], 'changed')
        st = {r['file']: r['state'] for r in j['drawings']}
        self.assertEqual(st, {'01 - Submittal Drawing.vsdx': 'same', '02 - Plant.vsdx': 'changed', '03 - AHU.vsdx': 'same'})
        r = next(r for r in j['drawings'] if r['state'] == 'changed')
        self.assertTrue(r['source_saved'] > r['local_saved'])

    def test_new_and_removed_drawing(self):
        write(os.path.join(self.src, 'Job A', '04 - VAV.vsdx'), '["VAV"]')
        os.remove(os.path.join(self.src, 'Job A', '03 - AHU.vsdx'))
        j = next(j for j in self.plan()['jobs'] if j['name'] == 'Job A')
        st = {r['file']: r['state'] for r in j['drawings'] if r['state'] != 'same'}
        self.assertEqual(st, {'03 - AHU.vsdx': 'removed', '04 - VAV.vsdx': 'new'})

    def test_new_submittal_pdf_changes_job_only(self):
        write(os.path.join(self.src, 'Job A', 'Submittals', 'Job A_As-Built.pdf'))
        j = next(j for j in self.plan()['jobs'] if j['name'] == 'Job A')
        self.assertEqual(j['state'], 'changed')
        self.assertTrue(j['subs_changed'])
        self.assertTrue(all(r['state'] == 'same' for r in j['drawings']))

    def test_only(self):
        self.assertEqual([j['name'] for j in self.plan(only={'Job A'})['jobs']], ['Job A'])

    def test_dry_run_writes_nothing(self):
        self.touch('Job A', '02 - Plant.vsdx')
        before = snapshot(self.tmp.name)
        os.environ['SDB_CONFIG'] = cfgp = os.path.join(self.tmp.name, 'cfg.json')
        try:
            write(cfgp, json.dumps(dict(source_root=self.src, pipeline=dict(sd_history=self.H, sd_markup=self.tmp.name,
                                                                         library=self.lib))))
            before = snapshot(self.tmp.name)
            import contextlib, io
            with contextlib.redirect_stdout(io.StringIO()) as out:
                refresh.main(['--dry-run', '--json'])
        finally:
            del os.environ['SDB_CONFIG']
        self.assertEqual(snapshot(self.tmp.name), before)
        ev = [json.loads(x) for x in out.getvalue().splitlines()]
        self.assertEqual(ev[-1]['event'], 'summary')
        self.assertEqual(ev[-1]['totals']['drawings_changed'], 1)


class ApplyTest(Setup):
    """apply() with Visio and the builders stood in for: what is copied, read, rendered and rebuilt"""

    def steps(self, fail=()):
        calls = self.calls = dict(render=[], library=[], mates=[], index=[])

        def render(cfg, plan, items, workers=2, log=print):
            calls['render'].append([(j, f, n) for j, f, _, n in items])
            res = {}
            for job, f, names, n in items:
                ok = f not in fail
                if ok:
                    write(os.path.join(plan.render_dir(job, f), 'pages.json'), '[]')
                    write(os.path.join(plan.render_dir(job, f), 'new.svg'), '<svg/>')
                log(f"12:00:00 [1/1] w1 {'ok' if ok else 'FAIL'}    1s   {n}p {job} / {f}")
                res[(job, f)] = ok
            return res

        class Index:
            @staticmethod
            def load_prev(cfg):
                return {'jobs': []}

            @staticmethod
            def build(cfg, log=print, only=None, prev=None):
                calls['index'].append(sorted(only))
                return {}, []

            @staticmethod
            def write(cfg, idx, missing):
                pass
        return dict(render=render, library=lambda cfg, jobs, log=print: calls['library'].append(sorted(jobs)),
                    mates=lambda cfg, only=None, log=print: calls['mates'].append(sorted(only)), index=Index)

    def run_apply(self, only=None, fail=()):
        plan = self.plan(only=only)
        ev = []
        s = refresh.apply(self.cfg, plan, lambda e, **kw: ev.append((e, kw)), steps=self.steps(fail))
        return s, ev

    def test_touch_one_drawing_redoes_only_that(self):
        self.touch('Job A', '02 - Plant.vsdx')
        src_before = snapshot(self.src)
        idx_before = load(os.path.join(self.H, 'idx', 'Job A.json'))
        s, ev = self.run_apply(only={'Job A'})
        self.assertEqual(snapshot(self.src), src_before)                       # source folders untouched
        self.assertEqual(s['drawings_copied'], ['Job A / 02 - Plant.vsdx'])
        self.assertEqual(self.calls['render'], [[('Job A', '02 - Plant.vsdx', 2)]])
        self.assertEqual(self.calls['library'], [['Job A']])
        self.assertEqual(self.calls['mates'], [['Job A']])
        self.assertEqual(self.calls['index'], [['Job A']])
        self.assertEqual(s['rendered'], [dict(drawing='Job A / 02 - Plant.vsdx', pages=2)])
        idx = load(os.path.join(self.H, 'idx', 'Job A.json'))
        for f in ('01 - Submittal Drawing.vsdx', '03 - AHU.vsdx'):                   # not read again
            self.assertEqual(idx['files'][f], idx_before['files'][f])
        self.assertEqual(idx['files']['02 - Plant.vsdx']['pages'][0]['shapes'], [{'id': '1', 'text': 'Plant 1'}])
        # the copy now matches: a second compare finds nothing
        self.assertEqual(next(j for j in self.plan()['jobs'] if j['name'] == 'Job A')['state'], 'same')
        self.assertFalse(os.path.exists(os.path.join(self.H, 'render', 'Job A', '02 - Plant.prev')))
        self.assertIn('render', [kw.get('step') for e, kw in ev])

    def test_nothing_changed_does_nothing(self):
        s, ev = self.run_apply(only={'Job A'})
        self.assertEqual(self.calls['render'], [])
        self.assertEqual(self.calls['library'], [])
        self.assertEqual(s['drawings_copied'], [])

    def test_new_in_progress_job(self):
        s, _ = self.run_apply(only={'Draft Job'})
        self.assertEqual(s['jobs_new'], ['Draft Job'])
        self.assertEqual(self.calls['render'], [[('Draft Job', '01 - Y.vsdx', 2)]])
        jobs = load(os.path.join(self.H, 'jobs.json'))
        self.assertTrue(jobs['Draft Job']['include'])
        self.assertTrue(jobs['Draft Job']['in_progress'])
        self.assertFalse(jobs['Training Job']['include'])
        self.assertIn('Draft Job', load(os.path.join(self.H, 'out', 'jobs_meta.json')))

    def test_submittal_template_pages_not_rendered(self):
        self.touch('Job A', '01 - Submittal Drawing.vsdx')
        self.run_apply(only={'Job A'})
        self.assertEqual(self.calls['render'], [[('Job A', '01 - Submittal Drawing.vsdx', 2)]])   # TOC skipped

    def test_failed_render_keeps_old_sheets(self):
        rdir = os.path.join(self.H, 'render', 'Job A', '03 - AHU')
        write(os.path.join(rdir, '1.svg'), '<svg>old</svg>')
        self.touch('Job A', '03 - AHU.vsdx')
        s, _ = self.run_apply(only={'Job A'}, fail={'03 - AHU.vsdx'})
        self.assertEqual(s['render_failed'], ['Job A / 03 - AHU.vsdx'])
        self.assertEqual(sha(os.path.join(rdir, '1.svg')), hashlib.sha1(b'<svg>old</svg>').hexdigest())
        self.assertFalse(os.path.exists(rdir + '.prev'))

    def test_removed_drawing_moves_aside(self):
        os.remove(os.path.join(self.src, 'Job A', '03 - AHU.vsdx'))
        s, _ = self.run_apply(only={'Job A'})
        self.assertEqual(s['drawings_removed'], ['Job A / 03 - AHU.vsdx'])
        self.assertTrue(os.path.exists(os.path.join(self.H, '_mirror_removed', 'Job A', '03 - AHU.vsdx')))
        idx = load(os.path.join(self.H, 'idx', 'Job A.json'))
        self.assertNotIn('03 - AHU.vsdx', idx['files'])
        self.assertEqual(self.calls['render'], [])
        self.assertEqual(self.calls['library'], [['Job A']])

    def test_lock(self):
        with refresh.Lock(self.lib):
            with self.assertRaises(SystemExit):
                with refresh.Lock(self.lib):
                    pass
        with refresh.Lock(self.lib):        # released
            pass


class IndexReuseTest(unittest.TestCase):
    def test_only_named_jobs_are_read_again(self):
        prev = make_index(SPEC)
        jobs = [dict(id=j['id'], name=j['name'], source='library',
                     sections=[dict(file=s['file'], label=s['label'],
                                    sheets=[dict(key=x['key'], page_id=x['page_id'], name=x['name'], number='',
                                                 label=x['label']) for x in s['sheets']]) for s in j['sections']])
                for j in prev['jobs']]
        orig = build_index.sheets.all_jobs
        build_index.sheets.all_jobs = lambda cfg: [json.loads(json.dumps(j)) for j in jobs]
        try:
            idx, missing = build_index.build(dict(sd_history=tempfile.gettempdir(), library=''), log=lambda m: None,
                                             only={'Job B'}, prev=prev)
        finally:
            build_index.sheets.all_jobs = orig
        by = {j['name']: j for j in idx['jobs']}
        self.assertEqual([j['name'] for j in idx['jobs']], ['Job A', 'Job B', 'Job C'])
        self.assertEqual(idx['stats']['reused_jobs'], 2)
        # Job B was read again (no raw renders here: its sheets are missing); A and C kept their text
        self.assertEqual({j for j, _, _ in missing}, {'Job B'})
        for name in ('Job A', 'Job C'):
            a, b = by[name]['s']
            old = next(j for j in prev['jobs'] if j['name'] == name)
            self.assertEqual(idx['shapes'][a:b], prev['shapes'][old['s'][0]:old['s'][1]])
            for sec in by[name]['sections']:
                for sh in sec['sheets']:
                    self.assertTrue(a <= sh['s'][0] <= sh['s'][1] <= b)
        self.assertEqual(by['Job B']['s'][0], by['Job B']['s'][1])


class ApiTest(unittest.TestCase):
    STUB = r'''
import json, sys, time
dry = '--dry-run' in sys.argv
print(json.dumps(dict(event='step', step='compare', msg='src')), flush=True)
print(json.dumps(dict(event='plan', jobs=[], totals=dict(drawings_changed=1))), flush=True)
time.sleep(0.4)
if not dry:
    print(json.dumps(dict(event='step', step='render', i=1, n=1, msg='ok')), flush=True)
print(json.dumps(dict(event='summary', dry_run=dry, totals={})), flush=True)
'''

    def wait(self, r):
        for _ in range(100):
            if r.status()['state'] != 'running':
                return r.status()
            time.sleep(0.05)
        self.fail('still running')

    def test_progress(self):
        with tempfile.TemporaryDirectory() as t:
            stub = os.path.join(t, 'stub.py')
            write(stub, self.STUB)
            r = refreshapi.Refresh(sys.executable, os.path.join(t, 'cfg.json'), argv=[sys.executable, '-I', stub])
            body, code = r.start(True)
            self.assertEqual(code, 202)
            self.assertEqual(r.start(False)[1], 409)                     # one at a time
            s = self.wait(r)
            self.assertEqual(s['state'], 'done')
            self.assertTrue(s['dry_run'])
            self.assertEqual(s['plan']['totals']['drawings_changed'], 1)
            body, code = r.start(False)
            s = self.wait(r)
            self.assertEqual((s['state'], s['dry_run'], s['step']['step']), ('done', False, 'render'))

    def test_failure(self):
        with tempfile.TemporaryDirectory() as t:
            stub = os.path.join(t, 'stub.py')
            write(stub, 'import sys\nsys.exit("source_root is not a folder")\n')
            r = refreshapi.Refresh(sys.executable, os.path.join(t, 'cfg.json'), argv=[sys.executable, '-I', stub])
            r.start(True)
            s = self.wait(r)
            self.assertEqual(s['state'], 'error')
            self.assertIn('source_root', s['error'])


if __name__ == '__main__':
    unittest.main()
