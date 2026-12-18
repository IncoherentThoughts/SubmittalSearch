/* Jobs tab: job list → full-width TOC → one sheet at a time (SheetView), details on the right.
 * Deep links: #<job>                    the job's TOC
 *             #<job>/<section>/<sheet>  a sheet (section = the drawing's number, e.g. 03; the sheet key decides)
 *             …/fx/<shape type>/<n>     the same, with field example n's highlight boxes and wiring
 *             #fx/<shape type>/<n>      a field example, resolved to its job and first sheet
 *             <n> = c<job>.<sheet>      instead of an example: that sheet of the type's Every job list, every placement boxed
 *             …/shape/<master name>     a sheet with every placement of that stencil master boxed (the Shapes tab's "In past
 *                                       jobs" list links here); it rides along to the job's other sheets, Esc goes back to Shapes
 * While a field example is open the header shows the Field examples tab, and going up (Esc, back) returns to it.
 * Shape panel (right column, sheet view): click a shape on the drawing for its stencil master name (click to copy) and a
 * link to its Shapes page (and its Field examples card when it has one); with nothing picked it shows the open example's type.
 * Data: /api/jobs (index), /api/jobs/<id> (manifest), /api/jobs/<id>/shapes (shape names), /api/jobs/fx, /jobs-data/<id>/…,
 *       /api/estimating/jobs/<id> (the details panel's Estimator row; Estimating's API, never its code) */
(function () {
  "use strict";
  const { $, esc, store, svgI, ib, cp } = Shell;   // shared shell (#25): header, theme, logo, icons, click-to-copy
  const hashStr = s => { let h = 2166136261; for (const c of s) { h ^= c.codePointAt(0); h = Math.imul(h, 16777619); } return h >>> 0; };
  const month = d => (d || "").slice(0, 7);

  /* ---------------- state ---------------- */
  const FOLD = store("sj-fold") || {};   // right column sections folded to their header: job, shape (#40)
  const S = { view: "list", id: null, key: null, fx: null, sh: null, jf: "", tf: "", sort: store("sj-sort") || "new",
    grid: store("sj-grid") !== false, toc: store("sj-toc") !== false };
  let JOBS = [], JBY = {}, ERR = "";
  const MAN = {};                       // id -> manifest (or a promise of it)
  const ROLL = store("sj-roll") || {};  // id -> re-roll count for the card thumbnail
  const SHP = {};                       // id -> {sheets, fx} shape names (or a promise of them; null: not built)
  let PICK = null;                      // the shape clicked on this sheet: {key, sid}
  const view = new SheetView(document.createElement("div"), { onView: null, onShapeClick: pickShape });
  if (window.Mates) Mates.attach(view, { state: () => ({ id: S.id, key: S.key }), open: key => go(sheetHash(S.id, key, S.fx)),
    label: key => { const m = man(), x = m && flat(m).find(x => x.key === key); return x ? x.label : null; } });   // jump to mate (#4)
  if (window.Select) Select.attach(view, { state: () => ({ id: S.id, key: S.key }), shapes: id => shapeNames(id), onChange: () => paintPick() });   // copy to Visio (#66)

  const getJSON = Shell.getJSON;
  function manifest(id) {
    if (!MAN[id]) MAN[id] = getJSON(`/api/jobs/${id}`).then(m => (MAN[id] = m), e => { delete MAN[id]; throw e; });
    return Promise.resolve(MAN[id]);
  }
  const man = () => (S.id && MAN[S.id] && !(MAN[S.id] instanceof Promise) ? MAN[S.id] : null);
  const flat = m => m.sections.flatMap((s, si) => s.sheets.map(x => ({ ...x, si, sec: s })));
  const secTok = (s, i) => (s.label.match(/^(\d+)/) || [])[1] || String(i + 1);
  function sheetHash(id, key, fx, sh = id === S.id ? S.sh : null) {
    const m = MAN[id]; let tok = "0";
    if (m && !(m instanceof Promise)) { const x = flat(m).find(x => x.key === key); if (x) tok = secTok(x.sec, x.si); }
    return `#${id}/${tok}/${key}` + (fx ? `/fx/${encodeURIComponent(fx.m)}/${fx.ex}` : sh ? `/shape/${encodeURIComponent(sh)}` : "");
  }
  // shape ids on this sheet whose master is S.sh (names compared as the server does: case and outer spaces ignored)
  function placedIds() {
    const d = SHP[S.id], recs = S.sh && d && !(d instanceof Promise) ? (d.sheets || {})[S.key] || {} : {}, n = (S.sh || "").trim().toLowerCase();
    return Object.keys(recs).filter(id => (recs[id] || "").trim().toLowerCase() === n);
  }
  const go = h => { if (location.hash !== h) location.hash = h; else route(); };
  function shapeNames(id) {
    if (!(id in SHP)) SHP[id] = getJSON(`/api/jobs/${id}/shapes`).then(d => (SHP[id] = d), () => (SHP[id] = null));
    return Promise.resolve(SHP[id]);
  }

  // part-number match keys of the parts catalog (the Parts tab's pnorm), loaded the first time a picked shape has a part:
  // a part number in the catalog links to its part page, any other shows as entered
  const pnorm = v => String(v || "").toLowerCase().replace(/[^0-9a-z+]/g, "");
  let PKEYS = null;
  function partKeys() {
    if (!PKEYS) PKEYS = getJSON("/catalog.json").then(c => (PKEYS = new Set((c.parts || []).map(p => pnorm(p.PartNumber)))), () => (PKEYS = new Set()));
    return PKEYS;
  }
  // the picked shape's part rows: its part number(s), linked when in the catalog, and furnished by others
  function partsHTML(rows) {
    if (!rows || !rows.length) return "";
    const keys = PKEYS instanceof Set ? PKEYS : null;
    if (!keys) partKeys().then(() => paintShape());
    const pns = rows.filter(r => r.pn), multi = pns.length > 1;
    const part = r => keys && keys.has(pnorm(r.pn)) ? `<a class="lnk" href="/#parts/${encodeURIComponent(r.pn)}">${esc(r.pn)}</a>` : cp(r.pn);
    // furnished by others shows only when true (false or unset shows nothing)
    const yes = rows.filter(r => r.fbo === true);
    const fbo = !yes.length ? "" : multi && yes.length < pns.length ? `Yes: ${yes.map(r => esc(r.pn)).join(", ")}` : "Yes";
    return `<dl class="kv shparts">${pns.map(r => `<dt>Part</dt><dd>${part(r)}</dd>`).join("")}${fbo ? `<dt>Furnished by others</dt><dd>${fbo}</dd>` : ""}</dl>`;
  }

  /* ---------------- header ---------------- */
  function header() {
    // the header box is the catalog's; in a job, search the job in the hits panel (Ctrl+F)
    const ph = S.view === "list" ? "Filter jobs, or Enter to search every sheet"
      : S.fx && S.view === "sheet" ? "Search all field examples (Ctrl+F: this job)" : "Search all jobs (Ctrl+F: this job)";
    const tools = S.view === "list"
      ? `<select class="sortsel" data-act="sort" aria-label="Sort">${[["new", "Newest"], ["old", "Oldest"], ["name", "Name"], ["num", "Job no."], ["sheets", "Most sheets"]]
          .map(([k, l]) => `<option value="${k}"${S.sort === k ? " selected" : ""}>${l}</option>`).join("")}</select>
         <span class="pill"><button type="button" data-act="grid" aria-pressed="${S.grid}" title="Grid" aria-label="Grid">${svgI("grid")}</button><button type="button" data-act="rows" aria-pressed="${!S.grid}" title="List" aria-label="List">${svgI("list")}</button></span>`
      : S.view === "sheet" ? ib("toc", "toc", "Sheets panel (T)", `aria-pressed="${S.toc}"`) : "";
    return Shell.header({ tab: S.fx && S.view === "sheet" ? "Field examples" : S.sh && S.view === "sheet" ? "Shapes" : "Jobs", home: { href: "#", label: "All jobs" },
      nav: `<button class="tab gd-link" type="button" data-act="guide" aria-pressed="${Guide.isOpen()}" title="Search syntax and keys (?)">Guide</button>`,
      search: `${Search.before()}<input id="q" type="search" autocomplete="off" spellcheck="false" placeholder="${ph}" aria-label="${ph}" value="${esc(S.view === "list" ? Search.value() ?? S.jf : Shell.sq())}">${Search.after()}<button class="ico gd-q" type="button" data-act="guide" aria-pressed="${Guide.isOpen()}" aria-label="Guide (?)" title="Guide (?)">?</button>`,
      tools: tools + Refresh.button() });
  }

  /* ---------------- job list ---------------- */
  const SORT = {
    new: (a, b) => (b.first_issued || "").localeCompare(a.first_issued || "") || a.name.localeCompare(b.name),
    old: (a, b) => (a.first_issued || "9").localeCompare(b.first_issued || "9") || a.name.localeCompare(b.name),
    name: (a, b) => a.name.localeCompare(b.name),
    num: (a, b) => (a.number || "~").localeCompare(b.number || "~", undefined, { numeric: true }) || a.name.localeCompare(b.name),
    sheets: (a, b) => (b.sheets || 0) - (a.sheets || 0) || a.name.localeCompare(b.name),
  };
  function visibleJobs() {
    const words = S.jf.trim().toLowerCase().split(/\s+/).filter(Boolean);
    let L = JOBS;
    if (words.length) L = L.filter(j => { const h = j._h || (j._h = [j.name, j.number, j.design_engineer, j.design_engineer_initials, j.project_manager, j.first_issued, j.latest_issued].join(" ").toLowerCase()); return words.every(w => h.includes(w)); });
    return [...L].sort(SORT[S.sort] || SORT.new);
  }
  function thumbSrc(j) {
    const r = ROLL[j.id] || 0;
    if (!r) return j.thumb ? `/jobs-data/${j.thumb}` : "";
    const m = MAN[j.id];
    if (!m || m instanceof Promise) { manifest(j.id).then(() => { const im = $(`.jcard[data-job="${j.id}"] img`); if (im) im.src = thumbSrc(j); }, () => {}); return j.thumb ? `/jobs-data/${j.thumb}` : ""; }
    const built = m.thumb && m.thumb.key;
    let pool = m.sections.filter(s => !s.submittal).flatMap(s => s.sheets);
    if (!pool.length) pool = m.sections.flatMap(s => s.sheets);
    const others = pool.filter(x => x.key !== built);
    if (!others.length) return j.thumb ? `/jobs-data/${j.thumb}` : "";
    const x = others[(hashStr(j.id) + r - 1) % others.length];
    return `/jobs-data/${j.id}/${x.svg}`;
  }
  // o.badge: HTML laid over the thumbnail; o.under: HTML for a line under the subtitle (both already escaped)
  function jcard(j, o = {}) {
    const src = thumbSrc(j);
    // the card is a frame around two siblings, the job link and the re-roll button (no button inside the link)
    return `<div class="jcard" data-job="${j.id}"><a class="jlink" href="#${j.id}"><span class="th">${o.badge || ""}${src ? `<img loading="lazy" decoding="async" src="${src}" alt="">` : ""}</span>
      <span class="meta"><span class="nm">${esc(j.name)}</span><span class="sub">${[j.number, j.design_engineer_initials, month(j.first_issued), `${j.sheets} sh`].filter(Boolean).map(esc).join(" · ")}${j.in_progress ? ' · <span class="ip">in progress</span>' : ""}</span>${o.under || ""}</span></a>
      <button class="roll" type="button" data-roll="${j.id}" title="Show another sheet" aria-label="Show another sheet">${svgI("roll")}</button></div>`;
  }
  // o.under: HTML for a line under the job name; o.last: HTML for the last cell in place of the sheet count (both already escaped)
  function jrow(j, o = {}) {
    const nm = `<span class="nm ell">${esc(j.name)}</span>`;
    return `<a class="jrow" href="#${j.id}">${o.under ? `<span class="jnm">${nm}${o.under}</span>` : nm}<span>${esc(j.number || "")}</span><span>${esc(j.design_engineer_initials || "")}</span><span>${esc(j.project_manager || "")}</span><span>${esc(j.first_issued || "")}</span>${o.last ?? `<span>${j.sheets}</span>`}</a>`;
  }
  function jobsHTML() {
    if (ERR) return `<p class="empty">${esc(ERR)}</p>`;
    const sr = Search.listJobs(); if (sr != null) return sr;
    const L = visibleJobs();
    if (!L.length) return `<p class="empty">${JOBS.length ? "No job matches." : "No jobs in the library yet."}</p>`;
    if (!S.grid) return `<div class="jlist"><div class="jrow jhead"><span>Job</span><span>No.</span><span>Design</span><span>PM</span><span>First issued</span><span>Sheets</span></div>${L.map(jrow).join("")}</div>`;
    // the home panel (home.js) stands first on the plain grid: no filter, newest first
    const home = !S.jf.trim() && S.sort === "new";
    return `<div class="jgrid">${home ? Home.cell() : ""}${L.map(j => jcard(j)).join("")}</div>`;
  }
  const KEYS = [[["/"], "filter"], [["Enter"], "search"], [["n", "N"], "next / previous hit"], [["Ctrl+F"], "search in a job"], [["←", "→", "PgUp", "PgDn"], "previous / next sheet"],
    [["F"], "fullscreen"], [["0"], "fit"], [["G"], "grid lines"], [["Z"], "wheel zoom"], [["T"], "sheets panel"], [["Esc"], "up"], [["?"], "guide"]];
  function listBody() {
    const L = visibleJobs(), sh = L.reduce((a, j) => a + (j.sheets || 0), 0);
    const newest = [...JOBS].sort(SORT.new).slice(0, 5);
    return `<main class="body list"><div class="cell jobsgrid scroll" id="jobs">${jobsHTML()}</div>
      <aside class="col">${Review.cell() ?? Guide.cell() ?? Refresh.cell() ?? `${Search.listBand() ?? `<div class="cell band pad"><div class="lab">Jobs</div><div class="stat" id="nj">${L.length}</div><div style="font-size:13px;opacity:.9" id="ns">${sh.toLocaleString()} sheets</div></div>`}
        <div class="cell pad newest"><div class="lab" style="margin-bottom:10px">Newest</div>${newest.map(j => `<button type="button" data-href="#${j.id}" class="ell">${esc(j.name)}</button>`).join("")}</div>
        <div class="cell pad"><div class="lab" style="margin-bottom:10px">Keys</div><div class="keys">${KEYS.map(([ks, t]) => `<span class="ks">${ks.map(k => `<span class="kbd">${k}</span>`).join("")}</span><span>${t}</span>`).join("")}</div></div>`}</aside></main>`;
  }

  /* ---------------- job: TOC + details ---------------- */
  // a sheet with field examples: its name's last word and the dot stay together, so the dot never wraps onto a line of its own
  function fxName(n) {
    const k = n.lastIndexOf(" ");
    return `${esc(n.slice(0, k + 1))}<span class="fxtail">${esc(n.slice(k + 1))}<i class="fxd" aria-hidden="true"></i></span>`;
  }
  function tocHTML(m, wide) {
    const words = S.tf.trim().toLowerCase().split(/\s+/).filter(Boolean);
    const fxKeys = new Set(S.fx && S.fx.data && S.fx.data.job_id === S.id ? S.fx.data.views.map(v => v.key) : []);
    const secs = m.sections.map((s, si) => {
      const sheets = words.length ? s.sheets.filter(x => words.every(w => (x.label + " " + s.label).toLowerCase().includes(w))) : s.sheets;
      if (!sheets.length) return "";
      const open = wide || words.length || sheets.some(x => x.key === S.key) || !S.key;
      return `<details${open ? " open" : ""}><summary><span class="ell">${esc(s.label)}</span>${Search.tocBadge(s)}${s.saved ? `<span class="sv" title="Drawing last saved">${esc(s.saved)}</span>` : ""}<span class="c">${sheets.length}</span></summary>${sheets.map(x =>
        `<button class="sh${x.key === S.key ? " on" : ""}${fxKeys.has(x.key) ? " fx" : ""}" type="button" data-href="${sheetHash(S.id, x.key, S.fx)}"${x.key === S.key ? ' aria-current="true"' : ""}><span class="n">${esc(x.number || "")}</span><span>${fxKeys.has(x.key) ? fxName(x.name || x.label) : esc(x.name || x.label)}</span>${Search.tocBadge(x.key)}</button>`).join("")}</details>`;
    }).join("");
    return `<div class="toc${wide ? " tocwide" : ""}" id="toc">${secs || '<p class="empty">No sheet matches.</p>'}</div>`;
  }
  // a foldable section's header row: label, then a chevron (the whole row folds), then any extra buttons
  const foldHd = (k, lab, extra = "") => Shell.foldHd(k, lab, !FOLD[k], extra);
  // the Estimator row under PM (#105, DESIGN.md › Estimating › Estimator): read-only, from the Estimating API only (the
  // sections never import each other's code), linking to the job's estimate; no row when the job has none or the call fails.
  // Asked by library id: unique, and present when a job has no number.
  const EST = {};                        // job id -> {estimator, href} | null (no estimate), or a promise of it
  function estRow(id) {
    if (!(id in EST)) EST[id] = getJSON(`/api/estimating/jobs/${encodeURIComponent(id)}`).catch(() => null)
      .then(e => { EST[id] = e; const r = S.id === id && $("#details .estrow"); if (r) r.innerHTML = estRow(id); });
    const e = EST[id];
    return e && !(e instanceof Promise) ? `<dt>Estimator</dt><dd><a class="lnk" href="${esc(e.href)}" title="Open the job's estimate">${e.estimator ? esc(e.estimator) : "Not set"}</a></dd>` : "";
  }
  function detailsHTML(m, x) {
    const row = (k, v) => (v ? `<dt>${k}</dt><dd>${v}</dd>` : "");
    // job no. and PM, then the open sheet; the rest of the job's facts sit in a "More" fold, shut by default
    const more = !!FOLD.jobmore;
    return `<div class="cell hd pad${FOLD.job ? " folded" : ""}" id="details">${foldHd("job", "Job")}<h2 class="dname">${esc(m.name)}</h2><dl class="kv">
      ${row("Job no.", cp(m.number))}${row("PM", esc(m.project_manager || ""))}<div class="estrow" style="display:contents">${estRow(S.id)}</div>
      ${x ? `<span class="sep"></span>${row("Drawing", x.sec.source ? cp(x.sec.source, x.sec.file) : esc(x.sec.file))}${row("Sheet", esc(x.name || x.label))}${row("Number", esc(x.number || ""))}${row("Saved", esc(x.sec.saved || ""))}` : ""}
      </dl>${x && !x.sec.source ? '<p class="muted" style="font-size:12px;margin:12px 0 0">Set <span class="mono">source_root</span> in the config to copy the drawing folder.</p>' : ""}
      <div class="jmore${more ? "" : " folded"}"><div class="fhd" data-act="fold" data-k="jobmore" role="button" tabindex="0" aria-expanded="${more}" title="${more ? "Hide" : "Show"} more job details"><span class="lab">More</span><span class="fch">${svgI("next")}</span></div>
      <dl class="kv">${row("Design", esc(m.design_engineer || ""))}
      ${row("Issued", esc(m.first_issued || ""))}${m.latest_issued && m.latest_issued !== m.first_issued ? row("Latest", esc(m.latest_issued)) : ""}
      ${row("Status", m.in_progress ? "In progress" : "")}${row("Saved", esc(m.last_saved || ""))}${row("Sheets", String(m.sheets ?? flat(m).length))}</dl></div></div>`;
  }
  // the Shape cell (it replaced the field example band): the clicked shape's master name, click to copy, and its pages.
  // Nothing clicked: the open field example's type, else a hint. A field example keeps its close button here.
  function shapeHTML() {
    const f = S.fx && S.fx.data && S.fx.data.job_id === S.id ? S.fx.data : null;
    const d = SHP[S.id], names = d && !(d instanceof Promise) ? d : null, pk = PICK && PICK.key === S.key ? PICK : null;
    let name = "", sub = "", body = "";
    // the picked shape's part(s) and furnished by others, stencil shape or not
    const pp = pk && names ? partsHTML(((names.parts || {})[S.key] || {})[pk.sid]) : "";
    if (pk) {
      name = names ? ((names.sheets || {})[S.key] || {})[pk.sid] || "" : "";
      if (!name) body = `<p class="shnote">${d === null ? "Shape names not built yet (engine/build_shapes.py)." : d instanceof Promise ? "Loading…" : "Not a stencil shape (drawn by hand, or a plain group)."}</p>${pp}`;
    } else if (f) { name = f.m; sub = f.kind === "cite" ? `${f.page} · every ${f.m} boxed` : `field example · ${f.tag || "untagged"} · ${f.page}`; }
    else if (S.sh) {
      name = S.sh;
      const n = placedIds().length;
      sub = !names ? "" : n ? `${n === 1 ? "1 placement" : n + " placements"} boxed on this sheet` : "none on this sheet";
    }
    else body = `<p class="shnote">Click a shape on the drawing for its name.</p>`;
    if (name) {
      const fx = (f && f.m === name) || (names && (names.fx || []).includes(name));
      body = `<div class="shname">${cp(name.trim())}</div>${sub ? `<div class="fxsub">${esc(sub)}</div>` : ""}${pp}
        <p class="shlinks"><a class="lnk" href="/#shape/${encodeURIComponent(name.trim())}">Shape page</a>${fx ? `<a class="lnk" href="/#fx/${Shell.fxSlug(name)}">Field examples</a>` : ""}</p>`;
    }
    return `<div class="cell band pad shcell${FOLD.shape ? " folded" : ""}" id="shapecell">${foldHd("shape", "Shape", f ? ib("x", "fxclose", "Close the example") : S.sh ? ib("x", "shclose", "Stop boxing this shape") : "")}<div class="shbody">${body}</div></div>`;
  }
  // a field example (#3) or one sheet of the type's Every job list (#40): its wiring. The type's other examples and sheets
  // stay on the Field examples tab, not beside the drawing; the TOC marks the example's sheets.
  function fxHTML() {
    const f = S.fx && S.fx.data; if (!f || f.job_id !== S.id || f.kind === "cite") return "";
    const cur = f.views.find(v => v.key === S.key);
    const vhref = pg => { const v = f.views.find(v => v.page === pg); return v ? sheetHash(S.id, v.key, S.fx) : ""; };
    return `<div class="cell grow scroll fxwire"><div class="ch"><b>Wiring</b><span class="muted ell">${esc(f.tag || "untagged")}</span></div><div class="fxtr">${Trace.html(f.paths, { page: cur ? cur.page : f.page, href: vhref })}</div></div>`;
  }
  function pickShape(hit, e) {
    if (S.view !== "sheet" || !view.svg) return;
    const g = hit && hit.el && hit.el.closest("[data-s]");
    const sid = g && view.svg.contains(g) ? g.getAttribute("data-s") : null;
    // Shift+click that took a shape out of the selection (Select runs first): just drop it, no pick box or shape info
    if (e && e.shiftKey && window.Select && sid != null && Select.wasRemoved()) {
      if (PICK && PICK.key === S.key && !Select.has(PICK.sid)) PICK = null;
      paintPick(); paintShape(); return;
    }
    PICK = sid != null ? { key: S.key, sid } : null;
    paintPick(); paintShape();
  }
  function paintPick() {
    // a selected shape shows the selection outline instead (copy to Visio, #66)
    const b = PICK && PICK.key === S.key && view.svg && !(window.Select && Select.has(PICK.sid)) ? view.shapeBox(PICK.sid) : null;
    if (b) view.boxes([{ b, color: getComputedStyle(document.documentElement).getPropertyValue("--accent").trim(), pad: 5, cls: "pick" }], "pick", true);
    else view.clear("pick");
  }
  function paintShape() { const c = $("#shapecell"); if (c) c.outerHTML = shapeHTML(); }
  function tocBody(m) {
    return `<main class="body contents"><div class="cell scroll"><div class="ch">${ib("back", "home", "All jobs (Esc)")}<b class="ell">${esc(m.name)}</b><span class="muted mono" style="font-size:12px">${esc(m.number || "")}</span><span style="flex:1"></span><span class="muted" style="font-size:12.5px">${m.sections.length} drawings · ${flat(m).length} sheets</span></div>${tocHTML(m, true)}</div>
      <aside class="col">${Review.cell() ?? Guide.cell() ?? Refresh.cell() ?? Search.panel() + detailsHTML(m, null)}</aside></main>`;
  }
  function sheetBody(m) {
    const L = flat(m), i = L.findIndex(x => x.key === S.key), x = L[i], fh = fxHTML();
    return `<main class="body sheet${S.toc ? "" : " notoc"}">
      <nav class="cell scroll toccell" aria-label="Sheets"><div class="ch">${ib("back", "jobtoc", "Contents (Esc)")}<b class="ell">${esc(m.name)}</b></div>${tocHTML(m, false)}</nav>
      <section class="cell stagecell"><div class="ch">${ib("prev", "prev", "Previous sheet (←)", i <= 0 ? "disabled" : "")}${ib("next", "next", "Next sheet (→)", i >= L.length - 1 ? "disabled" : "")}
        <div class="t"><b class="ell">${esc(x ? x.label : "Sheet not found")}</b><span class="muted ell" style="font-size:12.5px">${x ? esc(x.sec.label) + ` · ${i + 1} / ${L.length}` : ""}</span></div>
        ${ib("lines", "vgrid", "Grid lines (G)", `aria-pressed="${SheetView.grid()}"`)}${ib("wheel", "wzoom", "Wheel zooms (Z); off: Ctrl+wheel zooms", `aria-pressed="${SheetView.wheelZoom()}"`)}${ib("minus", "zout", "Zoom out (−)")}${ib("plus", "zin", "Zoom in (+)")}${ib("fit", "fit", "Fit (0)")}${ib("full", "full", "Fullscreen (F)")}</div><div class="slot" id="slot"></div></section>
      <aside class="col">${Review.cell() ?? Guide.cell() ?? Refresh.cell() ?? Search.panel() + detailsHTML(m, x) + shapeHTML() + fh}</aside></main>`;
  }

  /* ---------------- render ---------------- */
  // a change of layout (view, job, sheets panel, grid / rows, a fold, the guide, refresh or search panel) morphs (Shell.morph);
  // anything else, e.g. the next sheet or a sort, paints at once
  let lastLayout = null;
  const layout = () => [S.view, S.id, S.toc, S.grid, JSON.stringify(FOLD), Guide.isOpen(), Review.isOpen(), Refresh.isOpen(), !!Search.panel()].join("|");
  function render() {
    const lay = layout();
    const morph = lastLayout !== null && lay !== lastLayout;
    lastLayout = lay;
    if (morph) Shell.morph(paint); else paint();
  }
  // folds and the sheets panel change in place (no re-render: the drawing, the scroll positions and the focus stay put)
  function fold(t) {
    const k = t.dataset.k, box = t.parentElement;
    FOLD[k] = !FOLD[k]; store("sj-fold", FOLD); lastLayout = layout();
    const open = k === "jobmore" ? FOLD[k] : !FOLD[k];   // "More" is shut until opened; the cells are open until folded
    Shell.morph(() => {
      box.classList.toggle("folded", !open); t.setAttribute("aria-expanded", open);
      t.title = k === "jobmore" ? `${open ? "Hide" : "Show"} more job details` : open ? "Fold" : "Unfold";
    });
  }
  function toggleToc() {
    S.toc = !S.toc; store("sj-toc", S.toc);
    const main = $("main.body.sheet"); if (!main) { render(); return; }
    lastLayout = layout();
    Shell.morph(() => {
      main.classList.toggle("notoc", !S.toc);
      const b = $("[data-act=toc]"); if (b) b.setAttribute("aria-pressed", S.toc);
      const on = S.toc && $(".toc .sh.on"); if (on) on.scrollIntoView({ block: "center", container: "nearest" });
    });
  }
  function paint() {
    const m = man();
    let body = "";
    if (S.view === "list") body = listBody();
    else if (!m) body = `<main class="body contents"><div class="cell"><p class="empty">${esc(ERR || "Loading…")}</p></div></main>`;
    else body = S.view === "toc" ? tocBody(m) : sheetBody(m);
    $("#app").innerHTML = header() + body;
    document.title = `SubmittalSearch · ${S.fx && S.view === "sheet" ? "Field examples" : "Jobs"}`;
    Search.rendered();
    const slot = $("#slot");
    if (slot && m) { slot.append(view.el); showSheet(m); }
    const on = $(".toc .sh.on"); if (on) on.scrollIntoView({ block: "center", container: "nearest" });   // the TOC only, never the page
    const g = $("#jobs"); if (g && S.view === "list" && S.listScroll) { g.scrollTop = S.listScroll; S.listScroll = 0; }   // back on all jobs: where the user was
  }
  async function showSheet(m) {
    const x = flat(m).find(x => x.key === S.key);
    if (!x) return;
    const key = S.key, fxSig = S.fx ? S.fx.m + "/" + S.fx.ex : "";
    if (view._fxSig !== fxSig && view.url) view.url = null;   // example closed / changed: reload a clean sheet
    view._fxSig = fxSig;
    const ok = await view.load(`/jobs-data/${S.id}/${x.svg}`);
    if (ok === false || S.key !== key) return;
    if (ok && view.isFit()) view.fit();
    drawFx();
    paintPick();
    Search.paint();
    if (!(S.id in SHP) || SHP[S.id] instanceof Promise) shapeNames(S.id).then(() => { if (S.key === key) { paintShape(); drawPlaced(); } });
    else drawPlaced();
    if (window.Mates) Mates.sheet(S.id, key);
    if (window.Select) Select.sheet(S.id, key);
  }
  function drawFx() {
    const f = S.fx && S.fx.data;
    view.clear("fx");
    if (!f || f.job_id !== S.id || !view.svg) return;
    const v = f.views.find(v => v.key === S.key); if (!v) return;
    const col = getComputedStyle(document.documentElement).getPropertyValue("--accent").trim();
    const bx = v.hl.map(h => ({ b: h.b || view.shapeBox(h.id), color: col, pad: h.k === "dev" ? 5 : 3, dash: !!h.inf })).filter(x => x.b);
    view.boxes(bx, "fx", true);   // outlines only
    // an Every job sheet carries shape ids only: focus on what they box
    const fo = v.focus || (bx.length ? (() => { const x0 = Math.min(...bx.map(x => x.b[0])), y0 = Math.min(...bx.map(x => x.b[1]));
      return [x0, y0, Math.max(...bx.map(x => x.b[0] + x.b[2])) - x0, Math.max(...bx.map(x => x.b[1] + x.b[3])) - y0]; })() : null);
    // once per sheet: a re-render (a panel toggled) leaves the view where the user has it
    const zk = S.id + "/" + S.key + "/" + f.m + "/" + S.fx.ex;
    if (fo && fxZoomed !== zk) { fxZoomed = zk; view.zoomTo(fo, 0.5); }
  }
  let fxZoomed = "";
  // …/shape/<name>: every placement of that master on this sheet boxed; the view goes to them once per sheet
  function drawPlaced() {
    view.clear("placed");
    if (!S.sh || !view.svg || S.view !== "sheet") return;
    const col = getComputedStyle(document.documentElement).getPropertyValue("--accent").trim();
    const bx = placedIds().map(id => ({ b: view.shapeBox(id), color: col, pad: 5 })).filter(x => x.b);
    view.boxes(bx, "placed", true);
    const zk = S.id + "/" + S.key + "/" + S.sh;
    if (bx.length && plZoomed !== zk) {
      plZoomed = zk;
      const x0 = Math.min(...bx.map(x => x.b[0])), y0 = Math.min(...bx.map(x => x.b[1]));
      view.zoomTo([x0, y0, Math.max(...bx.map(x => x.b[0] + x.b[2])) - x0, Math.max(...bx.map(x => x.b[1] + x.b[3])) - y0], 0.5);
    }
  }
  let plZoomed = "";

  /* ---------------- routing ---------------- */
  async function route() {
    const p = location.hash.slice(1).split("/").map(decodeURIComponent);
    ERR = "";
    if (p[0] === "fx" && p[1]) {              // a field example: find its job and first sheet, then link there
      try {
        const d = await getJSON(`/api/jobs/fx?m=${encodeURIComponent(p[1])}&ex=${encodeURIComponent(p[2] || 0)}`);
        if (!d.job_id || !d.views.length) throw new Error("This example's job is not in the library.");
        S.fx = { m: d.m, ex: p[2] || "0", data: d };
        await manifest(d.job_id);
        history.replaceState(null, "", sheetHash(d.job_id, d.views[0].key, S.fx));
        return route();
      } catch (e) { S.view = "list"; ERR = String(e.message || e); render(); return; }
    }
    if (!p[0] || p[0] === "jobs" || !JBY[p[0]]) {
      S.view = "list"; S.id = S.key = null; S.fx = null; S.tf = "";
      S.jf = Search.value() == null ? Shell.sq() : "";   // the box's text, shared with the other tabs, filters the list
      render();
      return;
    }
    if (S.id !== p[0]) { S.tf = ""; view.url = null; }
    if (S.id !== p[0] || S.key !== (p[2] || null)) PICK = null;
    S.sh = p[3] === "shape" && p[4] && p[2] ? p[4] : null;
    S.id = p[0]; S.key = p[2] || null; S.view = S.key ? "sheet" : "toc";
    if (p[3] === "fx" && p[4]) {
      const ex = p[5] || "0";
      if (!S.fx || S.fx.m !== p[4] || S.fx.ex !== ex) {
        S.fx = { m: p[4], ex, data: null };
        getJSON(`/api/jobs/fx?m=${encodeURIComponent(p[4])}&ex=${encodeURIComponent(ex)}`).then(d => { if (S.fx && S.fx.m === p[4] && S.fx.ex === ex) { S.fx.data = d; render(); } }, () => { S.fx = null; });
      }
    } else S.fx = null;
    if (!man()) {
      render();
      try { await manifest(S.id); } catch (e) { ERR = String(e.message || e); }
    }
    render();
  }

  // up one level: sheet → contents → all jobs; a field example's sheet goes back to its card on Field examples
  function up() {
    if (S.view === "sheet" && S.fx) { location.href = "/#fx/" + Shell.fxSlug(S.fx.m); return; }
    if (S.view === "sheet" && S.sh) { location.href = "/#shape/" + encodeURIComponent(S.sh.trim()); return; }
    go(S.view === "sheet" ? "#" + S.id : "#");
  }

  function step(d) {
    const m = man(); if (!m) return;
    const L = flat(m);
    if (S.view === "toc") { if (d > 0 && L.length) go(sheetHash(S.id, L[0].key, S.fx)); return; }
    const i = L.findIndex(x => x.key === S.key), n = L[i + d];
    if (n) go(sheetHash(S.id, n.key, S.fx));
  }

  /* ---------------- events ---------------- */
  document.addEventListener("click", e => {
    const t = e.target.closest("[data-act],[data-href],[data-copy],[data-roll]"); if (!t) return;
    const d = t.dataset;
    if (d.roll) {
      e.preventDefault(); e.stopPropagation();
      ROLL[d.roll] = (ROLL[d.roll] || 0) + 1; store("sj-roll", ROLL);
      const im = t.closest(".jcard").querySelector("img"); if (im) im.src = thumbSrc(JBY[d.roll]);
      return;
    }
    if (d.copy != null) return;   // click-to-copy and the theme toggle: Shell
    if (d.href) { go(d.href); return; }
    switch (d.act) {
      case "home": go("#"); break;
      case "jobtoc": up(); break;
      case "prev": step(-1); break;
      case "next": step(1); break;
      case "fit": view.fit(true); break;
      case "zin": view.zoomBy(1.25); break;
      case "zout": view.zoomBy(0.8); break;
      case "full": view.fullscreen(); break;
      case "vgrid": SheetView.setGrid(!SheetView.grid()); break;   // one setting for every sheet
      case "wzoom": SheetView.setWheelZoom(!SheetView.wheelZoom()); break;   // likewise
      case "toc": toggleToc(); break;
      case "grid": case "rows": S.grid = d.act === "grid"; store("sj-grid", S.grid); render(); break;
      case "guide": Guide.toggle(); break;   // guide (#8)
      case "review": Review.toggle(); Home.reload(); break;   // synonym review (#5); the home panel recounts what is left
      case "refresh": Refresh.toggle(); break;   // refresh (#9)
      case "fxclose": go(sheetHash(S.id, S.key, null)); break;
      case "shclose": go(sheetHash(S.id, S.key, null, null)); break;
      case "fold": fold(t); break;
    }
  });
  document.addEventListener("click", e => { if (e.target.closest(".jcard,.jrow")) { const g = $("#jobs"); if (g) S.listScroll = g.scrollTop; } }, true);
  document.addEventListener("keydown", e => {
    if (e.target.matches && e.target.matches("[data-act=fold]") && (e.key === "Enter" || e.key === " ")) { e.preventDefault(); e.target.click(); }
  });
  document.addEventListener("change", e => { if (e.target.dataset.act === "sort") { S.sort = e.target.value; store("sj-sort", S.sort); render(); } });
  let qT = null;
  document.addEventListener("input", e => {
    if (e.target.id !== "q") return;
    const v = e.target.value;
    Shell.sq(v);   // shared with the other tabs
    if (S.view !== "list") return;   // in a job the box only searches all jobs, on Enter
    if (Search.typing(v)) { clearTimeout(qT); return; }
    clearTimeout(qT);
    qT = setTimeout(() => {
      if (S.view !== "list") return;
      S.jf = v; $("#jobs").innerHTML = jobsHTML();
      const L = visibleJobs(); $("#nj").textContent = L.length; $("#ns").textContent = L.reduce((a, j) => a + (j.sheets || 0), 0).toLocaleString() + " sheets";
    }, 40);
  });
  document.addEventListener("keydown", e => {
    if (Search.find(e)) return;   // Ctrl+F: the hits panel
    const typing = /^(INPUT|TEXTAREA|SELECT)$/.test(e.target.tagName);
    if (e.target.id === "q") {
      if (S.view !== "list") {   // in a job or field example the box searches the catalog: Enter leaves the drawing for it
        if (e.key === "Enter") { e.preventDefault(); Search.catalog(e.target.value); }
        else if (e.key === "Escape") { e.preventDefault(); e.target.blur(); }
        return;
      }
      if (Search.qKey(e)) return;
      if (e.key === "Escape") { if (e.target.value) { e.target.value = ""; e.target.dispatchEvent(new Event("input", { bubbles: true })); } else e.target.blur(); }
      if (e.key === "Enter" && S.view === "list") { const L = visibleJobs(); if (L.length === 1) go("#" + L[0].id); }
      return;
    }
    if (typing || e.ctrlKey || e.metaKey || e.altKey) return;
    if (Review.key(e)) return;   // synonym review (#5): its keys while open
    if (Guide.key(e)) return;   // ? and Esc (#8)
    if (Search.key(e)) return;
    if (S.view === "list") {   // Esc on all jobs: clear the search or filter
      const q = $("#q");
      if (e.key === "Escape" && q && q.value) { e.preventDefault(); q.value = ""; q.dispatchEvent(new Event("input", { bubbles: true })); }
      return;
    }
    // PgDn / PgUp too, as Visio's full screen pages (its Ctrl+PgDn / Ctrl+PgUp switch browser tabs)
    if (e.key === "ArrowRight" || e.key === "PageDown") { e.preventDefault(); step(1); }
    else if (e.key === "ArrowLeft" || e.key === "PageUp") { e.preventDefault(); step(-1); }
    else if (e.key === "Escape") { if (document.fullscreenElement) return; up(); }
    else if (S.view !== "sheet") return;
    else if (e.key === "f" || e.key === "F") view.fullscreen();
    else if (e.key === "0") view.fit(true);
    else if (e.key === "+" || e.key === "=") view.zoomBy(1.25);
    else if (e.key === "-") view.zoomBy(0.8);
    else if (e.key === "t" || e.key === "T") toggleToc();
    else if (e.key === "g" || e.key === "G") SheetView.setGrid(!SheetView.grid());
    else if (e.key === "z" || e.key === "Z") SheetView.setWheelZoom(!SheetView.wheelZoom());
  });
  window.addEventListener("hashchange", route);

  /* ---------------- boot ---------------- */
  (async () => {
    Shell.init({ onTheme: render, onShow: async () => { for (const k in EST) delete EST[k]; await route(); Search.carry(); } });
    // the list came with the page (/api/jobs.js), so all jobs paints in its first frame (the crossfade from another tab)
    try { JOBS = window.JOBS_PRELOAD || await getJSON("/api/jobs"); } catch (e) { ERR = "Could not load the job list: " + (e.message || e); }
    JBY = Object.fromEntries(JOBS.map(j => [j.id, j]));
    Guide.init({ render });
    Review.init({ render, esc });
    Refresh.init({ render, esc, async reload() {      // refresh (#9): the rebuilt list and manifests
      try { JOBS = await getJSON("/api/jobs"); JBY = Object.fromEntries(JOBS.map(j => [j.id, j])); } catch (_) {}
      for (const k of Object.keys(MAN)) delete MAN[k];
      Home.reload();
      if (S.id && JBY[S.id]) { view.url = null; try { await manifest(S.id); } catch (_) {} }
      render();
    } });
    Search.init({ S, go, sheetHash, render, view, man, flat, jcard, jrow, esc, get JBY() { return JBY; } });
    await route(); Search.carry();   // text in the box from another tab: search it here too
  })();
})();
