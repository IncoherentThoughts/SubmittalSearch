"""Build the job library from the index + renders: slimmed sheet SVGs, a manifest and a thumbnail per job, a report.

usage: python build_library.py [--job "<job name>" ...] [--reroll "<job name>"]   (refresh.py calls build())
out (all under <library>/jobs, outside this repo):
  index.json                   every job: id, name, number, engineers, dates, sheet count, thumbnail
  <job id>/manifest.json       job metadata + sections (drawing files, in order) > sheets (in page order)
  <job id>/svg/<sheet key>.svg slimmed sheet (text kept, foreground shapes tagged data-s / data-m)
  <job id>/thumb.webp          the job's thumbnail; thumb.json keeps the pick (seed + roll) so it can be re-rolled
<library>/report.json, report.md  skipped files / pages with reasons, render failures, counts
Sheet keys are sha1("job|file|page id")[:10], the same keys the field examples use.
Rebuilds are incremental: a slimmed SVG is redone only when its render is newer. Each sheet's title block gets its
own page name (pagename.py; Visio's export shows the background's), in the job SVG and its field-example copy.
"""
import argparse, datetime as dt, hashlib, json, os, random, re, sys, zipfile
import xml.etree.ElementTree as ET

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import config, coverage, pagename  # noqa: E402

THUMB_W = 480
SVG_NS = '{http://www.w3.org/2000/svg}'


def sha(s, n=10):
    return hashlib.sha1(s.encode('utf-8')).hexdigest()[:n]


def job_id(job):
    return sha('job|' + job)


def sheet_key(job, fname, page_id):
    return sha(f'{job}|{fname}|{page_id}')


def sheet_number(pg):
    """text of the page's PageNumberBlock shape ('9.0'), '' if none"""
    for s in pg.get('shapes') if isinstance(pg.get('shapes'), list) else []:
        if (s.get('name') or '') == 'PageNumberBlock':
            t = re.sub(r'[￼\s]+', ' ', s.get('text') or '').strip()
            if t:
                return t
    return ''


def last_saved(path):
    """drawing's own last-saved time (docProps/core.xml), else the file time"""
    try:
        x = zipfile.ZipFile(path).read('docProps/core.xml').decode('utf-8')
        m = re.search(r'<dcterms:modified[^>]*>([^<]+)<', x)
        if m:
            return m.group(1)[:10]
    except Exception:
        pass
    return dt.date.fromtimestamp(os.path.getmtime(path)).isoformat() if os.path.exists(path) else ''


def is_blank(svg_path):
    """no foreground shape and no foreground text (the background border / title block doesn't count)"""
    root = ET.parse(svg_path).getroot()
    fgs = [g for g in root.iter(SVG_NS + 'g') if 'fg' in (g.get('class') or '').split()]
    if not fgs:
        return not any(e.get('data-s') for e in root.iter())
    for fg in fgs:
        for e in fg.iter():
            if e is not fg and (e.get('data-s') or (e.tag == SVG_NS + 'text' and ''.join(e.itertext()).strip())):
                return False
    return True


def no_shapes(pg):
    s = pg.get('shapes')
    return s == 0 or s == []


def build(cfg, jobs=(), reroll=(), log=print):
    """Build the library for the given job names (all included jobs when empty). -> counts"""
    sys.path.insert(0, cfg['sd_history'])
    import svgslim  # noqa: E402
    from PIL import Image  # noqa: E402
    jobs, reroll = list(jobs), list(reroll)
    plan = coverage.Plan(cfg)
    H, JD = cfg['sd_history'], cfg['jobs_dir']
    os.makedirs(JD, exist_ok=True)
    meta_all = json.load(open(os.path.join(H, 'out', 'jobs_meta.json'), encoding='utf-8'))
    idx_path = os.path.join(JD, 'index.json')
    index = {j['name']: j for j in json.load(open(idx_path, encoding='utf-8'))} if os.path.exists(idx_path) else {}
    report = {'built': dt.datetime.now().isoformat(timespec='seconds'), 'skipped_files': [], 'skipped_pages': [],
              'failures': [], 'thumb_missing': []}
    counts = dict(jobs=0, sheets=0, slimmed=0, skipped_template=0, skipped_blank=0, missing_render=0)

    for job in sorted(plan.jobs):
        if jobs and job not in jobs:
            continue
        jid = job_id(job)
        jdir = os.path.join(JD, jid)
        os.makedirs(os.path.join(jdir, 'svg'), exist_ok=True)
        for (j, f), why in plan.excluded.items():
            if j == job:
                report['skipped_files'].append(dict(job=job, file=f, reason=why))
        m = meta_all.get(job, {})
        sections = []
        for f, fe in plan.drawings(job):
            keep, skip = plan.kept_pages(job, f, fe)
            for pg, why in skip:
                report['skipped_pages'].append(dict(job=job, file=f, page=pg['name'], reason=why))
                counts['skipped_template'] += 1
            rdir = plan.render_dir(job, f)
            bg_names = [p['name'] for p in fe['pages'] if p.get('background')]
            sheets = []
            for pg in keep:
                src = os.path.join(rdir, pg['id'] + '.svg')
                if not os.path.exists(src):
                    report['failures'].append(dict(job=job, file=f, page=pg['name'], reason='no render'))
                    counts['missing_render'] += 1
                    continue
                key = sheet_key(job, f, pg['id'])
                dst = os.path.join(jdir, 'svg', key + '.svg')
                if not os.path.exists(dst) or os.path.getmtime(dst) < os.path.getmtime(src):
                    svgslim.slim(src, dst)
                    counts['slimmed'] += 1
                for p in (dst, os.path.join(cfg['library'], 'fx', 'svg', key + '.svg')):   # title block: own page name
                    if os.path.exists(p) and pagename.fix_file(p, pg['name'], bg_names):
                        counts['titled'] = counts.get('titled', 0) + 1
                if no_shapes(pg) or is_blank(dst):
                    why = 'blank' if no_shapes(pg) else f"rendered empty ({len(pg['shapes'])} shapes in the index: check in Visio)"
                    report['skipped_pages'].append(dict(job=job, file=f, page=pg['name'], reason=why))
                    counts['skipped_blank'] += 1
                    os.remove(dst)
                    continue
                num = sheet_number(pg)
                label = f"{num} {pg['name']}" if num and not pg['name'].startswith(num) else pg['name']
                sheets.append(dict(key=key, page_id=pg['id'], name=pg['name'], number=num, label=label,
                                   svg=f'svg/{key}.svg', w=pg.get('w'), h=pg.get('h'), kb=os.path.getsize(dst) // 1024,
                                   png=os.path.join(rdir, pg['id'] + '.png')))
            if sheets:
                sections.append(dict(file=f, label=f[:-5], submittal=coverage.is_submittal(f),
                                     saved=last_saved(os.path.join(H, '_mirror', job, f)), sheets=sheets))

        # thumbnail: a random sheet outside 01 Submittal, fixed by seed + roll; the roll survives rebuilds
        tj = os.path.join(jdir, 'thumb.json')
        pick = json.load(open(tj)) if os.path.exists(tj) else {'roll': 0}
        if job in reroll:
            pick['roll'] = pick.get('roll', 0) + 1
        pool = [s for sec in sections if not sec['submittal'] for s in sec['sheets']] or \
               [s for sec in sections for s in sec['sheets']]
        thumb = None
        if pool:
            if pick.get('key') not in {s['key'] for s in pool} or job in reroll:
                rng = random.Random(int(sha('thumb|' + job, 8), 16) + pick['roll'])
                pick['key'] = rng.choice(pool)['key']
            sh = next(s for s in pool if s['key'] == pick['key'])
            tw = os.path.join(jdir, 'thumb.webp')
            if os.path.exists(sh['png']):
                if not os.path.exists(tw) or job in reroll or os.path.getmtime(tw) < os.path.getmtime(sh['png']) \
                        or pick.get('made_from') != pick['key']:
                    im = Image.open(sh['png']).convert('RGB')
                    im.thumbnail((THUMB_W, THUMB_W * 2))
                    im.save(tw, 'WEBP', quality=72, method=6)
                    pick['made_from'] = pick['key']
                thumb = dict(key=sh['key'], file='thumb.webp', roll=pick['roll'])
            else:
                report['thumb_missing'].append(dict(job=job, page=sh['name']))
            json.dump(pick, open(tj, 'w'), indent=1)
        for sec in sections:
            for s in sec['sheets']:
                s.pop('png')

        nsheets = sum(len(s['sheets']) for s in sections)
        man = dict(id=jid, name=job, number=m.get('JobNumber', ''), design_engineer=m.get('DesignEngineerName', ''),
                   design_engineer_initials=m.get('DesignEngineerInitials', ''), project_manager=m.get('ProjectManagerName', ''),
                   first_issued=m.get('first_issued', ''), latest_issued=m.get('latest_issued', ''),
                   date_source=m.get('date_source', ''), last_saved=max((s['saved'] for s in sections), default=''),
                   sheets=nsheets, thumb=thumb, in_progress=bool(plan.jobs[job].get('in_progress')), sections=sections)
        json.dump(man, open(os.path.join(jdir, 'manifest.json'), 'w', encoding='utf-8'), indent=1, ensure_ascii=False)
        index[job] = {k: man[k] for k in ('id', 'name', 'number', 'design_engineer', 'design_engineer_initials',
                                          'project_manager', 'first_issued', 'latest_issued', 'last_saved', 'sheets')}
        index[job]['thumb'] = f'{jid}/thumb.webp' if thumb else None
        index[job]['sections'] = len(sections)
        index[job]['in_progress'] = man['in_progress']
        kept = {s['key'] + '.svg' for sec in sections for s in sec['sheets']}
        for f in os.listdir(os.path.join(jdir, 'svg')):    # sheets a changed drawing no longer has
            if f.endswith('.svg') and f not in kept:
                os.remove(os.path.join(jdir, 'svg', f))
        counts['jobs'] += 1
        counts['sheets'] += nsheets

    json.dump(sorted(index.values(), key=lambda j: j['first_issued'] or '', reverse=True),
              open(idx_path, 'w', encoding='utf-8'), indent=1, ensure_ascii=False)
    lib = cfg['library']
    rp = os.path.join(lib, 'report.json')
    if jobs and os.path.exists(rp):     # partial build: keep the other jobs' rows from the last report
        old = json.load(open(rp, encoding='utf-8'))
        for k in ('skipped_files', 'skipped_pages', 'failures', 'thumb_missing'):
            report[k] = [r for r in old.get(k, []) if r.get('job') not in jobs] + report[k]
        counts = dict(old.get('counts', counts), jobs=len(index), sheets=sum(j['sheets'] for j in index.values()),
                      skipped_template=sum(1 for r in report['skipped_pages'] if r['reason'].startswith('submittal')),
                      skipped_blank=sum(1 for r in report['skipped_pages'] if not r['reason'].startswith('submittal')),
                      missing_render=len(report['failures']), slimmed=counts['slimmed'])
    report['counts'] = counts
    json.dump(report, open(rp, 'w', encoding='utf-8'), indent=1, ensure_ascii=False)
    md = [f"# Job library build {report['built']}", '', '| count | n |', '|---|---|'] + \
         [f'| {k} | {v} |' for k, v in counts.items()] + ['']
    for sect, rows, cols in (('Render failures', report['failures'], ('job', 'file', 'page', 'reason')),
                             ('Thumbnails missing', report['thumb_missing'], ('job', 'page')),
                             ('Skipped files', report['skipped_files'], ('job', 'file', 'reason')),
                             ('Skipped pages', report['skipped_pages'], ('job', 'file', 'page', 'reason'))):
        md += [f'## {sect} ({len(rows)})', '']
        if rows:
            md += ['| ' + ' | '.join(cols) + ' |', '|' + '---|' * len(cols)]
            md += ['| ' + ' | '.join(str(r.get(c, '')) for c in cols) + ' |' for r in rows]
        md.append('')
    open(os.path.join(lib, 'report.md'), 'w', encoding='utf-8').write('\n'.join(md))
    log(json.dumps(counts))
    return counts


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--job', action='append', default=[])
    ap.add_argument('--reroll', action='append', default=[], help='pick a different thumbnail sheet for this job')
    a = ap.parse_args()
    build(config.load(), a.job, a.reroll)


if __name__ == '__main__':
    main()
