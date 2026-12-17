/* Catalog (#26): the shape index (from /data/shapes.js: DATA, IMGS) and the parts catalog (/catalog.json), shared by Shapes and Parts.
 *   Catalog.DATA, byKey, root, stIds, INDEX, isSD(p), key(p), img(i), cnt(node), PENDING, TOTAL, NST, SITE
 *   Catalog.parts  { list, meta, err, byNum }  filled when Catalog.partsReady resolves
 *   Catalog.std    { list, meta, extra }  the company standard parts list (/standard_parts.json, optional): a catalog part on it
 *                  carries p._std (its standard record); extra = standard parts with no catalog record (Source "Standard", _nosd)
 *   Catalog.pnorm(s)        part-number match key (same as the parts tool's catalog.py)
 *   Catalog.partFor(pn)     the parts records for a shape's part number, or null
 *   Catalog.shapesFor(p)    [{s, ks}] stencil shapes carrying part p's number
 *   Catalog.attachedTo(p, n) [{m, jobs, n, s}] the first n stencil shapes part p is most often attached to in past jobs
 *                           (/data/attached.json, engine/build_attached.py); shapes not in the stencil index are left out */
(function () {
  "use strict";
  // DATA, IMGS (data/shapes.js) and SITE (data/site.js) are top-level consts of those scripts, so not on window
  const D = DATA, PICS = IMGS;
  // organization wording lives in the data folder (site.js), never in the repo
  const SITE_ = Object.assign({ ownSource: "", brandAlt: "", sceneTitle: "Animated landing scene", pendingSource: "shared library copies", stencilRows: "" },
    typeof SITE !== "undefined" ? SITE : {});
  const SD_TOP = new Set(["SystemDraw", "Cable", "Controllers and Devices", "Misc", "Reports", "Riser", "My Shapes"]);
  const key = p => p.join(" › ");
  const isSD = p => SD_TOP.has(p[0]) || (p.length === 1 && !!D.st[key(p)]);
  const img = i => i == null ? null : "data:image/webp;base64," + PICS[i];

  // the More Shapes tree
  const root = { kids: [], p: [] }, byKey = {};
  for (const n of D.tree) {
    const parent = n.p.length === 1 ? root : byKey[key(n.p.slice(0, -1))];
    const node = { p: n.p, f: n.f, kids: [], k: key(n.p) }; byKey[node.k] = node; (parent || root).kids.push(node);
  }
  const stIds = Object.keys(D.st);
  function cnt(node) { if (!node.f) { const s = D.st[node.k]; return s ? s.s.length : 0; } return node.kids.reduce((a, k) => a + cnt(k), 0); }

  // one row per shape placement: {k: stencil key, s: [name, img, part number, description, maker], t: search text}
  const INDEX = [];
  for (const k of stIds) for (const s of D.st[k].s) INDEX.push({ k, s, t: (s[0] + " " + s[2] + " " + s[3] + " " + s[4] + " " + k).toLowerCase() });
  const PENDING = Object.entries(D.st).filter(([k, v]) => !v.src && isSD(k.split(" › ")) && !k.startsWith("My Shapes")).length;
  const TOTAL = Object.values(D.st).reduce((a, s) => a + s.s.length, 0);
  const NST = Object.values(D.st).filter(s => s.src).length;

  // the parts catalog: the local server serves catalog.json straight from the parts tool (after its freshness check)
  const pnorm = s => String(s || "").toLowerCase().replace(/[^0-9a-z+]/g, "");
  const parts = { list: null, meta: {}, err: null, byNum: new Map() };
  const std = { list: null, meta: {}, extra: [] };
  // part key -> [{m, jobs, n}] best first; optional (empty until engine/build_attached.py has run)
  let attached = {};
  const attachedData = fetch("/data/attached.json").then(r => (r.ok ? r.json() : null)).then(d => { attached = (d && d.parts) || {}; }).catch(() => {});
  const stdData = fetch("/standard_parts.json").then(r => (r.ok ? r.json() : null)).catch(() => null);
  const catalogReady = fetch("/catalog.json").then(r => { if (!r.ok) throw new Error("HTTP " + r.status); return r.json(); }).then(c => {
    parts.meta = c.meta || {}; parts.list = c.parts || [];
    for (const p of parts.list) {
      p._n = pnorm(p.PartNumber); p._t = [p.Manufacturer, p.Vendor, p.Description, p.Category, p.PartNumber, p.ID].join(" ").toLowerCase();
      if (!parts.byNum.has(p._n)) parts.byNum.set(p._n, []);
      parts.byNum.get(p._n).push(p);
    }
  }).catch(e => { parts.err = e.message; });
  // standard parts match catalog parts by part number (the same key as partFor)
  const partsReady = Promise.all([catalogReady, stdData, attachedData]).then(([, s]) => {
    if (!s || !parts.list) return;
    std.meta = s.meta || {}; std.list = s.parts || [];
    for (const r of std.list) {
      const n = pnorm(r.PartNumber), more = [r.Category, r.Subcategory, r.Notes, (r.Tags || []).join(" ")].join(" ").toLowerCase();
      const m = parts.byNum.get(n);
      if (m) for (const p of m) { p._std = r; p._t += " standard " + more; }
      else std.extra.push({ PartNumber: r.PartNumber, Manufacturer: r.Manufacturer, Description: r.Description, Category: r.Category, ID: "", Source: "Standard",
        _n: n, _std: r, _nosd: true, _t: [r.Manufacturer, r.Description, r.PartNumber, "standard", more].join(" ").toLowerCase() });
    }
  });
  const partFor = pn => (pn && parts.byNum.get(pnorm(pn))) || null;
  function shapesFor(p) {
    const g = new Map();
    for (const r of INDEX) { if (pnorm(r.s[2]) !== p._n) continue; const k = r.s[0] + "|" + r.s[1]; if (!g.has(k)) g.set(k, { s: r.s, ks: [] }); g.get(k).ks.push(r.k); }
    return [...g.values()];
  }

  // a stencil shape by name (case and outer spaces ignored): the first one with a picture, else the first
  let byName = null;
  function shapeNamed(m) {
    if (!byName) { byName = new Map(); for (const r of INDEX) { const k = r.s[0].trim().toLowerCase(), o = byName.get(k); if (!o || (o[1] == null && r.s[1] != null)) byName.set(k, r.s); } }
    return byName.get(String(m || "").trim().toLowerCase()) || null;
  }
  function attachedTo(p, n = 3) {
    const out = [];
    for (const a of attached[p._n] || []) { const s = shapeNamed(a.m); if (s) out.push({ ...a, s }); if (out.length === n) break; }
    return out;
  }

  window.Catalog = { DATA: D, SITE: SITE_, key, isSD, img, root, byKey, stIds, cnt, INDEX, PENDING, TOTAL, NST, pnorm, parts, std, partsReady, partFor, shapesFor, attachedTo };
})();
