"""Estimates: upload, storage and the home list (DESIGN.md › Estimating › Getting estimates in, Several documents per
job, Estimator). Standard library only.

Storage, all under <data_dir>/estimating/ (never anywhere else):
  estimates/<id>/source.xlsx|xlsm   the uploaded workbook, untouched
  estimates/<id>/parsed.json        estimating.workbook.parse() of it
  estimates/<id>/state.json         {id, file, ext, size, uploaded, job, type, of, estimator, checks, overrides, comments}
  trash/<id>-<stamp>/               a deleted estimate's folder, moved whole (recoverable by hand)
Opening a workbook in Excel (Store.open_copy) never opens source.xlsx|xlsm itself: it copies it, read-only and under
the name it was uploaded with, to <temp>/SubmittalSearch-estimates/<id>/, so Excel can't save over the stored copy.
Ids are made here (16 hex digits), never taken from a client; every path goes through web.inside().

state.json
  job        {id, number, name} of a library job (<data_dir>/jobs/index.json), or null: "No job yet"
  type       'base' | 'revision' | 'change'
  of         a revision's estimate: the id of the document it revises (same job), else null
  estimator  the confirmed estimator ('' when none): the old template's ESTIMATOR cell at upload, else blank; the
             file's author is only offered as a suggestion (E17)
  checks     {row id: true} for every checked row (point or device; ids from workbook.parse, equipment + row name),
             set through Store.check (the viewer, #101)
  overrides / comments   overrides and comments (#102): the model is estimating/overrides.py, written through
             Store.change; progress counts the overridden rows (added rows in, removed rows out)
  recheck    {row id: revision id}: a checked row that revision changed, unchecked again (#103); cleared when checked
  carry      a revision's carry-over report (#103, estimating/revisions.py › carry), plus `from`: the document it revised

One checklist per chain (#103, E19): Base and its revisions share checks, overrides, comments and recheck, stored once
in the state.json of the chain's root (owner(): follow `of` while it names a Base or revision of the job), keyed by row
id. Every read and write of an estimate goes to its owner's state; a revision's own copy of those keys stays empty.
A change order is its own owner (its own checks). Adding a revision runs revisions.carry on the shared state; a
document filed as a revision later (update) has its own checklist merged in first; one leaving a chain, or left at the
root when the Base is deleted, starts with a copy of it.

Rules kept here (tested in tests/test_estimates_api.py)
  default_type   Base when the job has no document yet, else Revision of its newest document (E11)
  match_job      the library job a file names: a job number in the file name, else the job whose name the project name
                 (or the file name) holds whole; nothing when it is not one job
  labels         Base, R1, R2… (revisions in upload order), CO1, CO2… (change orders in upload order)
  progress       checked rows per block and per document; a Not priced block counts only once something in it is
                 checked (the viewer, ui/estimating/estimates/viewer.js, shows the same numbers); a job's overall
                 progress counts the newest of Base and its revisions once, plus its change orders (revisions.current)
  for_job        a job's estimator and Base link for the Jobs panel, by library id or job number (E17)
"""
import datetime, io, json, os, re, secrets, shutil, stat, tempfile, threading, time
from email.parser import BytesParser
from email.policy import HTTP

from web import inside
from . import overrides, revisions, workbook

ID_RE = re.compile(r'^[0-9a-f]{16}$')
EXTS = ('.xlsx', '.xlsm')
MAX_BYTES = 25 * 1024 * 1024          # one workbook; real estimates are a few MB at most
TYPES = ('base', 'revision', 'change')
NUMBER_RE = re.compile(r'(?<!\d)(\d{4}-\d{5})(?!\d)')
JOB_KEY_RE = re.compile(r'^[A-Za-z0-9][A-Za-z0-9-]{0,39}$')    # a library id or a job number (Store.for_job)


class Refused(Exception):
    """A request the API turns down: (HTTP status, error code, message for the page)."""

    def __init__(self, status, code, msg):
        super().__init__(msg)
        self.status, self.code, self.msg = status, code, msg


# ---- small helpers ---------------------------------------------------------------------------------------------------

def _read_json(path):
    try:
        with open(path, encoding='utf-8') as f:
            return json.load(f)
    except (OSError, ValueError):
        return None


def _write_json(path, obj):
    tmp = path + '.tmp'
    with open(tmp, 'w', encoding='utf-8') as f:
        json.dump(obj, f, ensure_ascii=False, indent=1)
    os.replace(tmp, path)


def _words(s):
    return re.findall(r'[a-z0-9]+', (s or '').casefold())


def _now():
    """Local time to the microsecond, so documents added in the same second still keep their order."""
    return datetime.datetime.now().isoformat(timespec='microseconds')


def safe_name(name):
    """The file name a client sent, as a plain base name (no folders), for display only."""
    name = re.split(r'[\\/]', name or '')[-1].strip()
    name = re.sub(r'[\x00-\x1f]', '', name)
    return name[:200]


# ---- the job library (read-only; the same index the Jobs tab reads) --------------------------------------------------

class Library:
    def __init__(self, data_dir):
        self.path = os.path.join(data_dir, 'jobs', 'index.json')
        self._cache = (None, [])
        self._lock = threading.Lock()

    def jobs(self):
        """[{id, number, name, first_issued}] from <data_dir>/jobs/index.json, cached until it changes."""
        try:
            mt = os.path.getmtime(self.path)
        except OSError:
            return []
        with self._lock:
            if self._cache[0] == mt:
                return self._cache[1]
        raw = _read_json(self.path)
        out = []
        for j in raw if isinstance(raw, list) else []:
            if isinstance(j, dict) and isinstance(j.get('id'), str) and j.get('name'):
                out.append(dict(id=j['id'], number=str(j.get('number') or ''), name=str(j['name']),
                                first_issued=str(j.get('first_issued') or '')))
        with self._lock:
            self._cache = (mt, out)
        return out

    def get(self, job_id):
        return next((j for j in self.jobs() if j['id'] == job_id), None)


def match_job(jobs, file_name, project=None):
    """The library job a workbook names, or None. A job number in the file name wins; else the job whose name's words
    all appear, in order, in the project name (else the file name); the longest such name, and only when one job has it."""
    for m in NUMBER_RE.findall(file_name or ''):
        hits = [j for j in jobs if j.get('number') == m]
        if len(hits) == 1:
            return hits[0]
    for text in (project, os.path.splitext(file_name or '')[0]):
        words = ' %s ' % ' '.join(_words(text))
        if not words.strip():
            continue
        best, n = [], 0
        for j in jobs:
            jw = _words(j.get('name'))
            if len(jw) < 2 and words.strip() != ' '.join(jw):
                continue                                  # one-word names match only exactly
            if jw and (' %s ' % ' '.join(jw)) in words:
                if len(jw) > n:
                    best, n = [j], len(jw)
                elif len(jw) == n:
                    best.append(j)
        if len(best) == 1:
            return best[0]
    return None


def default_type(docs):
    """(type, of) for a new document of a job whose current documents are docs (state dicts): Base when it has none
    (or no Base), else Revision of its newest document that is not a change order."""
    if not any(d.get('type') == 'base' for d in docs):
        return 'base', None
    chain = [d for d in docs if d.get('type') in ('base', 'revision')]
    newest = max(chain, key=lambda d: (d.get('uploaded') or '', d.get('id')))
    return 'revision', newest['id']


def labels(docs):
    """{id: 'Base' | 'R1'… | 'CO1'…} for one job's documents, numbered in upload order."""
    out, r, co = {}, 0, 0
    for d in sorted(docs, key=lambda d: (d.get('uploaded') or '', d.get('id'))):
        if d.get('type') == 'base':
            out[d['id']] = 'Base'
        elif d.get('type') == 'revision':
            r += 1
            out[d['id']] = 'R%d' % r
        else:
            co += 1
            out[d['id']] = 'CO%d' % co
    return out


def block_rows(block):
    """The ids of a block's checkable rows: its points, then its device list (rows marked Removed left out)."""
    return [r['id'] for r in block.get('points', []) + block.get('devices', []) if not r.get('removed')]


def progress(parsed, checks):
    """Checked rows of one document (E21): {blocks: {block id: [checked, rows, counted]}, checked, rows}.
    A Not priced block is left out of the totals unless something in it is checked; checks of rows the workbook no
    longer has are ignored."""
    checks = checks or {}
    out, done, total = {}, 0, 0
    for b in (parsed or {}).get('blocks', []):
        ids = block_rows(b)
        c = sum(1 for i in ids if checks.get(i))
        counted = not b.get('not_priced') or c > 0
        out[b['id']] = [c, len(ids), counted]
        if counted:
            done, total = done + c, total + len(ids)
    return dict(blocks=out, checked=done, rows=total)


def parse_multipart(content_type, body):
    """-> ({field: str}, [(field, file name, bytes)]) of a multipart/form-data body."""
    if not (content_type or '').lower().startswith('multipart/form-data'):
        raise Refused(415, 'not-multipart', 'Send the file as multipart/form-data.')
    msg = BytesParser(policy=HTTP).parsebytes(b'Content-Type: ' + content_type.encode('latin-1') + b'\r\n\r\n' + body)
    if not msg.is_multipart():
        raise Refused(400, 'bad-request', 'The upload could not be read.')
    fields, files = {}, []
    for part in msg.iter_parts():
        name = part.get_param('name', header='content-disposition')
        if not name:
            continue
        data = part.get_payload(decode=True) or b''
        fname = part.get_filename()
        if fname is not None:
            files.append((name, fname, data))
        else:
            fields[name] = data.decode('utf-8', 'replace')
    return fields, files


# ---- the store -------------------------------------------------------------------------------------------------------

class Store:
    def __init__(self, data_dir):
        self.root = os.path.join(data_dir, 'estimating')
        self.dir = os.path.join(self.root, 'estimates')
        self.trash = os.path.join(self.root, 'trash')
        self.library = Library(data_dir)
        self.lock = threading.RLock()

    # paths: only ever an id this server made, and always inside the estimates folder
    def folder(self, eid):
        if not isinstance(eid, str) or not ID_RE.match(eid):
            return None
        return inside(self.dir, eid)

    def _new_id(self):
        while True:
            eid = secrets.token_hex(8)
            if not os.path.exists(os.path.join(self.dir, eid)):
                return eid

    def states(self):
        """Every stored estimate's state, newest upload first."""
        out = []
        try:
            names = os.listdir(self.dir)
        except OSError:
            return out
        for n in names:
            f = self.folder(n)
            st = _read_json(os.path.join(f, 'state.json')) if f else None
            if isinstance(st, dict) and st.get('id') == n:
                out.append(st)
        out.sort(key=lambda s: (s.get('uploaded') or '', s['id']), reverse=True)
        return out

    def state(self, eid):
        f = self.folder(eid)
        st = _read_json(os.path.join(f, 'state.json')) if f else None
        return st if isinstance(st, dict) and st.get('id') == eid else None

    def parsed(self, eid):
        f = self.folder(eid)
        return _read_json(os.path.join(f, 'parsed.json')) if f else None

    def _save(self, st):
        _write_json(os.path.join(self.folder(st['id']), 'state.json'), st)

    # ---- one checklist per chain (#103) ----
    def owner(self, st, by_id=None):
        """The state holding st's checklist: the root of its Base / revision chain (st itself for a Base, a change order
        or a revision whose chain is broken). by_id: {id: state} to look in instead of reading each from disk."""
        get = by_id.get if by_id is not None else self.state
        cur, seen = st, {st['id']}
        while cur.get('type') == 'revision' and cur.get('of') and cur['of'] not in seen:
            nxt = get(cur['of'])
            if not nxt or nxt.get('type') not in ('base', 'revision'):
                break
            seen.add(nxt['id'])
            cur = nxt
        return cur

    def base_of(self, st, docs=None):
        """The Base state of st's job (the oldest one), or None."""
        job = st.get('job')
        docs = docs if docs is not None else (self._docs(job['id']) if job else [])
        bases = sorted((d for d in docs if d.get('type') == 'base'), key=lambda d: (d.get('uploaded') or '', d['id']))
        return bases[0] if bases else None

    def compare(self, st, docs=None):
        """A revision's or change order's differences from its job's Base (revisions.diff) plus {base: its id}; None for
        a Base, or when the job has none."""
        if st.get('type') == 'base':
            return None
        base = self.base_of(st, docs)
        if not base:
            return None
        out = revisions.diff(self.parsed(base['id']) or {}, self.parsed(st['id']) or {})
        out['base'] = base['id']
        return out

    def _carry(self, st, sh):
        """Run the carry-over for revision st onto its chain's shared state sh; both saved."""
        prev = self.parsed(st.get('of')) or {}
        base = self.base_of(st)
        names = (self.parsed(base['id']) or {},) if base else ()
        rep = revisions.carry(sh, prev, self.parsed(st['id']) or {}, st['id'], names)
        rep['from'] = st.get('of')
        st['carry'] = rep
        self._save(sh)
        self._save(st)
        return rep

    # ---- reading a workbook ----
    @staticmethod
    def check_file(file_name, data):
        """-> (extension, parsed) of an uploaded workbook, or Refused."""
        ext = os.path.splitext(file_name or '')[1].lower()
        if ext not in EXTS:
            raise Refused(415, 'not-a-workbook', 'Only .xlsx and .xlsm estimate workbooks can be added.')
        if len(data) > MAX_BYTES:
            raise Refused(413, 'too-large', 'The file is over %d MB.' % (MAX_BYTES // (1024 * 1024)))
        if not data:
            raise Refused(400, 'empty', 'The file is empty.')
        try:
            return ext, workbook.parse(io.BytesIO(data))
        except workbook.WorkbookError as e:
            raise Refused(422, 'unreadable', 'Not an estimate workbook this app reads: %s.' % e) from None
        except Exception:                            # a damaged package the zip / xml readers choke on
            raise Refused(422, 'unreadable', 'Not an estimate workbook this app reads.') from None

    def preview(self, file_name, data):
        """What the drop zone's row prefills, without storing anything: the parse summary, the job the file names and
        the default type for that job."""
        _, p = self.check_file(file_name, data)
        job = match_job(self.library.jobs(), safe_name(file_name), p.get('project'))
        typ, of = default_type(self._docs(job['id'])) if job else ('base', None)
        return dict(file=safe_name(file_name), template=p['template'], project=p.get('project'),
                    estimator=p.get('estimator'), author=p.get('author'), blocks=len(p['blocks']),
                    points=sum(len(b['points']) for b in p['blocks']),
                    job=self._job_ref(job) if job else None, type=typ, of=of)

    # ---- writes ----
    def _docs(self, job_id):
        return [s for s in self.states() if (s.get('job') or {}).get('id') == job_id]

    @staticmethod
    def _job_ref(j):
        return dict(id=j['id'], number=j.get('number', ''), name=j.get('name', ''))

    def _resolve(self, eid, job_id, typ, of):
        """Check job / type / of for estimate eid (None while adding) -> (job ref | None, type, of)."""
        if job_id in (None, ''):
            job = None
        else:
            j = self.library.get(job_id) if isinstance(job_id, str) else None
            if j is None:
                raise Refused(400, 'unknown-job', 'That job is not in the library.')
            job = self._job_ref(j)
        docs = [d for d in self._docs(job['id']) if d['id'] != eid] if job else []
        if typ in (None, ''):
            typ, of = default_type(docs) if job else ('base', None)
        if typ not in TYPES:
            raise Refused(400, 'bad-type', 'Type is base, revision or change.')
        if typ == 'revision':
            if not job:
                raise Refused(400, 'bad-type', 'A revision needs a job.')
            if of in (None, ''):
                of = default_type(docs)[1]
            if of is None or not any(d['id'] == of and d.get('type') in ('base', 'revision') for d in docs):
                raise Refused(400, 'bad-of', 'A revision revises the Base or a revision of the same job.')
        else:
            of = None
        return job, typ, of

    def add(self, file_name, data, job_id=None, typ=None, of=None, estimator=None):
        ext, parsed = self.check_file(file_name, data)
        with self.lock:
            job, typ, of = self._resolve(None, job_id, typ, of)
            os.makedirs(self.dir, exist_ok=True)
            eid = self._new_id()
            final = self.folder(eid)
            tmp = inside(self.dir, '.new-' + eid)
            if not final or not tmp:
                raise Refused(500, 'path', 'Storage path refused.')
            os.makedirs(tmp)
            try:
                with open(os.path.join(tmp, 'source' + ext), 'wb') as f:
                    f.write(data)
                _write_json(os.path.join(tmp, 'parsed.json'), parsed)
                est = estimator if isinstance(estimator, str) else (parsed.get('estimator') or '')
                st = dict(id=eid, file=safe_name(file_name), ext=ext, size=len(data), uploaded=_now(), job=job,
                          type=typ, of=of, estimator=est.strip()[:120], checks={}, overrides={}, comments=[])
                _write_json(os.path.join(tmp, 'state.json'), st)
                os.replace(tmp, final)
            except BaseException:
                shutil.rmtree(tmp, ignore_errors=True)
                raise
            rep = None
            if typ == 'revision':                      # its chain's checklist carries over onto it (#103)
                st = self.state(eid)
                sh = self.owner(st)
                if sh['id'] != eid:
                    rep = self._carry(st, sh)
        out = self.summary(eid)
        if rep is not None:
            out['carry'] = rep
        return out

    def update(self, eid, body):
        """Set job / type / of / estimator of one estimate (only the keys body has)."""
        if not isinstance(body, dict) or not set(body) <= {'job', 'type', 'of', 'estimator'}:
            raise Refused(400, 'bad-request', 'Only job, type, of and estimator can be set.')
        with self.lock:
            st = self.state(eid)
            if st is None:
                raise Refused(404, 'not-found', 'No such estimate.')
            if 'estimator' in body:
                if not isinstance(body['estimator'], str):
                    raise Refused(400, 'bad-request', 'Estimator is text.')
                st['estimator'] = body['estimator'].strip()[:120]
            if {'job', 'type', 'of'} & set(body):
                job_id = body['job'] if 'job' in body else (st.get('job') or {}).get('id')
                if job_id is not None and not isinstance(job_id, str):
                    raise Refused(400, 'unknown-job', 'That job is not in the library.')
                moved = 'job' in body and job_id != (st.get('job') or {}).get('id')
                typ = body.get('type', None if moved else st.get('type'))
                of = body.get('of', None if moved or 'type' in body else st.get('of'))
                was = self.owner(st)
                st['job'], st['type'], st['of'] = self._resolve(eid, job_id, typ, of)
                now = self.owner(st)
                if was['id'] != now['id']:
                    if was['id'] == eid:               # joins a chain: its own checklist folds into the chain's
                        revisions.merge(now, st)
                        self._carry(st, now)
                    elif now['id'] == eid:             # leaves a chain: starts with a copy of the chain's checklist
                        st.update(json.loads(json.dumps({k: was.get(k) for k in revisions.SHARED})))
                        revisions.norm(st)
                        st.pop('carry', None)
                    else:                              # from one chain to another: the new chain's checklist applies
                        self._carry(st, now)
            self._save(st)
        return self.summary(eid)

    def delete(self, eid):
        """Move the estimate's folder to estimating/trash/ (recoverable by hand)."""
        with self.lock:
            src = self.folder(eid)
            st = self.state(eid)
            if not src or st is None:
                raise Refused(404, 'not-found', 'No such estimate.')
            os.makedirs(self.trash, exist_ok=True)
            dst = inside(self.trash, '%s-%s' % (eid, time.strftime('%Y%m%d-%H%M%S')))
            if not dst or os.path.exists(dst):
                raise Refused(409, 'busy', 'Try again.')
            by_id = {s['id']: s for s in self.states()}
            heirs = [s for s in by_id.values() if s['id'] != eid and self.owner(s, by_id)['id'] == eid]
            shutil.move(src, dst)
            # revisions whose checklist lived in the deleted document: each chain left keeps a copy at its new root
            by_id.pop(eid, None)
            for root in {self.owner(s, by_id)['id'] for s in heirs}:
                r = by_id[root]
                r.update(json.loads(json.dumps({k: st.get(k) for k in revisions.SHARED})))
                revisions.norm(r)
                self._save(r)
        return dict(ok=True, id=eid)

    # ---- reads for the page ----
    def summary(self, eid, st=None, label=None, by_id=None):
        st = st or self.state(eid)
        sh = self.owner(st, by_id)
        p = self.parsed(eid) or {}
        pr = progress(overrides.apply(p, sh.get('overrides')), sh.get('checks'))
        if label is None:
            job = st.get('job')
            label = labels(self._docs(job['id'])).get(eid) if job else 'Base'
        return dict(id=eid, file=st.get('file'), uploaded=st.get('uploaded'), job=st.get('job'), type=st.get('type'),
                    of=st.get('of'), label=label, estimator=st.get('estimator') or '', author=p.get('author') or '',
                    project=p.get('project') or '', template=p.get('template'), blocks=len(p.get('blocks', [])),
                    rows=pr['rows'], checked=pr['checked'])

    def home(self):
        """The home list: one entry per job with estimates (each No-job-yet estimate on its own), newest first."""
        states = self.states()
        by_id = {s['id']: s for s in states}
        groups = {}
        for st in states:
            j = st.get('job')
            groups.setdefault(('job', j['id']) if j else ('none', st['id']), []).append(st)
        lib = {j['id']: j for j in self.library.jobs()}
        out = []
        for (kind, key), docs in groups.items():
            lab = labels(docs) if kind == 'job' else {docs[0]['id']: 'Base'}
            items = sorted((self.summary(d['id'], d, lab.get(d['id']), by_id) for d in docs),
                           key=lambda s: (s['label'] != 'Base', s['label'][:2] == 'CO', s['uploaded'] or ''))
            cur = revisions.current(items)
            rows = sum(s['rows'] for s in items if s['id'] in cur)
            checked = sum(s['checked'] for s in items if s['id'] in cur)
            est = next((s['estimator'] for s in items if s['label'] == 'Base' and s['estimator']), '') or \
                next((s['estimator'] for s in items if s['estimator']), '')
            if kind == 'job':
                j = lib.get(key) or docs[0]['job']
                name, number, job = j.get('name', ''), j.get('number', ''), self._job_ref(j)
            else:
                d = items[0]
                name, number, job = d['project'] or os.path.splitext(d['file'] or '')[0], '', None
            out.append(dict(key='%s:%s' % (kind, key), job=job, name=name, number=number, estimator=est,
                            newest=max(s['uploaded'] or '' for s in items), docs=items, rows=rows, checked=checked))
        out.sort(key=lambda g: g['newest'], reverse=True)
        return out

    def for_job(self, key):
        """The Submittals Jobs panel's Estimator row (E17): a library job's estimator and the link to its estimate (the
        Base, in the viewer's deep-link format), from the home list's entry for that job. key is the job's library id
        (always unique, and present when the job has no number) or its job number (two library jobs can share one: then
        it is refused as ambiguous). The key is only compared, never made into a path."""
        if not isinstance(key, str) or not JOB_KEY_RE.match(key):
            raise Refused(400, 'bad-job', 'A job is its library id or job number.')
        hits = [g for g in self.home() if g['job'] and key in (g['job']['id'], g['job']['number'])]
        if not hits:
            raise Refused(404, 'not-found', 'No estimate for that job.')
        if len(hits) > 1:
            raise Refused(409, 'ambiguous', 'More than one job has that number; ask by its library id.')
        g = hits[0]
        base = next((d for d in g['docs'] if d['label'] == 'Base'), g['docs'][0])
        return dict(job=g['job'], estimator=g['estimator'], estimate=base['id'], label=base['label'],
                    href='/estimating/estimates/#' + base['id'], docs=len(g['docs']))

    def one(self, eid):
        st = self.state(eid)
        if st is None:
            raise Refused(404, 'not-found', 'No such estimate.')
        p = self.parsed(eid)
        sh = revisions.norm(self.owner(st))
        state = dict(st, **{k: sh[k] for k in revisions.SHARED})
        return dict(summary=self.summary(eid, st), state=state, parsed=p, shared=sh['id'], diff=self.compare(st),
                    progress=progress(overrides.apply(p, sh['overrides']), sh['checks']))

    def open_copy(self, eid):
        """The path of a read-only copy of one estimate's uploaded workbook, named as it was uploaded, for the OS to open
        (routes.py: POST .../<id>/open). The stored source is never handed out, so Excel can't write to it. When the
        copy is already there and open (Excel locks it), that one is used as it is."""
        st = self.state(eid)
        if st is None:
            raise Refused(404, 'not-found', 'No such estimate.')
        ext = st.get('ext') if st.get('ext') in EXTS else None
        src = os.path.join(self.folder(eid), 'source' + ext) if ext else None
        if not src or not os.path.isfile(src):
            raise Refused(404, 'no-file', 'The workbook file is missing from this estimate.')
        name = safe_name(st.get('file')) or 'estimate'
        if os.path.splitext(name)[1].lower() != ext:
            name += ext
        d = os.path.join(tempfile.gettempdir(), 'SubmittalSearch-estimates', eid)
        dest = inside(d, name)
        if not dest:
            raise Refused(500, 'path', 'Copy path refused.')
        os.makedirs(d, exist_ok=True)
        try:
            if os.path.exists(dest):
                os.chmod(dest, stat.S_IREAD | stat.S_IWRITE)
            shutil.copyfile(src, dest)
            os.chmod(dest, stat.S_IREAD)
        except OSError:
            if not os.path.isfile(dest):
                raise Refused(500, 'copy-failed', 'Could not copy the workbook to open it.') from None
        return dest

    def check(self, eid, body):
        """Check or uncheck rows of one estimate: body {checks: {row id: true | false}}. Only rows its workbook has;
        a checked row is kept as true, an unchecked one is dropped. -> {id, checks, progress}."""
        sets = body.get('checks') if isinstance(body, dict) and set(body) == {'checks'} else None
        if not isinstance(sets, dict) or not sets or not all(isinstance(v, bool) for v in sets.values()):
            raise Refused(400, 'bad-request', 'Send {"checks": {row id: true or false}}.')
        with self.lock:
            st = self.state(eid)
            if st is None:
                raise Refused(404, 'not-found', 'No such estimate.')
            sh = revisions.norm(self.owner(st))            # Base and its revisions: one checklist (#103)
            p = overrides.apply(self.parsed(eid) or {}, sh['overrides'])
            known = {r['id'] for b in p.get('blocks', []) for r in b.get('points', []) + b.get('devices', [])}
            unknown = [k for k in sets if k not in known]
            if unknown:
                raise Refused(400, 'unknown-row', 'No such row in this estimate: %s.' % unknown[0][:80])
            checks = sh['checks']
            for k, v in sets.items():
                if v:
                    checks[k] = True
                    sh['recheck'].pop(k, None)             # re-checked: the re-check mark goes
                else:
                    checks.pop(k, None)
            self._save(sh)
        return dict(id=eid, checks=checks, recheck=sh['recheck'], progress=progress(p, checks))

    def complete(self, eid, body):
        """Mark a job completed, or reset it (the home list's row menu, 2026-12-18): body {done: true | false}, for
        every document of eid's job (eid alone when it has no job). done: every row of every counted block is checked
        (a Not priced block only when something in it already is), so each document reads 100%; false: every check is
        dropped (0%). Re-check marks stay. -> {ok, docs: [{id, checked, rows}]}."""
        if not isinstance(body, dict) or set(body) != {'done'} or not isinstance(body['done'], bool):
            raise Refused(400, 'bad-request', 'Send {"done": true or false}.')
        done = body['done']
        with self.lock:
            st = self.state(eid)
            if st is None:
                raise Refused(404, 'not-found', 'No such estimate.')
            by_id = {s['id']: s for s in self.states()}
            job = st.get('job')
            docs = [s for s in by_id.values() if (s.get('job') or {}).get('id') == job['id']] if job else [by_id[eid]]
            owners = {}
            for d in docs:
                sh = revisions.norm(self.owner(d, by_id))       # Base and its revisions: one checklist (#103)
                owners[sh['id']] = sh
                if not done:
                    sh['checks'] = {}
                    continue
                p = overrides.apply(self.parsed(d['id']) or {}, sh['overrides'])
                for b in p.get('blocks', []):
                    ids = block_rows(b)
                    if b.get('not_priced') and not any(sh['checks'].get(i) for i in ids):
                        continue
                    for i in ids:
                        sh['checks'][i] = True
                        sh['recheck'].pop(i, None)
            for sh in owners.values():
                self._save(sh)
            out = []
            for d in docs:
                sh = owners[self.owner(d, by_id)['id']]
                pr = progress(overrides.apply(self.parsed(d['id']) or {}, sh['overrides']), sh['checks'])
                out.append(dict(id=d['id'], checked=pr['checked'], rows=pr['rows']))
        return dict(ok=True, docs=out)

    def change(self, eid, fn):
        """Run fn(parsed, state) -> dict on one estimate and save its state (overrides and comments, #102: the ops are
        estimating/overrides.py). -> fn's answer plus {id, overrides, comments, checks, progress}."""
        with self.lock:
            st = self.state(eid)
            if st is None:
                raise Refused(404, 'not-found', 'No such estimate.')
            st = revisions.norm(self.owner(st))            # Base and its revisions: one checklist (#103)
            p = self.parsed(eid) or {}
            try:
                out = fn(p, st)
            except overrides.Bad as e:
                raise Refused(404 if e.code == 'not-found' else 400, e.code, e.msg) from None
            self._save(st)
        out.update(id=eid, overrides=st['overrides'], comments=st['comments'], checks=st['checks'],
                   recheck=st['recheck'], progress=progress(overrides.apply(p, st['overrides']), st['checks']))
        return out
