"""Copy to Visio (issue #66): POST /api/copy-shapes puts selected shapes of a sheet on the Windows clipboard in Visio's
own format, so Ctrl+V in Visio pastes them as real shapes (master, shape data and SystemDraw cells intact).

  request   {"sheet": "<sheet key>", "shapes": ["<top-level shape id>", ...]}   (one sheet per selection)
  200       {"ok": true, "sheet", "copied": [ids], "left_out": [{"id", "reason"}], "note", "masters": [names], "bytes"}
            ok false + "error": "nothing-to-copy" when every shape was left out (the clipboard is left as it was)
  400       {"ok": false, "error": "bad-request"}       404  {"ok": false, "error": "unknown-sheet" | "no-drawing"}
  409       {"ok": false, "error": "clipboard-busy"}    another program holds the clipboard; try again
  500 / 501 {"ok": false, "error": "clipboard-failed" | "no-clipboard"}

reason: cable, cable-end, zone, list, guide (never copied: engine/vsclip.py), not-found (no such top-level shape).
note: "2 left out: 1 cable, 1 list" ('' when nothing was left out), for the UI to show as is.

The sheet key is looked up in the job library's manifests (<data_dir>/jobs) for its job, drawing file and page; the
shapes come from that drawing's local copy, <sd_history>/_mirror/<job>/<file>. Read-only: nothing is written to disk,
the source folders are never touched, and Visio is not used. Only the `Visio 15.0 Shapes` format goes on the clipboard.
"""
import os, re, sys, threading, time

from engine import vsclip
from . import jobsapi

KEY_RE = re.compile(r'^[0-9a-f]{10}$')
SID_RE = re.compile(r'^\d{1,9}$')
MAX_SHAPES = 5000
FORMAT = 'Visio 15.0 Shapes'


class ClipboardBusy(Exception):
    pass


class ClipboardError(Exception):
    pass


_clip_lock = threading.Lock()


def to_clipboard(data, fmt=FORMAT, tries=10, wait=0.05):
    """Put data on the Windows clipboard as the registered format fmt, and nothing else.
    Raises ClipboardBusy when another program keeps it open, ClipboardError on any other failure."""
    if sys.platform != 'win32':
        raise ClipboardError('no-clipboard')
    import ctypes
    from ctypes import wintypes as wt
    u, k = ctypes.WinDLL('user32', use_last_error=True), ctypes.WinDLL('kernel32', use_last_error=True)
    u.OpenClipboard.argtypes, u.OpenClipboard.restype = [wt.HWND], wt.BOOL
    u.CloseClipboard.restype = u.EmptyClipboard.restype = wt.BOOL
    u.SetClipboardData.argtypes, u.SetClipboardData.restype = [wt.UINT, wt.HANDLE], wt.HANDLE
    u.RegisterClipboardFormatW.argtypes, u.RegisterClipboardFormatW.restype = [wt.LPCWSTR], wt.UINT
    k.GlobalAlloc.argtypes, k.GlobalAlloc.restype = [wt.UINT, ctypes.c_size_t], wt.HANDLE
    k.GlobalLock.argtypes, k.GlobalLock.restype = [wt.HANDLE], ctypes.c_void_p
    k.GlobalUnlock.argtypes, k.GlobalUnlock.restype = [wt.HANDLE], wt.BOOL
    k.GlobalFree.argtypes, k.GlobalFree.restype = [wt.HANDLE], wt.HANDLE
    cf = u.RegisterClipboardFormatW(fmt)
    if not cf:
        raise ClipboardError('RegisterClipboardFormat failed')
    with _clip_lock:
        h = k.GlobalAlloc(0x0002, len(data))                       # GMEM_MOVEABLE
        if not h:
            raise ClipboardError('GlobalAlloc failed')
        ptr = k.GlobalLock(h)
        if not ptr:
            k.GlobalFree(h)
            raise ClipboardError('GlobalLock failed')
        ctypes.memmove(ptr, data, len(data))
        k.GlobalUnlock(h)
        for i in range(tries):
            if u.OpenClipboard(None):
                break
            time.sleep(wait)
        else:
            k.GlobalFree(h)
            raise ClipboardBusy()
        try:
            u.EmptyClipboard()
            if not u.SetClipboardData(cf, h):                      # on success the clipboard owns h
                k.GlobalFree(h)
                raise ClipboardError('SetClipboardData failed (%d)' % ctypes.get_last_error())
        finally:
            u.CloseClipboard()


class Copier:
    def __init__(self, data_dir, sd_history, clipboard=to_clipboard):
        self.jobs_dir = os.path.join(data_dir, 'jobs')
        self.sd_history = sd_history or ''
        self.clipboard = clipboard
        self._where = (None, {})

    def locate(self, key):
        """(job name, drawing file, page id) of a library sheet key, or None. Rebuilt when the job list or a manifest
        changes."""
        idx = jobsapi._load(os.path.join(self.jobs_dir, 'index.json')) or []
        sig, mans = [], []
        for j in idx:
            jid = j.get('id') if isinstance(j, dict) else None
            if not jobsapi.ID_RE.match(jid or ''):
                continue
            p = os.path.join(self.jobs_dir, jid, 'manifest.json')
            try:
                sig.append((jid, os.path.getmtime(p)))
            except OSError:
                continue
            mans.append(p)
        if self._where[0] != sig:
            where = {}
            for p in mans:
                m = jobsapi._load(p)
                if not isinstance(m, dict):
                    continue
                for s in m.get('sections') or []:
                    for x in s.get('sheets') or []:
                        if x.get('key'):
                            where[x['key']] = (m.get('name', ''), s.get('file', ''), str(x.get('page_id', '')))
            self._where = (sig, where)
        return self._where[1].get(key)

    def mirror(self, job, fname):
        """<sd_history>/_mirror/<job>/<file>, only if it stays inside that folder and exists."""
        if not self.sd_history or not job or not fname:
            return None
        base = os.path.realpath(os.path.join(self.sd_history, '_mirror'))
        p = os.path.realpath(os.path.join(base, job, fname))
        return p if p.startswith(base + os.sep) and os.path.isfile(p) else None

    def copy(self, body):
        """-> (response dict, HTTP status) for a POST /api/copy-shapes body (already parsed JSON)."""
        try:
            key, ids = body['sheet'], body['shapes']
            if not isinstance(key, str) or not KEY_RE.match(key) or not isinstance(ids, list):
                raise ValueError
            ids = [str(i) for i in ids if (isinstance(i, int) and not isinstance(i, bool)) or isinstance(i, str)]
            if not ids or len(ids) != len(body['shapes']) or len(ids) > MAX_SHAPES or not all(SID_RE.match(i) for i in ids):
                raise ValueError
        except (KeyError, TypeError, ValueError):
            return dict(ok=False, error='bad-request'), 400
        loc = self.locate(key)
        if not loc:
            return dict(ok=False, error='unknown-sheet'), 404
        path = self.mirror(loc[0], loc[1])
        if not path:
            return dict(ok=False, error='no-drawing'), 404
        try:
            r = vsclip.build(path, loc[2], ids)
        except KeyError:
            return dict(ok=False, error='unknown-sheet'), 404
        out = dict(sheet=key, copied=r['copied'], left_out=r['left_out'], note=vsclip.summary(r['left_out']),
                   masters=r['masters'], bytes=len(r['data'] or b''))
        if not r['data']:
            return dict(out, ok=False, error='nothing-to-copy'), 200
        try:
            self.clipboard(r['data'])
        except ClipboardBusy:
            return dict(out, ok=False, error='clipboard-busy'), 409
        except ClipboardError as e:
            return dict(out, ok=False, error='no-clipboard' if str(e) == 'no-clipboard' else 'clipboard-failed'), \
                501 if str(e) == 'no-clipboard' else 500
        return dict(out, ok=True), 200
