/* The estimate viewer (#101, DESIGN.md › Estimating › Layout, Keys): one estimate document as a checklist, in the Jobs
 * viewer's frame (shell.css › viewer frame): the TOC on the left (hidden by default, T), the stage in the centre and the
 * right column of cells.
 *   Stage   A, stacked document (chosen in #106): every block scrolls in one column under a sticky block header (the
 *           "all" box, name, units, pills, progress); its table's column titles carry the block's I/O totals. The header
 *           bar: back, block prev / next, the title of the block in view (no I/O totals), the document pill
 *           (Base R1 CO1), Hide checked, collapse / expand, fullscreen.
 *   TOC     the job's documents, each with its progress, and their blocks (the contents panel button in the header tools).
 *   Right   FIND (while the header box has text: hits in every document of the job), ESTIMATE (header colour), ROW (band
 *           colour). Each folds (Shell.foldHd), remembered in localStorage "se-fold".
 * Checks: per row (point or device) and per block (its "all" box), saved at once through
 *   PUT /api/estimating/estimates/<id>/checks {checks: {row id: true | false}}; progress per block, document and job,
 *   by the server's rule (estimating/estimates.py › progress): a Not priced block counts only once something in it is
 *   checked.
 * Deep link: #<estimate id>, #<estimate id>/<row id> (the selected row; kept with history.replaceState).
 * Hooks app.js calls:
 *   Viewer.init({ paint, home })        paint(): redraw the header and body; home(key): back to the list with that job
 *                                       selected
 *   Viewer.open(id, row)                show estimate id (loading it and its job's other documents), row selected
 *   Viewer.close()                      leaving for the list: forget what was loaded (it is fetched afresh next time)
 *   Viewer.body()  Viewer.tools()       the <main> and the header tools while open
 *   Viewer.q()  Viewer.placeholder      the header box's text and placeholder
 *   Viewer.input(v)  Viewer.qKey(e)     the header box: find as you type; Enter / Shift+Enter step, Esc clears
 *   Viewer.key(e)  Viewer.click(e)      keydown outside fields / clicks: true = handled
 *   Viewer.change(e)  Viewer.fieldKey(e)  a field of the ESTIMATE card (the estimator, E17): change saves it through
 *                                       PUT /api/estimating/estimates/<id>; keydown in it: Enter saves, Esc reverts
 *   Viewer.paintBody()                  redraw the <main> only (the Guide, a fold)
 * Hooks left for what comes next (each is the one place it plugs in):
 *   #102 overrides and comments (overrides.js, the Overrides object): val() reads every shown value, ov() marks an
 *        overridden one in the Changed colour; rowActs() estimate vs override, the row's fields (editable at once), Comment / Revert on the ROW
 *        cell; rowCells() the Comments cell; marks() Added / Removed and a row's comment marker; blockMarks() a block's.
 *        prep() adds the added rows and flags removed ones (left out of progress). E, C, R and Esc go to Overrides first.
 *   #104 catalog links (parts.js, EstParts): device() renders every device name and notes() every note, linked to the
 *        catalog there; rowCells() adds the part card, Pick part or the picker, before the Comments cell.
 *   #103 revisions and change orders (revisions.js, Revisions): marks() R / Base chips and "re-check" on rows, ov() a
 *        value a revision changed from Base, blockPills() R / CO chips on block headers, blockTail() rows only in the
 *        other document at the end of a block, tail() equipment only in a revision or change order, rowActs() the
 *        ROW card's R / Base lines, the ESTIMATE card's checklist and carry-over. Row ids are equipment + row name, so
 *        Base and its revisions share one checklist by id: the server answers each with the chain's checks, overrides,
 *        comments and re-check marks (`shared` names the holder), and prep() keeps the loaded documents of a chain on
 *        the same objects, so a tick in one shows in the others.
 */
window.Viewer = (() => {
  "use strict";
  const { $, $$, esc, ib, cp } = Shell;
  const API = "/api/estimating/estimates";
  const FOLD = Shell.store("se-fold") || {};
  const D = {};                         // id -> loaded document {summary, state, parsed, rows: Map(id -> row)} or a promise
  let A = null, JOB = null;             // app context; the job's home-list entry {key, name, number, docs}
  const S = { id: null, sel: null, hide: false, toc: false, shut: new Set(), cur: null, q: "", hit: -1, err: "", go: null };
  let saving = Promise.resolve(), qT = null;

  /* ---------------- data ---------------- */
  function load(id) {
    if (!D[id]) D[id] = Shell.getJSON(`${API}/${id}`).then(d => (D[id] = prep(d)), e => { delete D[id]; throw e; });
    return Promise.resolve(D[id]);
  }
  const doc = id => (D[id] && !(D[id] instanceof Promise) ? D[id] : null);
  // every checkable row of a document, in order: a block's points, then its device list
  function prep(d, quiet) {
    d.state.checks = d.state.checks || {};
    d.state.recheck = d.state.recheck || {};
    d.rows = new Map();
    for (const b of d.parsed.blocks) {
      b.rows = Overrides.rows(d, b);   // #102: added rows in place (Insert row above / below)
      b.rows.forEach(r => { r.b = b; r.removed = Overrides.removed(d, r.id); d.rows.set(r.id, r); });
    }
    // #103: the other loaded documents of the chain take this one's checklist (the newest the server sent)
    if (!quiet && d.shared) for (const o of Object.values(D)) if (o !== d && o && !(o instanceof Promise) && o.shared === d.shared) {
      for (const k of ["checks", "overrides", "comments", "recheck"]) o.state[k] = d.state[k];
      prep(o, true);
    }
    return d;
  }
  const checked = (d, id) => !!d.state.checks[id];
  const live = b => b.rows.filter(r => !r.removed);   // a row marked Removed (#102) stays shown, out of progress
  // the server's rule (estimating/estimates.py › progress): per block [checked, rows, counted], then the totals
  function progress(d) {
    const blocks = {}; let c = 0, n = 0;
    for (const b of d.parsed.blocks) {
      const L = live(b), k = L.filter(r => checked(d, r.id)).length, counted = !b.not_priced || k > 0;
      blocks[b.id] = [k, L.length, counted];
      if (counted) { c += k; n += L.length; }
    }
    return { blocks, checked: c, rows: n };
  }
  // a document of the job, loaded or as the list summarised it
  const docProg = s => { const d = doc(s.id); if (!d) return { checked: s.checked, rows: s.rows }; const p = progress(d); return { checked: p.checked, rows: p.rows }; };
  // the job's: the newest of Base and its revisions (one checklist) and the change orders (#103)
  const jobProg = () => Revisions.current(JOB ? JOB.docs : []).map(docProg).reduce((a, p) => ({ checked: a.checked + p.checked, rows: a.rows + p.rows }), { checked: 0, rows: 0 });

  /* ---------------- hooks (see the file's head) ---------------- */
  const val = (d, r, k) => Overrides.val(d, r, k);  // #102: the override, when there is one
  const ov = (d, r, k, html) => Overrides.wrap(d, r, k, Revisions.wrap(d, r, k, html));   // #102 an overridden value in the Changed colour; #103 one a revision changed from Base
  const device = name => EstParts.device(name, mark);               // #104: a catalog part links here
  const notes = s => EstParts.notes(s, mark);                        // #104: part numbers inside notes link
  const marks = (d, r) => Overrides.marks(d, r) + Revisions.marks(d, r);   // #102 Added / Removed, comment marker; #103 R / Base chips, re-check
  const blockPills = (d, b) => Revisions.blockPills(d, b);       // #103 R / CO chips on a block header
  const blockTail = (d, b, cols) => Revisions.blockTail(d, b, cols);   // #103 rows only in the other document
  const tail = d => Revisions.tail(d);                            // #103 equipment only in a revision or change order
  const rowActs = (d, r) => Revisions.rowInfo(d, r) + Overrides.rowActs(d, r);   // #103 R / Base lines; #102 the row's fields, Comment (C) / Revert (R)
  const rowCells = (d, r) => EstParts.cell(r.pt ? val(d, r, "device") : val(d, r, "name"), r, d.summary.id) + Overrides.comments(d, r);   // #104 part card / Pick part, then #102 Comments
  EstParts.init({ paint: () => { if ($("main.est-view")) paintBody(); } });

  /* ---------------- small parts ---------------- */
  const pct = (c, n) => (n ? Math.round((100 * c) / n) : 0);
  // the home list's bar (estimates.css .prog), with the count in place of the percentage
  // the bar's colour by completion (estimates.css .prog[data-l]): 0 grey, up to a third red, two thirds yellow, then green,
  // every row checked blue (Selection)
  const level = (c, n) => { const p = n ? (100 * c) / n : 0; return !c ? "0" : c >= n ? "done" : p <= 100 / 3 ? "lo" : p <= 200 / 3 ? "mid" : "hi"; };
  const bar = (c, n) => `<span class="pr"><span class="prog" data-l="${level(c, n)}" title="${c} of ${n} rows checked"><i style="width:${pct(c, n)}%"></i></span><span class="pc">${c}/${n}</span></span>`;
  const units = q => (q === null || q === undefined || q === "" ? "" : `${esc(q)} ${q === 1 ? "unit" : "units"}`);
  const types = d => d.parsed.io_types || [];
  const words = () => S.q.trim().toLowerCase().split(/\s+/).filter(Boolean);
  function mark(s) {
    s = s == null ? "" : String(s);
    const W = words(); if (!W.length || !s) return esc(s);
    const low = s.toLowerCase(), on = new Array(s.length).fill(false);
    for (const w of W) { let i = low.indexOf(w); while (i >= 0) { on.fill(true, i, i + w.length); i = low.indexOf(w, i + w.length); } }
    let out = "", open = false;
    for (let i = 0; i < s.length; i++) {
      if (on[i] !== open) { out += on[i] ? "<mark>" : "</mark>"; open = on[i]; }
      out += esc(s[i]);
    }
    return out + (open ? "</mark>" : "");
  }
  const kb = k => `<span class="kbd">${k}</span>`;
  const label = s => (s ? s.label || "Base" : "");
  const typeText = s => (s.type === "revision" ? `Revision of ${label(JOB && JOB.docs.find(x => x.id === s.of)) || "Base"}` : s.type === "change" ? "Change order" : "Base");
  // the ESTIMATE card's Type: the kind and the document's label, each once ("Base", not "Base · Base")
  const typeLine = s => [...new Set([typeText(s), label(s)])].join(" · ");
  // a device with qty 0 (or none written) was listed, not priced: greyed
  const grey = r => !r.pt && !(+r.qty > 0) && !(typeof r.qty === "string" && r.qty.trim());
  const KIND = { controller: "controller", enclosure: "enclosure", power: "power supply" };

  /* ---------------- find: every document of the job ---------------- */
  function hits() {
    const W = words(); if (!W.length) return [];
    const out = [];
    for (const s of JOB ? JOB.docs : [{ id: S.id }]) {
      const d = doc(s.id); if (!d) continue;
      for (const b of d.parsed.blocks) for (const r of b.rows) {
        const h = [r.pt ? val(d, r, "name") : "", r.pt ? val(d, r, "device") : val(d, r, "name"), r.pt ? val(d, r, "notes") : ""].join(" ").toLowerCase();
        if (W.every(w => h.includes(w))) out.push({ id: s.id, label: label(s), b, r });
      }
    }
    return out;
  }

  /* ---------------- stage: the stacked document ---------------- */
  const visible = (d, r) => !(S.hide && checked(d, r.id)) || r.id === S.sel;
  function rowHTML(d, r) {
    const ck = checked(d, r.id), pt = r.pt;
    const cls = ["row", ck && "chk", r.id === S.sel && "sel", grey(r) && "grey", Overrides.rowCls(d, r)].filter(Boolean).join(" ");
    const dev = pt ? val(d, r, "device") : val(d, r, "name"), dq = pt ? val(d, r, "device_qty") : val(d, r, "qty");
    return `<tr class="${cls}" data-r="${esc(r.id)}"><td class="cbc"><input type="checkbox" data-ck="${esc(r.id)}"${ck ? " checked" : ""} aria-label="Check ${esc(r.name)}"></td>
      <td class="nm">${pt ? `<span>${ov(d, r, "name", mark(val(d, r, "name")))}</span>` : ""}${marks(d, r)}</td>
      ${types(d).map(t => { const v = pt ? val(d, r, "io")[t] : 0; return `<td class="n">${ov(d, r, "io." + t, +v || (typeof v === "string" && v.trim()) ? esc(v) : "")}</td>`; }).join("")}
      <td class="n">${dev ? ov(d, r, pt ? "device_qty" : "qty", esc(dq ?? "")) : ""}</td><td class="dvc">${dev ? ov(d, r, pt ? "device" : "name", device(dev)) : ""}</td><td class="nt">${pt ? ov(d, r, "notes", notes(val(d, r, "notes"))) : ""}</td></tr>`;
  }
  function blockHTML(d, b, i, P) {
    const [c, n] = P.blocks[b.id], shut = S.shut.has(b.id);
    const all = `<input type="checkbox" class="all" data-all="${esc(b.id)}"${n && c === n ? " checked" : ""}${n ? "" : " disabled"} aria-label="Check all of ${esc(b.name)}" title="Check all of ${esc(b.name)}">`;
    // the name: a click folds the block, a double-click renames it in place (#102: Overrides, the block's name override)
    const nm = val(d, b, "name"), un = `<span class="dot" aria-hidden="true">·</span><span class="u">${ov(d, b, "qty", units(val(d, b, "qty")))}</span>`;
    const title = Overrides.renaming(b) ? `<span class="bt ren">${Overrides.renInput(d, b)}${un}</span>`
      : `<button type="button" class="bt" data-act="bfold" data-b="${esc(b.id)}" aria-expanded="${!shut}" title="${shut ? "Expand" : "Collapse"} ${esc(nm)} · double-click the name to rename"><b>${ov(d, b, "name", esc(nm))}</b>${un}</button>`;
    const head = `<div class="bh">${all}${title}
      ${b.not_priced ? `<span class="epill np" title="Every device in this block is at qty 0: listed, not priced">Not priced</span>` : ""}${blockPills(d, b)}${Overrides.blockMarks(d, b)}<span class="sp"></span>${bar(c, n)}</div>`;
    if (shut) return `<section class="eblk${b.not_priced ? " np" : ""}" id="eb${i}" data-b="${esc(b.id)}">${head}</section>`;
    const T = types(d), pts = b.rows.filter(r => r.pt && visible(d, r)), devs = b.rows.filter(r => !r.pt && visible(d, r));
    const cols = T.length + 5;
    return `<section class="eblk${b.not_priced ? " np" : ""}" id="eb${i}" data-b="${esc(b.id)}">${head}
      <table class="et"><thead><tr><th class="cbc"></th><th>Point</th>${T.map(t => { const v = val(d, b, "io")[t]; return `<th class="n">${t}<b class="ct${+v ? "" : " z"}">${esc(v ?? 0)}</b></th>`; }).join("")}<th class="n">Qty</th><th>Device</th><th>Notes</th></tr></thead>
      <tbody>${pts.map(r => rowHTML(d, r)).join("")}
      ${devs.length ? `<tr class="sub"><td></td><td colspan="${cols - 1}"><span class="lab">Block devices</span></td></tr>${devs.map(r => rowHTML(d, r)).join("")}` : ""}
      ${!pts.length && !devs.length ? `<tr class="sub"><td></td><td colspan="${cols - 1}" class="muted">${b.rows.length ? "All checked" : "No rows"}</td></tr>` : ""}${blockTail(d, b, cols)}</tbody></table></section>`;
  }
  function stageHTML(d) {
    if (!d.parsed.blocks.length) return `<p class="empty">This workbook has no equipment blocks.</p>`;
    const P = progress(d);
    return d.parsed.blocks.map((b, i) => blockHTML(d, b, i, P)).join("") + tail(d);
  }
  function curBlock(d) { return d.parsed.blocks.find(b => b.id === S.cur) || d.parsed.blocks[0]; }
  const titleHTML = (d, b) => (b ? `<span class="ttl" id="ttl"><b class="ell">${esc(val(d, b, "name"))}</b><span class="dot" aria-hidden="true">·</span><span class="u">${units(val(d, b, "qty"))}</span></span>` : `<b>No blocks</b>`);
  function barHTML(d) {
    const docs = JOB ? JOB.docs : [];
    return `<div class="ch">${ib("back", "home", "Estimates (Esc)")}${ib("prev", "bprev", "Previous block")}${ib("next", "bnext", "Next block")}
      <div class="t">${titleHTML(d, curBlock(d))}</div>
      ${docs.length ? `<span class="pill docs" role="group" aria-label="Documents">${docs.map(s => `<button type="button" data-doc="${s.id}" aria-pressed="${s.id === S.id}" title="${esc(s.file)}">${esc(label(s))}</button>`).join("")}</span>` : ""}
      <button type="button" class="tg" data-act="hide" aria-pressed="${S.hide}" title="Hide checked rows (H)">Hide checked${kb("H")}</button>
      ${S.shut.size ? ib("unfold", "foldall", "Expand all blocks") : ib("fold", "foldall", "Collapse all blocks")}${ib("full", "full", "Fullscreen")}</div>`;
  }

  /* ---------------- TOC: documents and their blocks ---------------- */
  function tocHTML() {
    const docs = JOB ? JOB.docs : [{ id: S.id, label: "Base" }];
    return `<nav class="cell scroll toccell" aria-label="Contents"><div class="ch">${ib("back", "home", "Estimates (Esc)")}<b class="ell">${esc(JOB ? JOB.name : "")}</b></div>
      <div class="toc">${docs.map(s => {
        const d = doc(s.id), p = docProg(s), P = d && progress(d);
        return `<details${s.id === S.id ? " open" : ""}><summary><span class="ell">${esc(label(s))}</span><span class="c" title="${p.checked} of ${p.rows} rows checked">${p.checked}/${p.rows}</span></summary>
          ${d ? d.parsed.blocks.map(b => `<button class="sh${s.id === S.id && b.id === S.cur ? " on" : ""}${b.not_priced ? " np" : ""}" type="button" data-go="${s.id}" data-b="${esc(b.id)}"><span class="ell">${esc(val(d, b, "name"))}</span><span class="n">${P.blocks[b.id][0]}/${P.blocks[b.id][1]}</span></button>`).join("") : `<p class="muted sm tocload">Loading…</p>`}</details>`;
      }).join("")}</div></nav>`;
  }

  /* ---------------- right column ---------------- */
  const folded = k => (FOLD[k] ? " folded" : "");
  function findHTML() {
    if (!words().length) return "";
    const H = hits(), n = H.length;
    const ctl = `<span class="fc">${n ? `${S.hit + 1 > 0 ? S.hit + 1 + " / " : ""}${n}` : "0"}</span>${ib("prev", "hprev", "Previous hit (Shift+Enter)", n ? "" : "disabled")}${ib("next", "hnext", "Next hit (Enter)", n ? "" : "disabled")}`;
    return `<div class="cell pad efind${folded("find")}" id="efind">${Shell.foldHd("find", "Find", !FOLD.find, ctl)}<div class="fbody">${n ? `<div class="hits">${H.slice(0, 300).map((h, i) =>
      `<button type="button" class="hit${i === S.hit ? " on" : ""}" data-hit="${i}"><span class="lab ell">${esc(h.label)} · ${esc(doc(h.id) ? val(doc(h.id), h.b, "name") : h.b.name)}</span><span class="ell">${h.r.pt ? mark(h.r.name) + (h.r.device ? ` <span class="mono sm">${mark(h.r.device)}</span>` : "") : `<span class="muted">device</span> <span class="mono sm">${mark(h.r.name)}</span>`}</span>${h.r.pt && h.r.notes && words().some(w => h.r.notes.toLowerCase().includes(w)) ? `<span class="muted sm ell">${mark(h.r.notes)}</span>` : ""}</button>`).join("")}${n > 300 ? `<p class="muted sm">${n - 300} more: narrow the search.</p>` : ""}</div>` : `<p class="muted sm">Nothing matches in ${JOB && JOB.docs.length > 1 ? "this job's documents" : "this estimate"}.</p>`}</div></div>`;
  }
  function estHTML(d) {
    const s = d.summary, P = progress(d), jp = jobProg(), many = JOB && JOB.docs.length > 1;
    const name = s.job ? s.job.name : s.project || s.file;
    return `<div class="cell hd pad${folded("est")}" id="estcard">${Shell.foldHd("est", "Estimate", !FOLD.est)}<h2 class="dname">${esc(name)}</h2><dl class="kv">
      ${s.job ? `<dt>Job no.</dt><dd class="jno">${s.job.number ? cp(s.job.number) : `<span class="muted">none</span>`}<a class="jlink" href="/jobs/#${encodeURIComponent(s.job.id)}" title="Open in Submittals: the job's drawings">Drawings${Shell.svgI("next")}</a></dd>` : `<dt>Job</dt><dd>No job yet</dd>`}
      <dt>Estimator</dt><dd><input class="fld" data-ef="estimator" value="${esc(s.estimator)}" placeholder="${s.author ? esc(s.author) + "?" : "Not set"}" aria-label="Estimator">${!s.estimator && s.author ? `<button type="button" class="link" data-act="use-author">Use ${esc(s.author)}?</button>` : ""}</dd>
      <dt>File</dt><dd class="mono sm"><button type="button" class="link fopen" data-act="open-file" title="Open in Excel">${esc(s.file)}</button>${FILE_MSG[s.id] ? `<span class="fmsg" role="alert">${esc(FILE_MSG[s.id])}</span>` : ""}</dd>
      <dt>Type</dt><dd>${esc(typeLine(s))}</dd>
      <dt>Template</dt><dd>${s.template === "old" ? "old (.xlsm)" : "2026"}</dd>
      <span class="sep"></span>
      <dt>${many ? esc(label(s)) : "Progress"}</dt><dd>${bar(P.checked, P.rows)}</dd>
      ${many ? `<dt>Job</dt><dd>${bar(jp.checked, jp.rows)}</dd>` : ""}
      </dl>${Revisions.est(d)}${Overrides.allComments(d)}${S.err ? `<p class="emsg" role="alert">${esc(S.err)}</p>` : ""}</div>`;
  }
  function rowHTMLCard(d) {
    const r = S.sel && d.rows.get(S.sel);
    if (!r) return `<div class="cell band pad${folded("row")}" id="rowcard">${Shell.foldHd("row", "Row", !FOLD.row)}<dl class="kv"></dl><p class="hint">Select a point or device. ${kb("↑")} ${kb("↓")} move, ${kb("Space")} ticks it.</p></div>`;
    const pt = r.pt;
    // the row's values are the ROW card's fields (Overrides.rowActs, editable at once): here only what they don't show
    return `<div class="cell band pad${folded("row")}" id="rowcard">${Shell.foldHd("row", pt ? "Point" : "Device", !FOLD.row)}<h2 class="dname">${ov(d, r, "name", esc(val(d, r, "name")))}</h2><dl class="kv">
      <dt>Block</dt><dd>${ov(d, r.b, "name", esc(val(d, r.b, "name")))}${r.b.not_priced ? " · Not priced" : ""}${!pt && grey(r) ? " · not priced" : ""}</dd>
      ${!pt && KIND[r.kind] ? `<dt>Kind</dt><dd>${KIND[r.kind]}</dd>` : ""}
      <dt>Sheet row</dt><dd class="mono sm">${r.added ? "added, not in the workbook" : `${esc(d.parsed.sheet || "")} · ${esc(r.row)}`}</dd>
      <dt>Checked</dt><dd>${checked(d, r.id) ? "Yes" : "No"}</dd>
      </dl>${rowActs(d, r)}</div>${rowCells(d, r)}`;
  }
  function asideHTML(d) {
    return `<aside class="col ecol">${Guide.cell() ?? findHTML() + estHTML(d) + rowHTMLCard(d)}</aside>`;
  }

  /* ---------------- paint ---------------- */
  function body() {
    const d = doc(S.id);
    if (!d) return `<main class="body sheet est-view notoc"><section class="cell stagecell"><div class="ch">${ib("back", "home", "Estimates (Esc)")}<div class="t"><b>${S.err ? "Estimate not found" : "Loading…"}</b></div></div><div class="stg scroll">${S.err ? `<p class="empty">${esc(S.err)}</p>` : ""}</div></section><aside class="col ecol"></aside></main>`;
    if (!S.cur || !d.parsed.blocks.some(b => b.id === S.cur)) S.cur = d.parsed.blocks.length ? d.parsed.blocks[0].id : null;
    return `<main class="body sheet est-view${S.toc ? "" : " notoc"}">${tocHTML()}
      <section class="cell stagecell">${barHTML(d)}<div class="stg scroll" id="stg" tabindex="-1">${stageHTML(d)}</div></section>${asideHTML(d)}</main>`;
  }
  // redraw the <main>, keeping the scroll positions (the stage, the TOC, the right column)
  function paintBody() {
    const m = $("main.body"); if (!m) return A.paint();
    const keep = ["#stg", ".toccell", ".ecol"].map(s => { const el = $(s); return el ? el.scrollTop : 0; });
    Overrides.before();   // #102: the field being typed in (or the cell edited in place) carries over
    m.outerHTML = body();
    ["#stg", ".toccell", ".ecol"].forEach((s, i) => { const el = $(s); if (el) el.scrollTop = keep[i]; });
    painted();
  }
  // after the <main> is drawn (app.js calls it after a full paint): follow the scroll; go where open() was asked to
  function painted() {
    const st = $("#stg");
    if (st) { st.addEventListener("scroll", track, { passive: true }); track(); }
    if (S.go && doc(S.id)) { const g = S.go; S.go = null; if (g.row) showRow(g.row); else if (g.block) toBlock(g.block); }
    EstParts.painted();
    Overrides.painted();
  }
  // the header bar's title (and the TOC's current block) follow the block in view
  function track() {
    const d = doc(S.id), st = $("#stg"); if (!d || !st) return;
    const y = st.getBoundingClientRect().top + 44;
    let cur = null;
    for (const el of $$(".eblk", st)) { if (el.getBoundingClientRect().top <= y) cur = el.dataset.b; else break; }
    cur = cur || (d.parsed.blocks[0] || {}).id;
    // a block jumped to (TOC, prev / next) that can't reach the top, because the document ends: it stays current
    if (st.scrollTop < st.scrollHeight - st.clientHeight - 1) S.pin = null;
    else if (S.pin && blockEl(S.pin)) cur = S.pin;
    // the scrollbar track beside the sticky header takes its colour (a Not priced block's is greyed, viewer.css)
    const top = $$(".eblk", st).find(el => el.getBoundingClientRect().bottom > st.getBoundingClientRect().top);
    st.classList.toggle("np", !!top && top.classList.contains("np"));
    if (cur === S.cur) return;
    S.cur = cur;
    const t = $(".stagecell .ch .t"); if (t) t.innerHTML = titleHTML(d, curBlock(d));
    $$(".toc .sh").forEach(b => b.classList.toggle("on", b.dataset.go === S.id && b.dataset.b === cur));
  }
  const blockEl = id => $$(".eblk").find(el => el.dataset.b === id);
  function toBlock(id) {
    const st = $("#stg"), el = blockEl(id); if (!st || !el) return;
    st.scrollTop += el.getBoundingClientRect().top - st.getBoundingClientRect().top;
    S.pin = id; S.cur = null; track();
  }
  // the row in view, under its block's sticky header and the table's column titles
  function showRow(id) {
    const tr = $$("tr[data-r]").find(t => t.dataset.r === id), st = $("#stg"); if (!tr || !st) return;
    const r = tr.getBoundingClientRect(), s = st.getBoundingClientRect(), top = s.top + 90, bot = s.bottom - 16;
    if (r.top < top || r.bottom > bot) st.scrollTop += r.top - (s.top + s.height / 2);
  }

  /* ---------------- actions ---------------- */
  function setHash() {
    const h = `#${S.id}` + (S.sel ? "/" + encodeURIComponent(S.sel) : "");
    if (location.hash !== h) history.replaceState(null, "", h);
  }
  function select(id, scroll) {
    const d = doc(S.id); if (!d) return;
    S.sel = id && d.rows.has(id) ? id : null;
    if (S.sel) { const r = d.rows.get(S.sel); S.shut.delete(r.b.id); }
    setHash(); paintBody();
    if (S.sel && scroll) showRow(S.sel);
  }
  // check / uncheck rows of the open document: shown at once, saved in order; a refused save puts them back
  function setChecks(ids, on) {
    const d = doc(S.id); if (!d || !ids.length) return;
    const before = {}, body = {};
    const rc = { ...d.state.recheck };
    ids.forEach(id => { before[id] = checked(d, id); body[id] = on; if (on) { d.state.checks[id] = true; delete d.state.recheck[id]; } else delete d.state.checks[id]; });
    S.err = "";
    paintBody();
    const eid = S.id;
    saving = saving.then(async () => {
      const res = await fetch(`${API}/${eid}/checks`, { method: "PUT", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ checks: body }) });
      if (!res.ok) { const out = await res.json().catch(() => ({})); throw new Error(out.message || `Error ${res.status}`); }
    }).catch(e => {
      ids.forEach(id => { if (before[id]) d.state.checks[id] = true; else delete d.state.checks[id]; if (rc[id]) d.state.recheck[id] = rc[id]; });
      S.err = `Not saved: ${e.message || e}`;
      if (S.id === eid) paintBody();
    });
  }
  // the estimator (E17): set here or on the home list's info card, through the same PUT; the Jobs panel's Estimator row
  // reads it from /api/estimating/jobs/<job>
  async function setEstimator(v) {
    const d = doc(S.id); if (!d || v.trim() === d.summary.estimator) return;
    try {
      const res = await fetch(`${API}/${d.summary.id}`, { method: "PUT", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ estimator: v }) });
      const out = await res.json().catch(() => ({}));
      if (!res.ok) throw new Error(out.message || `Error ${res.status}`);
      d.summary.estimator = out.estimator; S.err = "";
      const j = JOB && JOB.docs.find(x => x.id === out.id); if (j) j.estimator = out.estimator;
    } catch (e) { S.err = `Not saved: ${e.message || e}`; }
    if (doc(S.id) === d) paintBody();
  }
  // the FILE row opens the workbook in Excel: the server opens a read-only copy of the stored upload (routes.py › open)
  const FILE_MSG = {};
  async function openFile() {
    const d = doc(S.id); if (!d) return;
    const id = d.summary.id;
    try {
      const res = await fetch(`${API}/${id}/open`, { method: "POST" });
      const out = await res.json().catch(() => ({}));
      if (!res.ok) throw new Error(out.message || `Error ${res.status}`);
      delete FILE_MSG[id];
    } catch (e) { FILE_MSG[id] = `Not opened: ${e.message || e}`; }
    if (doc(S.id) === d) paintBody();
  }
  function toggleRow(id) { const d = doc(S.id); if (d && d.rows.has(id) && !d.rows.get(id).removed) setChecks([id], !checked(d, id)); }
  function toggleBlock(bid) {
    const d = doc(S.id), b = d && d.parsed.blocks.find(x => x.id === bid), L = b ? live(b) : []; if (!L.length) return;
    const all = L.every(r => checked(d, r.id));
    setChecks(L.filter(r => checked(d, r.id) === all).map(r => r.id), !all);
  }
  function step(dir) {
    const ids = $$("tr[data-r]").map(t => t.dataset.r); if (!ids.length) return;
    const i = ids.indexOf(S.sel);
    select(ids[i < 0 ? (dir > 0 ? 0 : ids.length - 1) : Math.max(0, Math.min(ids.length - 1, i + dir))], true);
  }
  function stepBlock(dir) {
    const d = doc(S.id); if (!d) return;
    const L = d.parsed.blocks, i = L.findIndex(b => b.id === S.cur), b = L[Math.max(0, Math.min(L.length - 1, i + dir))];
    if (b) toBlock(b.id);
  }
  function toggleToc() {
    S.toc = !S.toc;
    const m = $("main.body.sheet");
    Shell.morph(() => {
      if (!m) return paintBody();
      m.classList.toggle("notoc", !S.toc);
      const b = $("[data-act=toc]"); if (b) b.setAttribute("aria-pressed", S.toc);
      const on = S.toc && $(".toc .sh.on"); if (on) on.scrollIntoView({ block: "center", container: "nearest" });
    });
  }
  function toggleHide() { S.hide = !S.hide; paintBody(); if (S.sel) showRow(S.sel); }
  function foldAll() {
    const d = doc(S.id); if (!d) return;
    if (S.shut.size) S.shut.clear(); else d.parsed.blocks.forEach(b => S.shut.add(b.id));
    paintBody(); if (!S.shut.size && S.cur) toBlock(S.cur);
  }
  function fold(t) {
    const k = t.dataset.k; FOLD[k] = !FOLD[k]; Shell.store("se-fold", FOLD);
    const box = t.parentElement;
    Shell.morph(() => { box.classList.toggle("folded", !!FOLD[k]); t.setAttribute("aria-expanded", !FOLD[k]); t.title = FOLD[k] ? "Unfold" : "Fold"; });
  }
  // step through the find hits (crossing documents of the job)
  function stepHit(dir) {
    const H = hits(); if (!H.length) return;
    S.hit = S.hit < 0 ? (dir > 0 ? 0 : H.length - 1) : (S.hit + dir + H.length) % H.length;
    goHit(H[S.hit]);
  }
  function goHit(h) {
    if (h.id !== S.id) { location.hash = `#${h.id}/${encodeURIComponent(h.r.id)}`; return; }   // the router opens it
    select(h.r.id, true);
  }

  /* ---------------- open / close ---------------- */
  async function open(id, row) {
    const same = S.id === id;
    if (!same) { S.id = id; S.sel = null; S.cur = null; S.shut.clear(); S.err = ""; }   // the find text and its current hit stay: hits cross documents
    if (!doc(id)) { A.paint(); try { await load(id); } catch (e) { S.err = "No such estimate. It may have been deleted."; A.paint(); return; } }
    if (S.id !== id) return;
    const d = doc(id);
    S.sel = row && d.rows.has(row) ? row : same ? S.sel : null;
    if (S.sel) S.shut.delete(d.rows.get(S.sel).b.id);
    S.go = S.sel ? { row: S.sel } : S.goBlock ? { block: S.goBlock } : null;
    S.goBlock = null;
    if (!JOB || !JOB.docs.some(s => s.id === id)) await job(id);
    if (S.id !== id) return;
    if ($("main.est-view")) paintBody(); else A.paint();
    setHash();
  }
  // the job's documents (the home list's entry), then each of them, for the TOC, the document pill and find
  async function job(id) {
    try {
      const home = await Shell.getJSON(API);
      JOB = home.find(g => g.docs.some(s => s.id === id)) || null;
    } catch (_) { JOB = null; }
    if (!JOB) return;
    const want = JOB.docs.filter(s => !D[s.id]);
    Promise.all(want.map(s => load(s.id).catch(() => null))).then(() => { if ($("main.est-view")) paintBody(); });
  }
  function close() { for (const k of Object.keys(D)) delete D[k]; JOB = null; S.id = null; S.sel = null; S.q = ""; S.hit = -1; Overrides.reset(); }

  /* ---------------- events (app.js routes them here while the viewer is open) ---------------- */
  function click(e) {
    if (Overrides.click(e)) return true;
    const t = e.target.closest("[data-ck],[data-all],[data-act],[data-doc],[data-go],[data-hit],tr[data-r]"); if (!t) return false;
    const d = t.dataset;
    if (d.ck != null) { S.sel = d.ck; setHash(); toggleRow(d.ck); return true; }
    if (d.all != null) { e.preventDefault(); toggleBlock(d.all); return true; }
    if (d.doc) {   // a document chip; a revision chip (#103) also names the row to open there
      if (d.doc !== S.id) location.hash = "#" + d.doc + (d.row ? "/" + encodeURIComponent(d.row) : "");
      else if (d.row) select(d.row, true);
      return true;
    }
    if (d.go) {
      if (d.go !== S.id) { S.goBlock = d.b; location.hash = "#" + d.go; return true; }
      toBlock(d.b); return true;
    }
    if (d.hit != null) { S.hit = +d.hit; const h = hits()[S.hit]; if (h) goHit(h); return true; }
    switch (d.act) {
      case "home": A.home(JOB && JOB.key); return true;
      case "toc": toggleToc(); return true;
      case "hide": toggleHide(); return true;
      case "bfold": {   // on the name, the fold waits a moment: a double-click there renames the block instead
        const id = d.b, go = () => { if (S.shut.has(id)) S.shut.delete(id); else S.shut.add(id); paintBody(); };
        clearTimeout(S.ft);
        if (!e.target.closest("b")) { go(); return true; }
        if (e.detail >= 2) { Overrides.rename(id); return true; }
        S.ft = setTimeout(go, 240); return true;
      }
      case "foldall": foldAll(); return true;
      case "bprev": stepBlock(-1); return true;
      case "bnext": stepBlock(1); return true;
      case "full": { const s = $(".stagecell"); if (document.fullscreenElement) document.exitFullscreen(); else if (s) s.requestFullscreen(); return true; }
      case "fold": fold(t); return true;
      case "hprev": stepHit(-1); return true;
      case "hnext": stepHit(1); return true;
      case "open-file": openFile(); return true;
      case "use-author": { const x = doc(S.id); if (x) setEstimator(x.summary.author); return true; }
    }
    if (t.matches("tr[data-r]")) { if (!e.target.closest("[data-copy],a,button")) select(d.r); return true; }
    return false;
  }
  // keydown outside text fields (app.js leaves checkboxes to us: Space on one is a check, like Space on a row)
  function key(e) {
    if (e.key === "ArrowDown" || e.key === "ArrowUp") { e.preventDefault(); step(e.key === "ArrowDown" ? 1 : -1); return true; }
    if (e.key === " ") {
      if (e.target.closest && e.target.closest("button,a,summary,[role=button]")) return false;
      e.preventDefault();
      const ck = e.target.dataset && e.target.dataset.ck;
      if (ck) { S.sel = ck; toggleRow(ck); } else if (e.target.dataset && e.target.dataset.all) toggleBlock(e.target.dataset.all);
      else if (S.sel) toggleRow(S.sel);
      return true;
    }
    if (Overrides.key(e)) return true;
    if (e.key === "e" || e.key === "E") { e.preventDefault(); return Overrides.edit() || true; }
    if (e.key === "c" || e.key === "C") { e.preventDefault(); return Overrides.comment() || true; }
    if (e.key === "r" || e.key === "R") { e.preventDefault(); return Overrides.askRevert() || true; }
    if (e.key === "t" || e.key === "T") { toggleToc(); return true; }
    if (e.key === "h" || e.key === "H") { toggleHide(); return true; }
    if (e.key === "Escape") {
      if (document.fullscreenElement) return true;
      if (S.sel) select(null); else A.home(JOB && JOB.key);
      return true;
    }
    return false;
  }
  // the header box finds as you type; Enter / Shift+Enter step through the hits, Esc clears it (then leaves it)
  function input(v) {
    S.q = v; S.hit = -1;
    clearTimeout(qT); qT = setTimeout(paintBody, 60);
  }
  // a field of the ESTIMATE card saves on change (Enter or leaving it); Esc puts the saved value back
  function change(e) { if (e.target.dataset.ef === "estimator") { setEstimator(e.target.value); return true; } return false; }
  function fieldKey(e) {
    if (!(e.target.dataset && e.target.dataset.ef)) return false;
    if (e.key === "Enter") { e.preventDefault(); e.target.blur(); return true; }
    if (e.key === "Escape") { const d = doc(S.id); if (d) e.target.value = d.summary.estimator; e.target.blur(); return true; }
    return false;
  }
  function qKey(e) {
    if (e.key === "Enter") { e.preventDefault(); clearTimeout(qT); if (S.hit < 0) paintBody(); stepHit(e.shiftKey ? -1 : 1); return true; }
    if (e.key === "Escape") { e.preventDefault(); if (e.target.value) { e.target.value = ""; input(""); } else e.target.blur(); return true; }
    return false;
  }
  const tools = () => ib("toc", "toc", "Contents (T)", `aria-pressed="${S.toc}"`);

  Revisions.init({ doc, job: () => JOB });
  Overrides.init({
    doc, id: () => S.id, sel: () => S.sel, prep, paint: paintBody, select, toBlock,
    folded: k => !!FOLD[k], unfold: k => { if (FOLD[k]) { FOLD[k] = false; Shell.store("se-fold", FOLD); } },
  });
  return {
    init(ctx) { A = ctx; }, open, close, body, tools, painted, paintBody, click, key, input, qKey, change, fieldKey,
    q: () => S.q, placeholder: "Find points, devices, notes", level,
  };
})();
