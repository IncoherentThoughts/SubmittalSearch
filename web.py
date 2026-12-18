"""Helpers server.py and every section's routes share (DESIGN.md › Estimating › Sections): the log and the path guard.
Sections import this, never each other."""
import os, time

HERE = os.path.dirname(os.path.abspath(__file__))
UI = os.path.join(HERE, 'ui')


def log(msg):
    line = time.strftime('%Y-%m-%d %H:%M:%S ') + msg
    try:
        print(line, flush=True)
    except Exception:          # pythonw has no console
        pass
    try:
        with open(os.path.join(HERE, 'server.log'), 'a', encoding='utf-8') as f:
            f.write(line + '\n')
    except OSError:
        pass


def inside(base, rel):
    """base/rel if it stays inside base, else None (no traversal, no absolute paths, no drive letters)."""
    rel = rel.replace('\\', '/')
    if not rel or rel.startswith('/') or ':' in rel or any(part in ('', '.', '..') for part in rel.split('/')):
        return None
    full = os.path.realpath(os.path.join(base, *rel.split('/')))
    root = os.path.realpath(base)
    return full if full == root or full.startswith(root + os.sep) else None
