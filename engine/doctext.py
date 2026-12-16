"""Plain text from estimates, scopes and specs, for the synonym miner (DESIGN.md › Synonym sources, source 5).

Standard library only:
  .xlsx / .xlsm  read straight from the zip (shared strings + sheet cells); each row comes out as one line with its
                 cells joined by ' | ', so "AHU | Air Handling Unit" stays side by side.
  .pdf           through the pdftotext command (poppler / Git for Windows ship it) when it is on PATH or set as
                 engine.pdftotext; without it PDFs are skipped and the report says so.
Text is cached per file under <library>/synonyms/doccache/ and reused while the file's size and mtime are unchanged.
"""
import concurrent.futures
import hashlib
import json
import os
import re
import shutil
import subprocess
import zipfile
import xml.etree.ElementTree as ET

EXTS = ('.pdf', '.xlsx', '.xlsm')
MAX_BYTES = 200 << 20
NS = '{http://schemas.openxmlformats.org/spreadsheetml/2006/main}'


def _col(ref):
    n = 0
    for c in ref:
        if c.isalpha():
            n = n * 26 + ord(c.upper()) - 64
        else:
            break
    return n


def xlsx_text(path, max_rows=20000):
    """rows of a workbook as lines, cells joined by ' | ' in column order"""
    out = []
    with zipfile.ZipFile(path) as z:
        names = z.namelist()
        shared = []
        if 'xl/sharedStrings.xml' in names:
            root = ET.fromstring(z.read('xl/sharedStrings.xml'))
            for si in root.iter(NS + 'si'):
                shared.append(''.join(t.text or '' for t in si.iter(NS + 't')))
        for n in sorted(x for x in names if re.match(r'xl/worksheets/sheet\d+\.xml$', x)):
            rows = 0
            for _, el in ET.iterparse(z.open(n)):
                if el.tag != NS + 'row':
                    continue
                cells = []
                for c in el.iter(NS + 'c'):
                    v = c.find(NS + 'v')
                    t = c.get('t')
                    if t == 's' and v is not None and v.text and v.text.isdigit() and int(v.text) < len(shared):
                        s = shared[int(v.text)]
                    elif t == 'inlineStr':
                        s = ''.join(x.text or '' for x in c.iter(NS + 't'))
                    elif t == 'str' and v is not None:
                        s = v.text or ''
                    else:
                        continue                     # numbers and formulas' numeric results carry no words
                    s = re.sub(r'\s+', ' ', s).strip()
                    if s:
                        cells.append((_col(c.get('r', 'A')), s))
                el.clear()
                if cells:
                    out.append(' | '.join(s for _, s in sorted(cells)))
                rows += 1
                if rows >= max_rows:
                    break
    return '\n'.join(out)


def pdf_text(path, exe, timeout=120):
    r = subprocess.run([exe, '-layout', '-q', '-enc', 'UTF-8', path, '-'], capture_output=True, timeout=timeout,
                       creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0))
    return r.stdout.decode('utf-8', 'replace')


def find_pdftotext(cfg):
    p = cfg.get('pdftotext') or shutil.which('pdftotext')
    return p if p and os.path.exists(p) else None


def files(dirs):
    for d in dirs:
        for root, _, names in os.walk(d):
            for n in names:
                if n.lower().endswith(EXTS) and not n.startswith('~$'):
                    yield os.path.join(root, n)


def load_all(dirs, cache_dir, pdftotext=None, log=print, workers=4):
    """-> [(path, text)], stats. Cached by size + mtime; unreadable files are counted, not fatal."""
    os.makedirs(cache_dir, exist_ok=True)
    mp = os.path.join(cache_dir, 'manifest.json')
    man = json.load(open(mp, encoding='utf-8')) if os.path.exists(mp) else {}
    stats = dict(files=0, cached=0, read=0, failed=0, skipped_pdf=0, too_big=0)
    todo, out = [], []
    for p in files(dirs):
        stats['files'] += 1
        st = os.stat(p)
        if st.st_size > MAX_BYTES:
            stats['too_big'] += 1
            continue
        if p.lower().endswith('.pdf') and not pdftotext:
            stats['skipped_pdf'] += 1
            continue
        key = hashlib.sha1(p.encode('utf-8')).hexdigest()[:16]
        stamp = [st.st_size, int(st.st_mtime)]
        cf = os.path.join(cache_dir, key + '.txt')
        if man.get(p, {}).get('stamp') == stamp and man[p].get('error'):
            stats['failed'] += 1                     # failed before and unchanged since: don't try again
        elif man.get(p, {}).get('stamp') == stamp and os.path.exists(cf):
            out.append((p, open(cf, encoding='utf-8').read()))
            stats['cached'] += 1
        else:
            todo.append((p, key, stamp, cf))

    def read(item):
        p = item[0]
        try:
            return item, (pdf_text(p, pdftotext) if p.lower().endswith('.pdf') else xlsx_text(p))
        except Exception as e:                      # a locked, broken or odd file: skip it
            return item, e

    with concurrent.futures.ThreadPoolExecutor(workers) as ex:
        for n, ((p, key, stamp, cf), txt) in enumerate(ex.map(read, todo), 1):
            if isinstance(txt, Exception):
                stats['failed'] += 1
                man[p] = dict(stamp=stamp, error=str(txt)[:200])
                continue
            with open(cf, 'w', encoding='utf-8') as f:
                f.write(txt)
            man[p] = dict(stamp=stamp)
            out.append((p, txt))
            stats['read'] += 1
            if n % 50 == 0:
                log(f'  docs: {n}/{len(todo)} read')
                json.dump(man, open(mp, 'w', encoding='utf-8'), ensure_ascii=False)
    json.dump(man, open(mp, 'w', encoding='utf-8'), ensure_ascii=False)
    return out, stats
