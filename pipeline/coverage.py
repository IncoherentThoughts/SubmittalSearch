"""Which drawings and pages of each job go into the job library (DESIGN.md › Page coverage).

- every foreground page of every drawing file, except files in the QC exclude list (duplicate 000N_ copies, template stubs);
- from the 01 Submittal drawing only the cover and the BOM: its template pages (table of contents, symbol legend,
  wire specifications, sample graphics) are skipped; any other 01 page is kept;
- pages that are blank are dropped later, when the library is built.
"""
import json, os, re

SUBMITTAL_FILE = re.compile(r'^0*1\s*-\s*submittal|submittal drawing', re.I)
SUBMITTAL_TEMPLATE = [
    (re.compile(r'^table of contents', re.I), 'submittal template: table of contents'),
    (re.compile(r'^symbol legend', re.I), 'submittal template: symbol legend'),
    (re.compile(r'^wire specifications?\b', re.I), 'submittal template: wire specifications'),
    (re.compile(r'^sample\b.*graphics', re.I), 'submittal template: sample graphics'),
]


def is_submittal(fname):
    return bool(SUBMITTAL_FILE.search(fname))


def template_reason(fname, page_name):
    """reason string if this page is an 01 Submittal template page, else ''"""
    if not is_submittal(fname):
        return ''
    for rx, why in SUBMITTAL_TEMPLATE:
        if rx.search(page_name.strip()):
            return why
    return ''


def natural_key(fname):
    """drawing order: by the leading number(s) of the file name ('01 - ', '0002_2.0 ', '3.0 '), then the name"""
    stem = re.sub(r'^0*\d+_', '', fname)          # '0002_2.0 Schedules' sorts with '2.0 Schedules'
    nums = [float(x) for x in re.findall(r'^\s*(\d+(?:\.\d+)?)', stem)]
    return (0, nums[0], fname.lower()) if nums else (1, 0.0, fname.lower())


class Plan:
    def __init__(self, cfg):
        H = cfg['sd_history']
        self.H = H
        self.jobs = {j: v for j, v in json.load(open(os.path.join(H, 'jobs.json'), encoding='utf-8')).items() if v['include']}
        qc = json.load(open(os.path.join(H, 'qc.json'), encoding='utf-8'))
        self.excluded = {(j, f): why for j, f, why in qc.get('exclude_files', [])}
        self._idx = {}

    def idx(self, job):
        if job not in self._idx:
            self._idx[job] = json.load(open(os.path.join(self.H, 'idx', job + '.json'), encoding='utf-8'))
        return self._idx[job]

    def render_dir(self, job, fname):
        return os.path.join(self.H, 'render', job, fname[:-5])

    def drawings(self, job):
        """[(file name, file entry)] in drawing order, excluded files left out"""
        files = self.idx(job)['files']
        return [(f, files[f]) for f in sorted(files, key=natural_key) if (job, f) not in self.excluded]

    def kept_pages(self, job, fname, fentry):
        """(kept foreground pages, [(page, skip reason)])"""
        keep, skip = [], []
        for pg in fentry['pages']:
            if pg['background']:
                continue
            why = template_reason(fname, pg['name'])
            (skip.append((pg, why)) if why else keep.append(pg))
        return keep, skip

    def render_item(self, job, fname):
        """(job, file, [page names] or None = all, n pages) to render this drawing, or None: excluded / no kept pages"""
        if (job, fname) in self.excluded:
            return None
        fe = self.idx(job)['files'].get(fname)
        if not fe or 'pages' not in fe:
            return None
        keep, skip = self.kept_pages(job, fname, fe)
        return (job, fname, [p['name'] for p in keep] if skip else None, len(keep)) if keep else None

    def render_todo(self):
        """drawings with kept pages but no render yet: [(job, file, [page names] or None = all, n pages)]"""
        todo = []
        for job in sorted(self.jobs):
            for f, fe in self.drawings(job):
                keep, skip = self.kept_pages(job, f, fe)
                if not keep or os.path.exists(os.path.join(self.render_dir(job, f), 'pages.json')):
                    continue
                todo.append((job, f, [p['name'] for p in keep] if skip else None, len(keep)))
        return todo
