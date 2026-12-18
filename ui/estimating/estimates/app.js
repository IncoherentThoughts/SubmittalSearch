/* The Estimates tab, the Estimating section's one tab (DESIGN.md › Estimating › Getting estimates in, Layout): the home
 * list of jobs with estimates, adding workbooks, and the estimate viewer (viewer.js).
 * Routes (the hash, as on the Jobs tab):  #  the home list    #<estimate id>[/<row id>]  that estimate in the viewer
 *   Centre: the jobs with estimates (name, number, estimator, documents, progress), newest first, filtered as you type in
 *           the header search box ("/" focuses it: the shell's handler). A click selects a row; a click on the selected
 *           row, or its Open button (shown at the row's end while it is selected), opens its job's Base in the viewer
 *           (Enter in the box opens the only match). A right click on a row (or the menu key) selects it and opens its
 *           menu (/shell/menu.js): Mark completed (every row checked, 100%), Reset (no row checked, 0%) and Delete…
 *           (red), each through a confirm dialog centred over the page: PUT …/<id>/progress {done}, DELETE …/<id>.
 *           A click on empty space (the blank list below the rows, the page, the empty right column) clears the
 *           selection, as Esc does.
 *   Landing the fetch-style numbers panel (landing.js), placed per Landing.where (a review switch, ?landing=a|b|c|d),
 *           shown while the box is empty and nothing is being added.
 *   Right:  the count, then the selected job (its name opens the job on the Submittals Jobs tab) and its documents (an
 *           info card each: job, type, estimator), or, while adding, one row per dropped file (job, type, Add). Job
 *           fields are JobPick boxes (jobpick.js).
 *   +       (header tools, in the viewer too) opens the drop zone over the list: drop files or click to browse. Dragging
 *           files onto the page opens it too. Esc closes it, then clears the selection.
 *   Guide   the header's Guide link, the ? button by the box and the ? key (the shell's Guide frame; content: guide.js).
 * API: /api/estimating/... (estimating/routes.py). */
(function () {
  "use strict";
  const { $, $$, esc } = Shell;
  const PH = "Filter estimates";
  const API = "/api/estimating/estimates";
  const NOJOB = "No job yet";
  const S = { view: "home", home: [], lib: [], q: "", sel: null, drop: false, rows: [], err: "" };
  let rowSeq = 0;

  /* ---------------- frame: the header, then the home list or the viewer ---------------- */
  function header() {
    const est = S.view === "est", ph = est ? Viewer.placeholder : PH;
    return Shell.header({
      section: "Estimating", tab: "Estimates", home: { href: "#", label: "Estimates home" },
      nav: `<button class="tab gd-link" type="button" data-act="guide" aria-pressed="${Guide.isOpen()}" title="Keys and what the page does (?)">Guide</button>`,
      search: `<input id="q" type="search" autocomplete="off" spellcheck="false" aria-label="${ph}" placeholder="${ph}" value="${esc(est ? Viewer.q() : S.q)}"><button class="ico gd-q" type="button" data-act="guide" aria-pressed="${Guide.isOpen()}" aria-label="Guide (?)" title="Guide (?)">?</button>`,
      tools: (est ? Viewer.tools() : "") + Shell.ib("plus", "add", "Add estimates", `aria-pressed="${S.drop && !est}"`),
    });
  }
  // the landing panel's place (Landing.where, a review switch): a the right column, b a band over the list (#land),
  // c first in the list's scroll (the list is then see-through and its rows sit in a cell of their own, .elist),
  // d a slim left column (#land) as wide as the right one
  const homeBody = () => `<main class="body est land-${Landing.where}">
      ${Landing.where === "d" ? `<aside class="col scroll" id="land"></aside>` : ""}<div class="col estmain"><div id="drop"></div>${Landing.where === "b" ? `<div id="land"></div>` : ""}<div class="${Landing.where === "c" ? "" : "cell "}scroll grow" id="list" tabindex="-1"></div></div>
      <aside class="col scroll" id="side"></aside>
    </main>`;
  // a change of view (or the Guide) redraws the header and the body; inside a view each part repaints on its own
  function paint() {
    const q = document.activeElement && document.activeElement.id === "q";
    $("#frame").innerHTML = header() + (S.view === "est" ? Viewer.body() : homeBody());
    document.title = "SubmittalSearch · Estimates";
    if (S.view === "est") Viewer.painted(); else render();
    if (q) { const i = $("#q"); i.focus(); i.setSelectionRange(i.value.length, i.value.length); }
  }
  $("#app").innerHTML = `<div id="frame" style="display:contents"></div>
    <input type="file" id="pick" accept=".xlsx,.xlsm" multiple hidden>`;

  /* ---------------- routes: # the list, #<id>[/<row id>] an estimate ---------------- */
  const go = h => { if (location.hash !== h) location.hash = h; else route(); };
  function route() {
    const p = location.hash.slice(1).split("/").map(decodeURIComponent);
    if (/^[0-9a-f]{16}$/.test(p[0] || "")) {
      const was = S.view; S.view = "est"; S.drop = false;
      if (was !== "est") paint();
      return Viewer.open(p[0], p[1] || null);
    }
    if (S.view === "est") { Viewer.close(); S.view = "home"; paint(); }
    return load();
  }
  Viewer.init({
    paint,
    home(key) { if (key) S.sel = key; go("#"); },
  });

  /* ---------------- data ---------------- */
  const getJSON = Shell.getJSON;
  async function load() {
    try { S.home = await getJSON(API); S.err = ""; } catch (e) { S.err = "Could not load the estimates."; }
    if (S.sel && !S.home.some(g => g.key === S.sel)) S.sel = null;
    Landing.reload();                                  // the landing's numbers follow every change (render waits for them)
    render();
  }
  Landing.ready(() => render());
  async function loadLib() {
    try { S.lib = await getJSON("/api/estimating/library"); } catch (_) { S.lib = []; }
  }
  // the Job fields' picker (jobpick.js): the library list fetched once, filtered as you type
  JobPick.init({ jobs: () => S.lib, text: j => jobText(j), none: NOJOB });
  const jobsHref = j => "/jobs/#" + encodeURIComponent(j.id);
  const jobText = j => (j.number ? `${j.number} · ${j.name}` : j.name);
  const jobByText = t => { t = (t || "").trim(); return !t || t === NOJOB ? null : S.lib.find(j => jobText(j) === t) || S.lib.find(j => j.number && j.number === t) || undefined; };
  const docsOf = jobId => (S.home.find(g => g.job && g.job.id === jobId) || { docs: [] }).docs;
  // Base when the job has none yet, else Revision of its newest Base or revision (DESIGN.md › Getting estimates in, E11)
  function defaultType(jobId, except) {
    const docs = jobId ? docsOf(jobId).filter(d => d.id !== except) : [];
    const chain = docs.filter(d => d.type === "base" || d.type === "revision");
    if (!docs.some(d => d.type === "base")) return "base";
    chain.sort((a, b) => (a.uploaded < b.uploaded ? 1 : -1));
    return "revision:" + chain[0].id;
  }
  function typeOptions(jobId, value, except) {
    const docs = jobId ? docsOf(jobId).filter(d => d.id !== except && (d.type === "base" || d.type === "revision")) : [];
    const o = [["base", "Base"], ...docs.map(d => ["revision:" + d.id, `Revision of ${d.label}`]), ["change", "Change order"]];
    return o.map(([v, l]) => `<option value="${v}"${v === value ? " selected" : ""}${!jobId && v !== "base" ? " disabled" : ""}>${esc(l)}</option>`).join("");
  }
  const typeValue = d => (d.type === "revision" ? "revision:" + d.of : d.type);
  const splitType = v => { const [type, of] = (v || "base").split(":"); return { type, of: of || "" }; };

  /* ---------------- home list ---------------- */
  const visible = () => {
    const words = S.q.toLowerCase().split(/\s+/).filter(Boolean);
    return S.home.filter(g => { const h = [g.name, g.number, g.estimator, ...g.docs.map(d => d.file)].join(" ").toLowerCase(); return words.every(w => h.includes(w)); });
  };
  const pct = (c, n) => (n ? Math.round((100 * c) / n) : 0);
  const chip = d => `<span class="dchip ${d.label === "Base" ? "b" : d.label[0] === "R" ? "r" : "co"}" title="${esc(d.file)}">${esc(d.label)}</span>`;
  const bar = (c, n) => `<span class="prog" data-l="${Viewer.level(c, n)}" title="${c} of ${n} rows checked"><i style="width:${pct(c, n)}%"></i></span><span class="pc">${pct(c, n)}%</span>`;
  function listHTML() {
    if (S.err) return `<p class="empty">${esc(S.err)}</p>`;
    if (!S.home.length) return `<div class="empty center"><p class="lab">Estimates</p><p>No estimates yet.</p><p class="muted">Press <span class="kbd">+</span> or drop workbooks on the page to add them.</p></div>`;
    const L = visible();
    // a click selects a row (its documents in the right panel); a click on the selected row, or its Open button, opens
    // its job's Base (else its first document) in the viewer
    const rows = L.map(g => { const on = g.key === S.sel; return `<div class="erow${on ? " on" : ""}" data-key="${esc(g.key)}"><a class="elink" href="#${openId(g)}" title="${on ? "Open" : "Select"} ${esc(g.name)}" aria-current="${on}">
        <span class="nm ell">${esc(g.name)}</span>${g.job ? `<span>${esc(g.number)}</span>` : `<span class="nj">${NOJOB}</span>`}<span class="ell">${esc(g.estimator)}</span>
        <span class="docs">${g.docs.map(chip).join("")}</span><span class="pr">${bar(g.checked, g.rows)}</span></a>
        <span class="eo">${on ? `<a class="eopen${S.justSel === g.key ? " in" : ""}" href="#${openId(g)}" title="Open ${esc(g.name)} (Enter)">Open${Shell.svgI("next")}</a>` : ""}</span></div>`; }).join("");
    return `<div class="erow ehead"><span class="elink"><span>Job</span><span>No.</span><span>Estimator</span><span>Documents</span><span>Progress</span></span><span></span></div>
      ${rows || `<p class="empty">No estimate matches.</p>`}`;
  }

  const openId = g => (g.docs.find(d => d.label === "Base") || g.docs[0]).id;
  // the landing panel: on the plain home list (no filter, not adding), once there are estimates
  const landing = () => (!S.q.trim() && !S.drop && !S.err && S.home.length ? Landing.html() : "");

  /* ---------------- right panel ---------------- */
  function countCell() {
    const L = visible();
    return `<div class="cell band pad"><div class="lab">Estimates</div><div class="stat">${L.length}</div></div>`;
  }
  function docCard(g, d) {
    const jobId = d.job ? d.job.id : "";
    const sug = !d.estimator && d.author ? `<button type="button" class="link" data-act="use-author" data-id="${d.id}">Use ${esc(d.author)}?</button>` : "";
    return `<div class="cell ecard" data-id="${d.id}">
      <div class="ch">${chip(d)}<b class="ell" title="${esc(d.file)}">${esc(d.file)}</b></div>
      <div class="pad">
        <dl class="kv">
          <dt>Job</dt><dd>${JobPick.field('data-f="job" aria-label="Job"', d.job)}</dd>
          <dt>Type</dt><dd><select class="fld" data-f="type" aria-label="Type"${jobId ? "" : " disabled"}>${typeOptions(jobId, typeValue(d), d.id)}</select></dd>
          <dt>Estimator</dt><dd><input class="fld" data-f="estimator" value="${esc(d.estimator)}" placeholder="${d.author ? esc(d.author) + "?" : "Not set"}" aria-label="Estimator">${sug}</dd>
          <dt>Added</dt><dd class="mono sm">${esc((d.uploaded || "").slice(0, 16).replace("T", " "))}</dd>
          <dt>Blocks</dt><dd class="mono sm">${d.blocks} · ${d.rows} rows · ${d.template === "old" ? "old template" : "2026 template"}</dd>
          <dt>Progress</dt><dd class="pr">${bar(d.checked, d.rows)}</dd>
        </dl>
        <p class="msg" data-msg="${d.id}"></p>
      </div></div>`;
  }
  function selectedCells() {
    const g = S.home.find(x => x.key === S.sel);
    if (!g) return "";
    // a linked job's name opens it on the Submittals Jobs tab (its renders); the section link is a deep link, by library id
    const nm = g.job ? `<a class="gname glink" href="${jobsHref(g.job)}" title="Open in Submittals: the job's drawings">${esc(g.name)}<span class="garr" aria-hidden="true">${Shell.svgI("next")}</span></a>` : `<div class="gname">${esc(g.name)}</div>`;
    return `<div class="cell hd pad"><div class="lab">${g.job ? esc(g.number || "Job") : NOJOB}</div>${nm}</div>` + g.docs.map(d => docCard(g, d)).join("");
  }
  function addCells() {
    const pending = S.rows.filter(r => !r.done).length;
    return `<div class="cell"><div class="ch"><b>Add estimates</b><span class="muted sm">${S.rows.length ? `${pending} to add` : ""}</span><span style="flex:1"></span>${Shell.ib("x", "close-drop", "Close")}</div>
      ${S.rows.length ? S.rows.map(addRow).join("") : `<p class="empty sm">Drop workbooks on the zone, or click it to browse. Each file gets a row here.</p>`}</div>`;
  }
  // a revision's carry-over (#103): the job's checklist now covers it; what didn't match is listed on its Estimate card
  function carried(d) {
    const c = d.carry; if (!c) return "";
    const n = (c.unmatched || []).length, re = (c.rechecked || []).length;
    return ` Checklist carried over: ${c.checks} tick${c.checks === 1 ? "" : "s"}${re ? `, ${re} to re-check` : ""}${n ? `, ${n} didn't match (see its Estimate card)` : ""}.`;
  }
  function addRow(r) {
    const head = `<div class="ar-h"><b class="ell" title="${esc(r.name)}">${esc(r.name)}</b>${r.done ? chip(r.done) : ""}</div>`;
    if (r.busy) return `<div class="arow">${head}<p class="muted sm">${r.busy}</p></div>`;
    if (r.error) return `<div class="arow err">${head}<p class="sm">${esc(r.error)}</p><div class="acts"><button type="button" class="btn ghost" data-act="row-x" data-row="${r.k}">Dismiss</button></div></div>`;
    if (r.done) return `<div class="arow ok">${head}<p class="muted sm">Added${r.done.job ? ` to ${esc(r.done.job.name)}` : ` · ${NOJOB}`}.${carried(r.done)}</p></div>`;
    const p = r.preview || {};
    const info = [p.project, p.template === "old" ? "old template" : "2026 template", `${p.blocks} blocks`].filter(Boolean).map(esc).join(" · ");
    return `<div class="arow" data-row="${r.k}">${head}<p class="muted sm ell">${info}</p>
      <label class="fl"><span class="lab">Job</span>${JobPick.field('data-rf="job"', r.job)}</label>
      <label class="fl"><span class="lab">Type</span><select class="fld" data-rf="type"${r.job ? "" : " disabled"}>${typeOptions(r.job && r.job.id, r.type)}</select></label>
      <div class="acts"><button type="button" class="btn ghost" data-act="row-x" data-row="${r.k}">Remove</button><button type="button" class="btn primary" data-act="row-add" data-row="${r.k}">Add</button></div></div>`;
  }

  function render() {
    if (S.view !== "home") return;
    const list = $("#list"); if (!list) return;
    const st = list.scrollTop;
    const c = Landing.where === "c";
    list.innerHTML = c ? landing() + `<div class="cell elist">${listHTML()}</div>` : listHTML();
    if (Landing.where === "b" || Landing.where === "d") $("#land").innerHTML = landing();
    list.scrollTop = st;
    $("#drop").innerHTML = S.drop ? `<button type="button" class="dropzone" data-act="browse"><span class="dz-plus">${Shell.svgI("plus")}</span><b>Drop estimate workbooks here</b><span class="muted">or click to browse · .xlsx, .xlsm</span></button>` : "";
    $(".est").classList.toggle("dropping", S.drop);
    const b = $("[data-act=add]"); if (b) b.setAttribute("aria-pressed", String(S.drop));
    renderSide();
  }
  function renderSide() {
    const side = $("#side"); if (!side) return;
    const a = document.activeElement, keep = a && a.closest && a.closest("#side") ? a : null;
    if (keep && keep.matches("input,select")) { S.stale = true; return; }   // don't redraw under a field being edited
    S.stale = false;
    const land = Landing.where === "a" && !S.sel ? landing() : "";
    side.innerHTML = Guide.cell() ?? (land || countCell() + (S.drop ? addCells() : selectedCells()));
  }

  /* ---------------- adding ---------------- */
  const isBook = f => /\.(xlsx|xlsm)$/i.test(f.name);
  function addFiles(files) {
    S.drop = true;
    for (const f of files) {
      const r = { k: ++rowSeq, name: f.name, file: f, busy: "Reading…" };
      if (!isBook(f)) { r.busy = ""; r.error = "Only .xlsx and .xlsm estimate workbooks can be added."; }
      S.rows.push(r);
      if (!r.error) preview(r);
    }
    render();
  }
  async function send(url, r, fields = {}) {
    const fd = new FormData();
    fd.append("file", r.file, r.name);
    for (const [k, v] of Object.entries(fields)) fd.append(k, v);
    const res = await fetch(url, { method: "POST", body: fd });
    const out = await res.json().catch(() => ({ message: `Error ${res.status}` }));
    if (!res.ok) throw new Error(out.message || `Error ${res.status}`);
    return out;
  }
  async function preview(r) {
    try {
      const p = await send(API + "/preview", r);
      r.preview = p; r.job = p.job; r.type = p.job ? defaultType(p.job.id) : "base"; r.busy = "";
    } catch (e) { r.busy = ""; r.error = e.message; }
    renderSide();
  }
  async function addRowNow(r) {
    const el = $(`.arow[data-row="${r.k}"]`);
    if (el) readRow(r, el);
    if (r.job === undefined) { r.msg = "Pick a job from the list, or No job yet."; return flashRow(el, r.msg); }
    const t = splitType(r.type);
    r.busy = "Adding…"; renderSide();
    try {
      r.done = await send(API, r, { job: r.job ? r.job.id : "", type: r.job ? t.type : "base", of: t.of });
      r.busy = "";
      await load();
      // later rows for the same job now default to a revision of this one
      S.rows.forEach(o => { if (!o.done && !o.error && !o.touched && o.job) o.type = defaultType(o.job.id); });
      S.sel = S.home.some(g => g.docs.some(d => d.id === r.done.id)) ? S.home.find(g => g.docs.some(d => d.id === r.done.id)).key : S.sel;
      render();
    } catch (e) { r.busy = ""; r.error = e.message; renderSide(); }
  }
  function readRow(r, el) {
    r.job = jobByText($("[data-rf=job]", el).value);
    const s = $("[data-rf=type]", el); if (s) r.type = s.value;
  }
  function flashRow(el, msg) {
    if (!el) return;
    let m = $(".msg", el); if (!m) { m = document.createElement("p"); m.className = "msg"; el.insertBefore(m, $(".acts", el)); }
    m.textContent = msg;
  }

  /* ---------------- editing a stored estimate ---------------- */
  async function put(id, body) {
    const res = await fetch(`${API}/${id}`, { method: "PUT", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) });
    const out = await res.json().catch(() => ({}));
    if (!res.ok) throw new Error(out.message || `Error ${res.status}`);
    return out;
  }
  async function saveField(el) {
    const card = el.closest(".ecard"), id = card && card.dataset.id; if (!id) return;
    const f = el.dataset.f, msg = $(`[data-msg="${id}"]`);
    let body;
    if (f === "job") {
      const j = jobByText(el.value);
      if (j === undefined) { if (msg) msg.textContent = "Pick a job from the list, or No job yet."; return; }
      body = { job: j ? j.id : null };
    } else if (f === "type") {
      const t = splitType(el.value); body = { type: t.type, of: t.of || null };
    } else body = { estimator: el.value };
    try {
      const s = await put(id, body);
      el.blur();
      await load();
      const g = S.home.find(x => x.docs.some(d => d.id === s.id)); if (g) S.sel = g.key;
      render();
    } catch (e) { if (msg) msg.textContent = e.message; }
  }
  /* ---------------- a row's menu: Mark completed, Reset, Delete… (each confirmed in a centred dialog) ---------------- */
  const docWord = n => `${n} ${n === 1 ? "document" : "documents"}`;
  function rowMenu(e, g) {
    const full = g.rows > 0 && g.checked >= g.rows;
    Menu.open(e, [
      { act: "done", label: "Mark completed", disabled: full, title: "Check every row: 100%" },
      { act: "reset", label: "Reset", disabled: !g.checked, title: "Uncheck every row: 0%" },
      "-",
      { act: "delete", label: "Delete…", danger: true },
    ], act => (act === "delete" ? askDelete(g) : askDone(g, act === "done")));
  }
  async function askDone(g, done) {
    const all = g.docs.length > 1 ? ` (all ${g.docs.length} documents)` : "";
    const ok = await Menu.confirm(done
      ? { title: "Mark completed?", text: `Every row of ${g.name}${all} is checked: 100%. This can't be undone.`, ok: "Mark completed" }
      : { title: "Reset progress?", text: `Every check on ${g.name}${all} is cleared: 0%. This can't be undone.`, ok: "Reset", danger: true });
    if (!ok) return;
    try {
      const res = await fetch(`${API}/${g.docs[0].id}/progress`, { method: "PUT", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ done }) });
      const out = await res.json().catch(() => ({}));
      if (!res.ok) throw new Error(out.message || `Error ${res.status}`);
      S.err = "";
    } catch (e) { await Menu.confirm({ title: "Not saved", text: e.message || String(e), ok: "OK" }); }
    await load();
  }
  // deleting moves the documents' folders to the trash (estimating/trash/); a job with several documents lists them,
  // each ticked, so one can be kept
  async function askDelete(g) {
    const many = g.docs.length > 1;
    const body = many ? `<ul class="mdlg-l">${g.docs.map(d => `<li><label><input type="checkbox" data-del="${d.id}" checked>${chip(d)}<span class="ell">${esc(d.file)}</span></label></li>`).join("")}</ul>` : "";
    const ids = await Menu.confirm({
      title: `Delete ${many ? "estimates" : "estimate"}?`, danger: true, ok: "Delete", body,
      text: `${g.name}: ${many ? "the ticked documents" : g.docs[0].file}, with ${many ? "their" : "its"} checks, overrides and comments. This can't be undone from the app.`,
      read: d => (many ? [...d.querySelectorAll("[data-del]:checked")].map(i => i.dataset.del) : [g.docs[0].id]),
    });
    if (!ids || !ids.length) return;
    // revisions and change orders first, Base last: no checklist is handed on to a document about to go
    const order = g.docs.filter(d => ids.includes(d.id)).sort((a, b) => (a.label === "Base") - (b.label === "Base"));
    let failed = 0;
    for (const d of order) { const res = await fetch(`${API}/${d.id}`, { method: "DELETE" }); if (!res.ok) failed++; }
    await load();
    if (failed) Menu.confirm({ title: "Not deleted", text: `${docWord(failed)} could not be deleted.`, ok: "OK" });
  }

  /* ---------------- events ---------------- */
  // closing the drop zone forgets the rows already added or refused; the ones still to add come back with it
  const setDrop = on => { S.drop = on; if (!on) S.rows = S.rows.filter(r => !r.done && !r.error); render(); };
  document.addEventListener("click", e => {
    const g = e.target.closest("[data-act=guide]");
    if (g) return Guide.toggle();
    if (e.target.closest("[data-act=add]")) { if (S.view === "est") { S.drop = true; go("#"); return; } return setDrop(!S.drop); }
    if (S.view === "est") return void Viewer.click(e);
    // a row: the first click selects it, a click on the selected row (or its Open button) follows the link
    const link = e.target.closest(".erow[data-key] .elink");
    if (link && !e.ctrlKey && !e.metaKey && !e.shiftKey) {
      const key = link.parentElement.dataset.key;
      if (key !== S.sel) { e.preventDefault(); return selectRow(key); }
      return;
    }
    const t = e.target.closest("[data-act]");
    if (!t) return void clickOff(e);
    const act = t.dataset.act, r = t.dataset.row && S.rows.find(x => x.k === +t.dataset.row);
    if (act === "close-drop") return setDrop(false);
    if (act === "browse") return $("#pick").click();
    if (act === "row-x" && r) { S.rows = S.rows.filter(x => x !== r); return renderSide(); }
    if (act === "row-add" && r) return addRowNow(r);
    if (act === "use-author") { const i = $(`.ecard[data-id="${t.dataset.id}"] [data-f=estimator]`); if (i) { i.value = t.textContent.replace(/^Use |\?$/g, ""); saveField(i); } }
  });
  // a click on empty space clears the selection: not on a row, a control, a cell of the right column, the header, the
  // drop zone, a menu or a dialog (the blank list under the rows, the page, the landing panel's empty parts do)
  const KEEP = ".erow[data-key],.top,#side .cell,.dropzone,.cmenu,.mdlg,.jp-list,a,button,input,select,textarea,label";
  function clickOff(e) {
    if (!S.sel || e.button || !e.target.closest || e.target.closest(KEEP) || !e.target.isConnected) return;
    if (getSelection && String(getSelection())) return;   // a drag to select text isn't a click off
    S.sel = null; render();
  }
  // selecting a row: its documents in the right panel, its Open button in at its end
  function selectRow(key) {
    S.sel = key; S.drop = false; S.justSel = key;
    render();
    S.justSel = null;                                  // only a new selection slides the button in, not a redraw
    const a = $$(".erow[data-key]").find(r => r.dataset.key === key); if (a) a.querySelector(".elink").focus({ preventScroll: true });
  }
  document.addEventListener("contextmenu", e => {
    if (S.view !== "home") return;
    const row = e.target.closest(".erow[data-key]"); if (!row) return;
    const g = S.home.find(x => x.key === row.dataset.key); if (!g) return;
    e.preventDefault();
    if (S.sel !== g.key) selectRow(g.key);
    // the keyboard's menu key has no position: under the row's name (the list was just redrawn)
    const r = !e.clientX && !e.clientY && $$(".erow[data-key]").find(x => x.dataset.key === g.key);
    rowMenu(r ? (b => ({ x: b.left + 40, y: b.bottom }))(r.getBoundingClientRect()) : e, g);
  });
  document.addEventListener("focusout", e => { if (S.stale && e.target.closest && e.target.closest("#side") && !(e.relatedTarget && e.relatedTarget.closest("#side"))) setTimeout(renderSide); });
  $("#pick").addEventListener("change", e => { addFiles([...e.target.files]); e.target.value = ""; });
  // fields: a stored estimate's fields save on change; a drop row's job re-defaults its type
  document.addEventListener("change", e => {
    const el = e.target;
    if (S.view === "est") return void Viewer.change(e);
    if (el.matches(".ecard [data-f]")) return saveField(el);
    const row = el.closest(".arow[data-row]"); if (!row) return;
    const r = S.rows.find(x => x.k === +row.dataset.row); if (!r) return;
    if (el.dataset.rf === "job") {
      const j = jobByText(el.value);
      if (j === undefined) return flashRow(row, "Pick a job from the list, or No job yet.");
      r.job = j; r.type = j ? defaultType(j.id) : "base"; r.touched = false;
      el.blur(); renderSide();
    } else if (el.dataset.rf === "type") { r.type = el.value; r.touched = true; }
  });
  document.addEventListener("keydown", e => {
    if (e.target.matches && e.target.matches("[data-act=fold]") && (e.key === "Enter" || e.key === " ")) { e.preventDefault(); e.target.click(); return; }
    if (e.key === "Enter" && e.target.matches(".ecard input[data-f]")) { e.preventDefault(); saveField(e.target); return; }
    if (S.view === "est" && Viewer.fieldKey(e)) return;
    if (e.target.id === "q") {
      if (S.view === "est") { Viewer.qKey(e); return; }
      if (e.key === "Enter") { const L = visible(); if (L.length === 1) { e.preventDefault(); go("#" + openId(L[0])); } return; }
    }
    const typing = e.target.matches && e.target.matches("input:not([type=checkbox]),textarea,select");
    if (!typing && !e.ctrlKey && !e.metaKey && !e.altKey) {
      if (Guide.key(e)) return;
      if (S.view === "est") { Viewer.key(e); return; }
    }
    if (S.view === "est" || e.key !== "Escape") return;
    if (e.target.matches && e.target.matches("#side input,#side select")) { e.target.blur(); return render(); }
    if (S.drop) return setDrop(false);
    if (e.target.id === "q" && S.q) { e.target.value = S.q = ""; return render(); }
    if (S.sel) { S.sel = null; render(); }
  });
  document.addEventListener("input", e => {
    if (e.target.id !== "q") return;
    if (S.view === "est") Viewer.input(e.target.value); else { S.q = e.target.value; render(); }
  });
  // drag files anywhere on the page: the drop zone opens, and a drop anywhere adds them
  const hasFiles = e => e.dataTransfer && [...e.dataTransfer.types].includes("Files");
  addEventListener("dragover", e => {
    if (!hasFiles(e)) return; e.preventDefault(); e.dataTransfer.dropEffect = "copy";
    if (S.view === "est") { S.drop = true; go("#"); return; }
    if (!S.drop) setDrop(true); $(".dropzone")?.classList.add("over");
  });
  addEventListener("dragleave", e => { if (!e.relatedTarget) $(".dropzone")?.classList.remove("over"); });
  addEventListener("drop", e => { if (!hasFiles(e)) return; e.preventDefault(); if (S.view === "est") return; $(".dropzone")?.classList.remove("over"); addFiles([...e.dataTransfer.files]); });

  // the theme button shows the theme it switches to
  const themeBtn = () => { const b = $("[data-act=theme]"), dk = Shell.isDark(); if (b) b.outerHTML = Shell.ib(dk ? "sun" : "moon", "theme", dk ? "Light mode" : "Dark mode"); };
  Shell.init({ onTheme: themeBtn, onShow: route });
  // the Guide takes the right column's place: only that column (and the openers' state) is redrawn
  Guide.init({ render() {
    $$("[data-act=guide]").forEach(b => b.setAttribute("aria-pressed", Guide.isOpen()));
    if (S.view === "est") Viewer.paintBody(); else renderSide();
  } });
  window.addEventListener("hashchange", route);
  paint();
  loadLib().then(route);
})();
