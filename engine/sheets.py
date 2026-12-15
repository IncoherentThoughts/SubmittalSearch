"""Which sheets exist, in TOC order: job › section (drawing file) › sheet.

Source of truth is the job library built by the render pipeline (<library>/jobs/index.json + <id>/manifest.json).
Jobs the library does not hold yet are read straight from the render pipeline's folders with the same coverage
rules (included jobs, QC-excluded files out, 01 Submittal template pages out, foreground pages that were rendered),
so the search index can be built before the library is complete and simply rebuilt once it is.

Keys match the library: job id = sha1("job|<name>")[:10], sheet key = sha1("<job>|<file>|<page id>")[:10].
"""
import hashlib
import json
import os
import re

SUBMITTAL_FILE = re.compile(r'^0*1\s*-\s*submittal|submittal drawing', re.I)
SUBMITTAL_TEMPLATE = re.compile(r'^(table of contents|symbol legend|wire specifications?\b|sample\b.*graphics)', re.I)


def sha(s, n=10):
    return hashlib.sha1(s.encode('utf-8')).hexdigest()[:n]


def job_id(job):
    return sha('job|' + job)


def sheet_key(job, fname, page_id):
    return sha(f'{job}|{fname}|{page_id}')


def natural_key(fname):
    stem = re.sub(r'^0*\d+_', '', fname)
    nums = [float(x) for x in re.findall(r'^\s*(\d+(?:\.\d+)?)', stem)]
    return (0, nums[0], fname.lower()) if nums else (1, 0.0, fname.lower())


def raw_svg(sd_history, job, fname, page_id):
    return os.path.join(sd_history, 'render', job, fname[:-5], f'{page_id}.svg')


def _from_library(lib):
    p = os.path.join(lib, 'jobs', 'index.json')
    if not os.path.exists(p):
        return {}
    out = {}
    for j in json.load(open(p, encoding='utf-8')):
        m = json.load(open(os.path.join(lib, 'jobs', j['id'], 'manifest.json'), encoding='utf-8'))
        out[m['name']] = dict(id=m['id'], name=m['name'], source='library', sections=[
            dict(file=s['file'], label=s.get('label') or s['file'][:-5], sheets=[
                dict(key=x['key'], page_id=x['page_id'], name=x.get('name', ''), number=x.get('number', ''),
                     label=x.get('label') or x.get('name', '')) for x in s['sheets']])
            for s in m['sections']])
    return out


def _from_history(H, job, excluded):
    idx = json.load(open(os.path.join(H, 'idx', job + '.json'), encoding='utf-8'))
    secs = []
    for f in sorted(idx['files'], key=natural_key):
        if (job, f) in excluded:
            continue
        pj = os.path.join(H, 'render', job, f[:-5], 'pages.json')
        if not os.path.exists(pj):
            continue
        rendered = {p['id'] for p in json.load(open(pj, encoding='utf-8'))}
        sheets = []
        for pg in idx['files'][f]['pages']:
            if pg['background'] or pg['id'] not in rendered:
                continue
            if SUBMITTAL_FILE.search(f) and SUBMITTAL_TEMPLATE.search(pg['name'].strip()):
                continue
            sheets.append(dict(key=sheet_key(job, f, pg['id']), page_id=pg['id'], name=pg['name'], number='',
                               label=pg['name']))
        if sheets:
            secs.append(dict(file=f, label=f[:-5], sheets=sheets))
    return dict(id=job_id(job), name=job, source='render', sections=secs)


def all_jobs(cfg):
    """[job dict] for every included job, library first, render-folder fallback for the rest"""
    H = cfg['sd_history']
    lib = _from_library(cfg['library'])
    jobs = {j: v for j, v in json.load(open(os.path.join(H, 'jobs.json'), encoding='utf-8')).items() if v['include']}
    qc = json.load(open(os.path.join(H, 'qc.json'), encoding='utf-8'))
    excluded = {(j, f) for j, f, _ in qc.get('exclude_files', [])}
    out = []
    for job in sorted(jobs):
        if job in lib:
            out.append(lib[job])
        elif os.path.exists(os.path.join(H, 'idx', job + '.json')):
            out.append(_from_history(H, job, excluded))
    return out
