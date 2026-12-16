/* Jobs tab: job list → full-width TOC → one sheet at a time (SheetView), details on the right.
 * Deep links: #<job>                    the job's TOC
 *             #<job>/<section>/<sheet>  a sheet (section = the drawing's number, e.g. 03; the sheet key decides)
 *             …/fx/<shape type>/<n>     the same, with field example n's highlight boxes
 *             #fx/<shape type>/<n>      a field example, resolved to its job and first sheet
 * Data: /api/jobs (index), /api/jobs/<id> (manifest), /api/jobs/fx, /jobs-data/<id>/… (SVGs, thumbnails). */
(function () {
  "use strict";
  const $ = (s, r = document) => r.querySelector(s), $$ = (s, r = document) => [...r.querySelectorAll(s)];
  const esc = s => String(s ?? "").replace(/[&<>"']/g, c => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
  const store = (k, v) => { try { if (v === undefined) return JSON.parse(localStorage.getItem(k) || "null"); localStorage.setItem(k, JSON.stringify(v)); } catch (_) { return null; } };
  const hashStr = s => { let h = 2166136261; for (const c of s) { h ^= c.codePointAt(0); h = Math.imul(h, 16777619); } return h >>> 0; };
  const month = d => (d || "").slice(0, 7);

  const I = {
    prev: '<path d="M10 3 5 8l5 5"/>', next: '<path d="m6 3 5 5-5 5"/>', back: '<path d="M7 4 3 8l4 4M3 8h10"/>',
    grid: '<rect x="2.5" y="2.5" width="4.5" height="4.5" rx=".8"/><rect x="9" y="2.5" width="4.5" height="4.5" rx=".8"/><rect x="2.5" y="9" width="4.5" height="4.5" rx=".8"/><rect x="9" y="9" width="4.5" height="4.5" rx=".8"/>',
    list: '<path d="M2 4h12M2 8h12M2 12h12"/>', toc: '<rect x="2" y="2.5" width="12" height="11" rx="1.5"/><path d="M6 2.5v11"/>',
    fit: '<rect x="1.5" y="3" width="13" height="10" rx="1"/><path d="M4 8h8M6 6 4 8l2 2M10 6l2 2-2 2"/>', full: '<path d="M6 2H2v4M14 6V2h-4M10 14h4v-4M2 10v4h4"/>',
    plus: '<path d="M8 3v10M3 8h10"/>', minus: '<path d="M3 8h10"/>', x: '<path d="m4 4 8 8M12 4l-8 8"/>',
    roll: '<path d="M13 8a5 5 0 1 1-1.5-3.5M13 2v3h-3"/>', search: '<circle cx="7" cy="7" r="4.5"/><path d="m10.5 10.5 3 3"/>',
    sun: '<circle cx="8" cy="8" r="3"/><path d="M8 1.5v1.5M8 13v1.5M1.5 8H3M13 8h1.5M3.4 3.4l1 1M11.6 11.6l1 1M3.4 12.6l1-1M11.6 4.4l1-1"/>',
    moon: '<path d="M13.5 9.5A5.5 5.5 0 0 1 6.5 2.5a5.5 5.5 0 1 0 7 7z"/>',
  };
  const svgI = k => `<svg viewBox="0 0 16 16" fill="none" stroke="currentColor" stroke-width="1.6" aria-hidden="true">${I[k]}</svg>`;
  const ib = (k, act, label, extra = "") => `<button class="ico" type="button" data-act="${act}" aria-label="${label}" title="${label}" ${extra}>${svgI(k)}</button>`;

  /* ---------------- state ---------------- */
  const S = { view: "list", id: null, key: null, fx: null, jf: "", tf: "", sort: store("sj-sort") || "new",
    grid: store("sj-grid") !== false, toc: store("sj-toc") !== false };
  let JOBS = [], JBY = {}, ERR = "";
  const MAN = {};                       // id -> manifest (or a promise of it)
  const ROLL = store("sj-roll") || {};  // id -> re-roll count for the card thumbnail
  const view = new SheetView(document.createElement("div"), { onView: null });
  if (window.Mates) Mates.attach(view, { state: () => ({ id: S.id, key: S.key }), open: key => go(sheetHash(S.id, key, S.fx)),
    label: key => { const m = man(), x = m && flat(m).find(x => x.key === key); return x ? x.label : null; } });   // jump to mate (#4)
  const isDark = () => document.documentElement.classList.contains("dark");

  async function getJSON(u) { const r = await fetch(u); if (!r.ok) throw new Error(`${u}: HTTP ${r.status}`); return r.json(); }
  function manifest(id) {
    if (!MAN[id]) MAN[id] = getJSON(`/api/jobs/${id}`).then(m => (MAN[id] = m), e => { delete MAN[id]; throw e; });
    return Promise.resolve(MAN[id]);
  }
  const man = () => (S.id && MAN[S.id] && !(MAN[S.id] instanceof Promise) ? MAN[S.id] : null);
  const flat = m => m.sections.flatMap((s, si) => s.sheets.map(x => ({ ...x, si, sec: s })));
  const secTok = (s, i) => (s.label.match(/^(\d+)/) || [])[1] || String(i + 1);
  function sheetHash(id, key, fx) {
    const m = MAN[id]; let tok = "0";
    if (m && !(m instanceof Promise)) { const x = flat(m).find(x => x.key === key); if (x) tok = secTok(x.sec, x.si); }
    return `#${id}/${tok}/${key}` + (fx ? `/fx/${encodeURIComponent(fx.m)}/${fx.ex}` : "");
  }
  const go = h => { if (location.hash !== h) location.hash = h; else route(); };

  /* ---------------- logo, recoloured to the steel blue pair ---------------- */
  let LOGO = "", LOGO_RAW = null;
  async function paintLogo() {
    if (LOGO_RAW === null) LOGO_RAW = await fetch("/brand/logo.svg").then(r => (r.ok ? r.text() : ""), () => "");
    const [a, b] = isDark() ? ["#8db3d4", "#4f80a8"] : ["#2f5f86", "#86a9c4"];
    if (LOGO) URL.revokeObjectURL(LOGO);
    LOGO = LOGO_RAW ? URL.createObjectURL(new Blob([LOGO_RAW.replace(/#3F80D0/gi, a).replace(/#44B15B/gi, b)], { type: "image/svg+xml" })) : "";
    $$("img.logo").forEach(i => { i.src = LOGO; i.hidden = !LOGO; });
  }

  /* ---------------- header ---------------- */
  const TABS = [["Jobs", "/jobs/"], ["Shapes", "/"], ["Parts", "/#parts"], ["Field examples", "/#fx"]];
  function header() {
    const ph = S.view === "list" ? "Filter jobs, or Enter to search every sheet" : "Filter sheets, or Enter to search this job";
    const tools = S.view === "list"
      ? `<select class="sortsel" data-act="sort" aria-label="Sort">${[["new", "Newest"], ["old", "Oldest"], ["name", "Name"], ["num", "Job no."], ["sheets", "Most sheets"]]
          .map(([k, l]) => `<option value="${k}"${S.sort === k ? " selected" : ""}>${l}</option>`).join("")}</select>
         <span class="pill"><button type="button" data-act="grid" aria-pressed="${S.grid}" title="Grid" aria-label="Grid">${svgI("grid")}</button><button type="button" data-act="rows" aria-pressed="${!S.grid}" title="List" aria-label="List">${svgI("list")}</button></span>`
      : S.view === "sheet" ? ib("toc", "toc", "Sheets panel (T)", `aria-pressed="${S.toc}"`) : "";
    return `<header class="top">
      <div class="cell brand"><a href="#" aria-label="All jobs"><img class="logo" alt="" src="${LOGO}" ${LOGO ? "" : "hidden"}></a></div>
      <nav class="cell"><div class="tabs">${TABS.map(([l, h]) => `<a class="tab" href="${h}"${l === "Jobs" ? ' aria-current="page"' : ""}>${l}</a>`).join("")}<button class="tab gd-link" type="button" data-act="guide" aria-pressed="${Guide.isOpen()}" title="Search syntax and keys (?)">Guide</button></div></nav>
      <div class="cell"><div class="sbox"><span class="muted" style="display:grid">${svgI("search")}</span>
        ${Search.before()}<input id="q" type="search" autocomplete="off" spellcheck="false" placeholder="${ph}" aria-label="${ph}" value="${esc(Search.value() ?? (S.view === "list" ? S.jf : S.tf))}">${Search.after()}<button class="ico gd-q" type="button" data-act="guide" aria-pressed="${Guide.isOpen()}" aria-label="Guide (?)" title="Guide (?)">?</button></div></div>
      <div class="cell">${tools}${Refresh.button()}${ib(isDark() ? "sun" : "moon", "theme", isDark() ? "Light mode" : "Dark mode")}</div></header>`;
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
  function jcard(j, big) {
    const src = thumbSrc(j);
    return `<a class="jcard${big ? " big" : ""}" href="#${j.id}" data-job="${j.id}"><span class="th">${src ? `<img loading="lazy" decoding="async" src="${src}" alt="">` : ""}</span>
      <span class="meta"><span class="nm">${esc(j.name)}</span><span class="sub">${[j.number, j.design_engineer_initials, month(j.first_issued), `${j.sheets} sh`].filter(Boolean).map(esc).join(" · ")}${j.in_progress ? ' · <span class="ip">in progress</span>' : ""}</span></span>
      <span class="roll" role="button" tabindex="0" data-roll="${j.id}" title="Show another sheet" aria-label="Show another sheet">${svgI("roll")}</span></a>`;
  }
  function jrow(j) {
    return `<a class="jrow" href="#${j.id}"><span class="nm ell">${esc(j.name)}</span><span>${esc(j.number || "")}</span><span>${esc(j.design_engineer_initials || "")}</span><span>${esc(j.project_manager || "")}</span><span>${esc(j.first_issued || "")}</span><span>${j.sheets}</span></a>`;
  }
  function jobsHTML() {
    if (ERR) return `<p class="empty">${esc(ERR)}</p>`;
    const sr = Search.listJobs(); if (sr != null) return sr;
    const L = visibleJobs();
    if (!L.length) return `<p class="empty">${JOBS.length ? "No job matches." : "No jobs in the library yet."}</p>`;
    if (!S.grid) return `<div class="jlist"><div class="jrow jhead"><span>Job</span><span>No.</span><span>Design</span><span>PM</span><span>First issued</span><span>Sheets</span></div>${L.map(jrow).join("")}</div>`;
    return `<div class="jgrid">${L.map((j, i) => jcard(j, i === 0 && !S.jf.trim() && S.sort === "new")).join("")}</div>`;
  }
  function listBody() {
    const L = visibleJobs(), sh = L.reduce((a, j) => a + (j.sheets || 0), 0);
    const newest = [...JOBS].sort(SORT.new).slice(0, 5);
    return `<main class="body list"><div class="cell jobsgrid scroll" id="jobs">${jobsHTML()}</div>
      <aside class="col">${Guide.cell() ?? Refresh.cell() ?? `${Search.listBand() ?? `<div class="cell band pad"><div class="lab">Jobs</div><div class="stat" id="nj">${L.length}</div><div style="font-size:13px;opacity:.9" id="ns">${sh.toLocaleString()} sheets</div></div>`}
        <div class="cell pad newest"><div class="lab" style="margin-bottom:10px">Newest</div>${newest.map(j => `<button type="button" data-href="#${j.id}" class="ell">${esc(j.name)}</button>`).join("")}</div>
        <div class="cell pad grow"><div class="lab" style="margin-bottom:10px">Keys</div><div class="muted" style="font-size:13px;line-height:2"><span class="kbd">/</span> filter · <span class="kbd">Enter</span> search · <span class="kbd">n</span> <span class="kbd">N</span> hit · <span class="kbd">←</span> <span class="kbd">→</span> sheet · <span class="kbd">F</span> fullscreen · <span class="kbd">0</span> fit · <span class="kbd">T</span> sheets panel · <span class="kbd">Esc</span> up · <span class="kbd">?</span> guide</div></div>`}</aside></main>`;
  }

  /* ---------------- job: TOC + details ---------------- */
  function tocHTML(m, wide) {
    const words = S.tf.trim().toLowerCase().split(/\s+/).filter(Boolean);
    const fxKeys = new Set(S.fx && S.fx.data && S.fx.data.job_id === S.id ? S.fx.data.views.map(v => v.key) : []);
    const secs = m.sections.map((s, si) => {
      const sheets = words.length ? s.sheets.filter(x => words.every(w => (x.label + " " + s.label).toLowerCase().includes(w))) : s.sheets;
      if (!sheets.length) return "";
      const open = wide || words.length || sheets.some(x => x.key === S.key) || !S.key;
      return `<details${open ? " open" : ""}><summary><span class="ell">${esc(s.label)}</span>${s.saved ? `<span class="sv" title="Drawing last saved">${esc(s.saved)}</span>` : ""}<span class="c">${sheets.length}</span></summary>${sheets.map(x =>
        `<button class="sh${x.key === S.key ? " on" : ""}${fxKeys.has(x.key) ? " fx" : ""}" type="button" data-href="${sheetHash(S.id, x.key, S.fx)}"${x.key === S.key ? ' aria-current="true"' : ""}><span class="n">${esc(x.number || "")}</span><span>${esc(x.name || x.label)}${Search.tocBadge(x.key)}</span></button>`).join("")}</details>`;
    }).join("");
    return `<div class="toc${wide ? " tocwide" : ""}" id="toc">${secs || '<p class="empty">No sheet matches.</p>'}</div>`;
  }
  const cp = (text, shown) => text ? `<span class="cp" tabindex="0" role="button" data-copy="${esc(text)}" title="Click to copy">${esc(shown ?? text)}</span>` : "";
  function detailsHTML(m, x) {
    const row = (k, v) => (v ? `<dt>${k}</dt><dd>${v}</dd>` : "");
    return `<div class="cell hd pad" id="details"><div class="lab" style="margin-bottom:8px">Job</div><h2 class="dname">${esc(m.name)}</h2><dl class="kv">
      ${row("Job no.", cp(m.number))}${row("Design", esc(m.design_engineer || ""))}${row("PM", esc(m.project_manager || ""))}
      ${row("Issued", esc(m.first_issued || ""))}${m.latest_issued && m.latest_issued !== m.first_issued ? row("Latest", esc(m.latest_issued)) : ""}
      ${row("Status", m.in_progress ? "In progress" : "")}${row("Saved", esc(m.last_saved || ""))}${row("Sheets", String(m.sheets ?? flat(m).length))}
      ${x ? `<span class="sep"></span>${row("Drawing", cp(x.sec.source || x.sec.file, x.sec.file))}${row("Sheet", cp(x.name || x.label))}${row("Number", esc(x.number || ""))}${row("Saved", esc(x.sec.saved || ""))}` : ""}
      </dl>${x && !x.sec.source ? '<p class="muted" style="font-size:12px;margin:12px 0 0">Set <span class="mono">source_root</span> in the config to copy the full drawing path.</p>' : ""}</div>`;
  }
  function fxHTML() {
    const f = S.fx && S.fx.data; if (!f || f.job_id !== S.id) return "";
    return `<div class="cell band pad"><div style="display:flex;align-items:center;gap:6px"><span class="lab" style="flex:1">Field example</span>${ib("x", "fxclose", "Close the example")}</div>
      <div style="font-weight:650;font-size:16px;margin:4px 0 2px">${esc(f.m)}</div><div style="font-size:13px;opacity:.9">${esc(f.tag || "untagged")} · ${esc(f.page)}</div>
      <div class="fxl">${f.views.map((v, i) => `<button type="button" class="${v.key === S.key ? "on" : ""}" data-href="${sheetHash(S.id, v.key, S.fx)}"><i>${i + 1}</i><span>${esc(v.page)}</span></button>`).join("")}</div></div>`;
  }
  function tocBody(m) {
    return `<main class="body toc"><div class="cell scroll"><div class="ch">${ib("back", "home", "All jobs (Esc)")}<b class="ell">${esc(m.name)}</b><span class="muted mono" style="font-size:12px">${esc(m.number || "")}</span><span style="flex:1"></span><span class="muted" style="font-size:12.5px">${m.sections.length} drawings · ${flat(m).length} sheets</span></div>${tocHTML(m, true)}</div>
      <aside class="col">${Guide.cell() ?? Refresh.cell() ?? detailsHTML(m, null) + Search.panel()}</aside></main>`;
  }
  function sheetBody(m) {
    const L = flat(m), i = L.findIndex(x => x.key === S.key), x = L[i];
    return `<main class="body sheet${S.toc ? "" : " notoc"}">
      <nav class="cell scroll toccell" aria-label="Sheets"><div class="ch">${ib("back", "jobtoc", "Contents (Esc)")}<b class="ell">${esc(m.name)}</b></div>${tocHTML(m, false)}</nav>
      <section class="cell stagecell"><div class="ch">${ib("prev", "prev", "Previous sheet (←)", i <= 0 ? "disabled" : "")}${ib("next", "next", "Next sheet (→)", i >= L.length - 1 ? "disabled" : "")}
        <div class="t"><b class="ell">${esc(x ? x.label : "Sheet not found")}</b><span class="muted ell" style="font-size:12.5px">${x ? esc(x.sec.label) + ` · ${i + 1} / ${L.length}` : ""}</span></div>
        ${ib("minus", "zout", "Zoom out (−)")}${ib("plus", "zin", "Zoom in (+)")}${ib("fit", "fit", "Fit (0)")}${ib("full", "full", "Fullscreen (F)")}</div><div class="slot" id="slot"></div></section>
      <aside class="col">${Guide.cell() ?? Refresh.cell() ?? detailsHTML(m, x) + fxHTML() + Search.panel()}</aside></main>`;
  }

  /* ---------------- render ---------------- */
  function render() {
    const m = man();
    let body = "";
    if (S.view === "list") body = listBody();
    else if (!m) body = `<main class="body toc"><div class="cell"><p class="empty">${esc(ERR || "Loading…")}</p></div></main>`;
    else body = S.view === "toc" ? tocBody(m) : sheetBody(m);
    $("#app").innerHTML = header() + body;
    Search.rendered();
    const slot = $("#slot");
    if (slot && m) { slot.append(view.el); showSheet(m); }
    const on = $(".toc .sh.on"); if (on) on.scrollIntoView({ block: "center" });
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
    Search.paint();
    if (window.Mates) Mates.sheet(S.id, key);
  }
  function drawFx() {
    const f = S.fx && S.fx.data;
    view.clear("fx");
    if (!f || f.job_id !== S.id || !view.svg) return;
    const v = f.views.find(v => v.key === S.key); if (!v) return;
    const col = getComputedStyle(document.documentElement).getPropertyValue("--accent").trim();
    for (const h of v.hl) view.strokeShape(h.id, col, { dash: !!h.inf });
    view.boxes(v.hl.filter(h => h.b && h.k !== "cab").map(h => ({ b: h.b, fill: h.k === "dev", pad: h.k === "dev" ? 5 : 3, dash: !!h.inf })), "fx");
    if (v.focus) view.zoomTo(v.focus, 0.5);
  }

  /* ---------------- routing ---------------- */
  async function route() {
    const p = location.hash.slice(1).split("/").map(decodeURIComponent);
    ERR = "";
    if (p[0] === "fx" && p[1]) {              // a field example: find its job and first sheet, then link there
      try {
        const d = await getJSON(`/api/jobs/fx?m=${encodeURIComponent(p[1])}&ex=${encodeURIComponent(p[2] || 0)}`);
        if (!d.job_id || !d.views.length) throw new Error("This example's job is not in the library.");
        S.fx = { m: d.m, ex: +(p[2] || 0), data: d };
        await manifest(d.job_id);
        history.replaceState(null, "", sheetHash(d.job_id, d.views[0].key, S.fx));
        return route();
      } catch (e) { S.view = "list"; ERR = String(e.message || e); render(); return; }
    }
    if (!p[0] || p[0] === "jobs" || !JBY[p[0]]) {
      S.view = "list"; S.id = S.key = null; S.fx = null; S.tf = ""; render();
      const g = $("#jobs"); if (g && S.listScroll) g.scrollTop = S.listScroll;
      return;
    }
    if (S.id !== p[0]) { S.tf = ""; view.url = null; }
    S.id = p[0]; S.key = p[2] || null; S.view = S.key ? "sheet" : "toc";
    if (p[3] === "fx" && p[4]) {
      const ex = +(p[5] || 0);
      if (!S.fx || S.fx.m !== p[4] || S.fx.ex !== ex) {
        S.fx = { m: p[4], ex, data: null };
        getJSON(`/api/jobs/fx?m=${encodeURIComponent(p[4])}&ex=${ex}`).then(d => { if (S.fx && S.fx.m === p[4] && S.fx.ex === ex) { S.fx.data = d; render(); } }, () => { S.fx = null; });
      }
    } else S.fx = null;
    if (!man()) {
      render();
      try { await manifest(S.id); } catch (e) { ERR = String(e.message || e); }
    }
    render();
  }

  function step(d) {
    const m = man(); if (!m) return;
    const L = flat(m);
    if (S.view === "toc") { if (d > 0 && L.length) go(sheetHash(S.id, L[0].key, S.fx)); return; }
    const i = L.findIndex(x => x.key === S.key), n = L[i + d];
    if (n) go(sheetHash(S.id, n.key, S.fx));
  }

  /* ---------------- copy (no toast: the text itself ticks briefly) ---------------- */
  function copy(el) {
    const t = el.dataset.copy;
    const ok = () => { el.classList.add("ok"); setTimeout(() => el.classList.remove("ok"), 900); };
    const ta = document.createElement("textarea"); ta.value = t; ta.style.cssText = "position:fixed;top:0;opacity:0";
    document.body.append(ta); ta.select(); let done = false;
    try { done = document.execCommand("copy"); } catch (_) {}
    ta.remove();
    if (done) ok(); else if (navigator.clipboard) navigator.clipboard.writeText(t).then(ok, () => {});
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
    if (d.copy != null) { copy(t); return; }
    if (d.href) { go(d.href); return; }
    switch (d.act) {
      case "home": go("#"); break;
      case "jobtoc": go("#" + S.id); break;
      case "prev": step(-1); break;
      case "next": step(1); break;
      case "fit": view.fit(); break;
      case "zin": view.zoomBy(1.25); break;
      case "zout": view.zoomBy(0.8); break;
      case "full": view.fullscreen(); break;
      case "toc": S.toc = !S.toc; store("sj-toc", S.toc); render(); break;
      case "grid": case "rows": S.grid = d.act === "grid"; store("sj-grid", S.grid); render(); break;
      case "guide": Guide.toggle(); break;   // guide (#8)
      case "refresh": Refresh.toggle(); break;   // refresh (#9)
      case "fxclose": go(sheetHash(S.id, S.key, null)); break;
      case "theme": {
        const dk = !isDark(); document.documentElement.classList.toggle("dark", dk);
        try { localStorage.setItem("sf-theme", dk ? "dark" : "light"); } catch (_) {}
        paintLogo(); render(); break;
      }
    }
  });
  document.addEventListener("click", e => { if (e.target.closest(".jcard,.jrow")) { const g = $("#jobs"); if (g) S.listScroll = g.scrollTop; } }, true);
  document.addEventListener("keydown", e => {
    if (e.target.matches && e.target.matches("[data-copy],[data-roll]") && (e.key === "Enter" || e.key === " ")) { e.preventDefault(); e.target.click(); }
  });
  document.addEventListener("change", e => { if (e.target.dataset.act === "sort") { S.sort = e.target.value; store("sj-sort", S.sort); render(); } });
  let qT = null;
  document.addEventListener("input", e => {
    if (e.target.id !== "q") return;
    const v = e.target.value;
    if (Search.typing(v)) { clearTimeout(qT); return; }
    clearTimeout(qT);
    qT = setTimeout(() => {
      if (S.view === "list") {
        S.jf = v; $("#jobs").innerHTML = jobsHTML();
        const L = visibleJobs(); $("#nj").textContent = L.length; $("#ns").textContent = L.reduce((a, j) => a + (j.sheets || 0), 0).toLocaleString() + " sheets";
      } else { S.tf = v; const m = man(), t = $("#toc"); if (m && t) t.outerHTML = tocHTML(m, S.view === "toc"); }
    }, 40);
  });
  document.addEventListener("keydown", e => {
    const typing = /^(INPUT|TEXTAREA|SELECT)$/.test(e.target.tagName);
    if (e.target.id === "q") {
      if (Search.qKey(e)) return;
      if (e.key === "Escape") { if (e.target.value) { e.target.value = ""; e.target.dispatchEvent(new Event("input", { bubbles: true })); } else e.target.blur(); }
      if (e.key === "Enter" && S.view === "list") { const L = visibleJobs(); if (L.length === 1) go("#" + L[0].id); }
      return;
    }
    if (typing || e.ctrlKey || e.metaKey || e.altKey) return;
    if (Guide.key(e)) return;   // ? and Esc (#8)
    if (e.key === "/") { e.preventDefault(); $("#q").focus(); return; }
    if (Search.key(e)) return;
    if (S.view === "list") return;
    if (e.key === "ArrowRight") { e.preventDefault(); step(1); }
    else if (e.key === "ArrowLeft") { e.preventDefault(); step(-1); }
    else if (e.key === "Escape") { if (document.fullscreenElement) return; go(S.view === "sheet" ? "#" + S.id : "#"); }
    else if (S.view !== "sheet") return;
    else if (e.key === "f" || e.key === "F") view.fullscreen();
    else if (e.key === "0") view.fit();
    else if (e.key === "+" || e.key === "=") view.zoomBy(1.25);
    else if (e.key === "-") view.zoomBy(0.8);
    else if (e.key === "t" || e.key === "T") { S.toc = !S.toc; store("sj-toc", S.toc); render(); }
  });
  window.addEventListener("hashchange", route);
  matchMedia("(prefers-color-scheme: dark)").addEventListener("change", ev => {
    if (localStorage.getItem("sf-theme")) return;
    document.documentElement.classList.toggle("dark", ev.matches); paintLogo(); render();
  });

  /* ---------------- boot ---------------- */
  (async () => {
    paintLogo().then(() => $$("img.logo").forEach(i => { i.src = LOGO; i.hidden = !LOGO; }));
    try { JOBS = await getJSON("/api/jobs"); } catch (e) { ERR = "Could not load the job list: " + (e.message || e); }
    JBY = Object.fromEntries(JOBS.map(j => [j.id, j]));
    Guide.init({ render });
    Refresh.init({ render, esc, async reload() {      // refresh (#9): the rebuilt list and manifests
      try { JOBS = await getJSON("/api/jobs"); JBY = Object.fromEntries(JOBS.map(j => [j.id, j])); } catch (_) {}
      for (const k of Object.keys(MAN)) delete MAN[k];
      if (S.id && JBY[S.id]) { view.url = null; try { await manifest(S.id); } catch (_) {} }
      render();
    } });
    Search.init({ S, go, sheetHash, render, view, man, flat, jcard, jrow, esc, get JBY() { return JBY; } });
    route();
  })();
})();
