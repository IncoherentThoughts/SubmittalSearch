"""The Estimating section's routes (DESIGN.md › Estimating › Sections). Mounted by server.py beside Submittals; the two
sections never import each other's code.

Pages and files
  /estimating, /estimating/   redirect to /estimating/estimates/ (the section's one tab)
  /estimating/<tab>/          ui/estimating/<tab>/index.html
  /estimating/<file>          ui/estimating/... (each tab's scripts and styles)
APIs
  /api/estimating/status      {"section": "estimating"}; makes <data_dir>/estimating/ on first use
  /api/estimating/...         anything else: 404 (the Estimates tab's APIs come later)

Hooks as in submittals/routes.py: get / post / put take the request handler and return True when the path is this
section's; file() returns a local path or None.
"""
import os

from web import UI, inside

HOME = '/estimating/estimates/'
API = '/api/estimating/'


def mount(cfg, config_path):
    """Nothing to build yet; <data_dir>/estimating/ is made on first use (store())."""


def store(cfg):
    """<data_dir>/estimating/, made the first time the section needs it."""
    d = os.path.join(cfg['data_dir'], 'estimating')
    os.makedirs(d, exist_ok=True)
    return d


def file(cfg, path):
    if not path.startswith('/estimating/'):
        return None
    rel = path[len('/estimating/'):]
    if rel.endswith('/'):                         # a tab's page
        rel += 'index.html'
    return inside(os.path.join(UI, 'estimating'), rel)


def get(h, cfg, path, query, head):
    if path in ('/estimating', '/estimating/'):
        return h.redirect(HOME) or True
    if path == API.rstrip('/') or path.startswith(API):
        store(cfg)
        if path == API + 'status':
            return h.send_json({'section': 'estimating'}) or True
        return h.send_error(404) or True
    return False


def post(h, cfg, path, query):
    if path.startswith(API):
        store(cfg)
        return h.send_error(404) or True
    return False


def put(h, cfg, path):
    if path.startswith(API):
        store(cfg)
        return h.send_error(404) or True
    return False
