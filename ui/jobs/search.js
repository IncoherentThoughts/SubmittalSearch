/* Search UI (#7): the header search box's search mode, hit highlighting on the sheet, the results panel and
 * the All-jobs result grid. DESIGN.md › Search; query language in engine/README.md; data from GET /api/search.
 *
 * The box filters as you type (jobs on the list, sheets in a job). Enter searches: every sheet of every job on the
 * list, the open job's scope (Sheet / Section / Job / All jobs) in a job. While a search is shown the box is in
 * search mode: typing no longer filters, Enter on the same text steps to the next hit, Esc clears.
 *
 * Hooks app.js calls (app.js keeps them to one line each):
 *   Search.init(ctx)          app context: {S, go, sheetHash, render, view, man, flat, JBY, jcard, jrow, esc}
 *   Search.before()           start of header(): HTML for the part chips (also notes whether the box had focus)
 *   Search.after()            after the box: Together-in, scope and SOO controls
 *   Search.value()            the box text while in search mode, else null
 *   Search.shown(v)           true when box text v is the search whose result is shown
 *   Search.rendered()         end of render(): give the box its focus back, scroll the current result into view
 *   Search.listJobs()         job grid / rows for an All-jobs result, else null
 *   Search.listBand()         list aside band for an All-jobs result, else null
 *   Search.panel()            results cell for the job / sheet aside ("" without a search)
 *   Search.tocBadge(k)        TOC hit badge: k = a sheet key (count + part dots) or a manifest section (total)
 *   Search.paint()            after a sheet is shown: veil, hit boxes, zoom to the current hit, picture note
 *   Search.typing(v)          input on the box: true = search mode, skip the filter
 *   Search.qKey(e)            keydown in the box: true = handled (Enter / Shift+Enter / Esc)
 *   Search.key(e)             keydown elsewhere: true = handled (n / N / Enter / Shift+Enter)
 *
 * SOO: sequence-of-operation text is left out of search unless the SOO toggle is on (engine/soo.py). It starts off on
 * every page load; a result that left SOO hits out says how many, with a button that turns it on.
 *
 * Shortcuts added here (for the guide, #8): Enter search, then next hit · Shift+Enter previous hit ·
 * n / N next / previous hit (outside the box) · Esc in the box clears the search (in a job, on the shown search, app.js goes up instead).
 */
(function () {
  "use strict";
  const NPART = 5;
  const pc = i => `var(--p${i % NPART})`;
  const LEVEL = [["page", "Sheet"], ["section", "Section"], ["job", "Job"], ["all", "All jobs"]];
  const TOGETHER = [["job", "Together in job"], ["section", "in section"], ["sheet", "on one sheet"]];
  const PER_SHEET = 8;      // result items listed per sheet before "+N more" (the current sheet lists all)
  const TOP_SHEETS = 3;     // sheets named on an All-jobs result's "where" line before "+N more"

  let A = null;             // app context
  const R = {
    text: null,             // box text in search mode (null = filter mode)
    q: "",                  // query of the shown result
    pick: "job",            // scope chosen in a job (the list always searches all jobs)
    scope: "all", at: null, // scope of the shown result and the job / sheet / section it was pinned to
    together: "job",
    soo: false,             // also search sequence-of-operation text
    res: null, err: "", hits: [], hit: -1, sheets: {}, seq: 0,
    painted: "", zoomed: "", focus: null,
    fold: {},               // results panel, several jobs: job id -> true (opened) / false (closed) by hand; reset per search
  };

  /* ---------- query parts (mirrors engine/search.py parse, for live chips) ---------- */
  function parts(q) {
    const out = []; let buf = "", sign = "+", inq = false;
    const flush = nxt => { const s = buf.trim(); if (s) out.push({ sign, text: s }); buf = ""; sign = nxt; };
    for (let i = 0; i < q.length; i++) {
      const c = q[i];
      if (c === '"') { inq = !inq; buf += c; }
      else if (!inq && c === "+") flush("+");
      else if (!inq && c === "-" && (i === 0 || /\s/.test(q[i - 1])) && i + 1 < q.length && /[\s"=\p{L}\p{N}]/u.test(q[i + 1])) flush("-");
      else buf += c;
    }
    flush("+");
    return out;
  }
  const looksLikeSearch = v => /["=]/.test(v) || parts(v).length > 1;
  const show = t => t.replace(/^=?"(.*)"$/, "$1");

  /* ---------- state ---------- */
  const active = () => !!(R.res || R.err);
  function reset() {
    R.text = null; R.q = ""; R.res = null; R.err = ""; R.hits = []; R.hit = -1; R.sheets = {}; R.painted = ""; R.zoomed = "";
    const v = A && A.view;
    if (v && v.svg) { v.clear("veil"); v.clear("hits"); }
  }
  function clear() { reset(); A.S.jf = A.S.tf = ""; A.render(); }
  function stale() {   // a result pinned to a job that is no longer open, or a job-level result on the list
    const S = A.S;
    if (!active()) return;
    if (S.view === "list" ? R.scope !== "all" : R.scope !== "all" && R.at && R.at.job !== S.id) reset();
  }

  function scopeNow() {
    const S = A.S;
    if (S.view === "list" || !S.id) return { level: "all" };
    const m = A.man(), x = m && S.key ? A.flat(m).find(x => x.key === S.key) : null;
    let level = R.pick;
    if (!x && (level === "page" || level === "section")) level = "job";
    return { level, job: S.id, key: x ? x.key : null, file: x ? x.sec.file : null };
  }

  async function run(q) {
    q = q.trim();
    if (!q) { clear(); return; }
    const sc = scopeNow(), seq = ++R.seq;
    const p = new URLSearchParams({ q, scope: sc.level, together: R.together });
    if (R.soo) p.set("soo", "1");
    if (sc.level !== "all") p.set("job", sc.job);
    if (sc.level === "section") p.set("section", sc.file);
    if (sc.level === "page") p.set("sheet", sc.key);
    let r = null, err = "";
    try {
      const resp = await fetch("/api/search?" + p);
      r = await resp.json().catch(() => null);
      if (!resp.ok) { err = (r && r.error) || `search failed (HTTP ${resp.status})`; r = null; }
    } catch (e) { err = "search failed: " + (e.message || e); }
    if (seq !== R.seq) return;
    R.text = q; R.q = q; R.scope = sc.level; R.at = sc; R.res = r; R.err = err;
    R.hits = []; R.sheets = {}; R.hit = -1; R.painted = ""; R.zoomed = ""; R.fold = {};
    for (const j of (r && r.jobs) || []) for (const s of j.sections) for (const sh of s.sheets) {
      R.sheets[j.id + "/" + sh.key] = sh;
      for (const it of sh.items) R.hits.push({ job: j.id, key: sh.key, item: it });
    }
    A.S.jf = A.S.tf = "";
    if (A.S.view !== "list" && R.hits.length) { step(1, true); return; }
    A.render();
  }

  /* ---------- stepping ---------- */
  function step(d, fresh) {
    const H = R.hits, S = A.S; if (!H.length) return;
    let i;
    const cur = H[R.hit];
    if (cur && cur.job === S.id && cur.key === S.key && !fresh) i = (R.hit + d + H.length) % H.length;
    else if (S.view === "list" || !S.id) i = d > 0 ? 0 : H.length - 1;
    else {   // from where the user is: hits on this sheet, else the next / previous sheet with hits in this job
      const m = A.man(), order = {};
      if (m) A.flat(m).forEach((x, n) => (order[x.key] = n));
      const here = order[S.key] ?? -1;
      const mine = H.map((h, n) => [h, n]).filter(([h]) => h.job === S.id);
      if (!mine.length) i = d > 0 ? 0 : H.length - 1;
      else if (d > 0) { const f = mine.find(([h]) => (order[h.key] ?? -1) >= here); i = (f || mine[0])[1]; }
      else { const f = [...mine].reverse().find(([h]) => (order[h.key] ?? -1) <= here); i = (f || mine[mine.length - 1])[1]; }
    }
    goHit(i);
  }
  function goHit(i) {
    const h = R.hits[i], S = A.S; if (!h) return;
    R.hit = i;
    if (R.fold[h.job] === false) delete R.fold[h.job];   // the job holding the current hit shows its rows
    if (h.job !== S.id || h.key !== S.key || S.view !== "sheet") A.go(A.sheetHash(h.job, h.key, null));
    else A.render();
  }

  /* ---------- header ---------- */
  function byPart() {
    if (!R.res) return null;
    const n = [];
    for (const j of R.res.jobs) j.by_part.forEach((c, i) => (n[i] = (n[i] || 0) + c));
    return n;
  }
  function chipsHTML(text) {
    const P = parts(text || "");
    if (!P.length || (P.length < 2 && !active())) return "";
    const counts = R.res && text.trim() === R.q ? byPart() : null;
    let k = 0;
    return P.map(p => {
      if (p.sign === "-") return `<span class="sr-chip neg" title="Excluded">${A.esc(show(p.text))}</span>`;
      const i = k++;
      return `<span class="sr-chip" style="--c:${pc(i)}">${A.esc(show(p.text))}${counts ? `<b>${(counts[i] || 0).toLocaleString()}</b>` : ""}</span>`;
    }).join("");
  }
  const sooBtn = () => `<button type="button" class="sr-soo" data-sr="soo" aria-pressed="${R.soo}" title="${R.soo
    ? "Searching sequence-of-operation text too: click to leave it out" : "Sequence-of-operation text is left out: click to search it too"}">SOO</button>`;
  function sooHint(r) {   // a result that left SOO hits out: how many, and a button that searches them too
    const n = r && !r.soo ? r.soo_hits || 0 : 0;
    return n ? `<button type="button" class="sr-sooh" data-sr="soo" title="Search sequence-of-operation text too">+${n.toLocaleString()} in SOO text</button>` : "";
  }
  function controlsHTML(text) {
    const S = A.S, multi = parts(text || "").length > 1;
    const tog = sooBtn() + (multi ? `<select class="sortsel sr-sel" data-sr-sel="together" aria-label="Together in" title="Every part must appear in the same…">${TOGETHER
      .map(([k, l]) => `<option value="${k}"${R.together === k ? " selected" : ""}>${l}</option>`).join("")}</select>` : "");
    if (S.view === "list" || !S.id) return tog + `<span class="lab sr-scope" title="Search scope">All jobs</span>`;
    const sc = active() ? R.scope : scopeNow().level, noSheet = S.view !== "sheet";
    return tog + `<select class="sortsel sr-sel" data-sr-sel="scope" aria-label="Search scope" title="Search scope">${LEVEL
      .map(([k, l]) => `<option value="${k}"${sc === k ? " selected" : ""}${noSheet && (k === "page" || k === "section") ? " disabled" : ""}>${l}</option>`).join("")}</select>`;
  }
  function refreshBar(text) {
    const c = document.getElementById("srchips"), t = document.getElementById("srctl");
    if (c) c.innerHTML = chipsHTML(text);
    if (t) t.innerHTML = controlsHTML(text);
  }

  /* ---------- results ---------- */
  function snip(it) {
    const s = it.snippet || ""; let o = "", p = 0;
    for (const [a, b] of it.marks || []) { if (a < p) continue; o += A.esc(s.slice(p, a)) + "<mark>" + A.esc(s.slice(a, b)) + "</mark>"; p = b; }
    // found through a synonym (#5): the meaning it matched, so "HP" hits for heat pump and horsepower stay apart
    return o + A.esc(s.slice(p)) + (it.means ? `<span class="hit-means">= ${A.esc(it.means)}</span>` : "");
  }
  function headHTML() {
    const r = R.res, n = R.hits.length;
    if (R.err) return `<div class="ch sr-ch"><span class="lab" style="flex:1">Search</span>${btn("x", "clear", "Clear the search (Esc)")}</div><p class="sr-err">${A.esc(R.err)}</p>`;
    const jobs = r.jobs.length, s = k => (k === 1 ? "" : "s");
    const across = jobs > 1 || R.scope === "all" ? ` across <b>${jobs.toLocaleString()}</b> job${s(jobs)}` : "";
    return `<div class="ch sr-ch"><span class="sr-txt"><span class="sr-sum"><b class="sr-total">${r.total.toLocaleString()}</b> hit${s(r.total)}${across}</span>
      ${n ? `<span class="sr-pos">${R.hit >= 0 ? (R.hit + 1).toLocaleString() : "–"} / ${n.toLocaleString()}</span>` : ""}</span>
      ${btn("prev", "prev", "Previous hit (Shift+Enter, N)", n ? "" : "disabled")}${btn("next", "next", "Next hit (Enter, n)", n ? "" : "disabled")}${btn("x", "clear", "Clear the search (Esc)")}</div>${sooHint(r)}`;
  }
  const ICON = { prev: '<path d="M10 3 5 8l5 5"/>', next: '<path d="m6 3 5 5-5 5"/>', x: '<path d="m4 4 8 8M12 4l-8 8"/>' };
  const btn = (k, act, label, extra = "") => `<button class="ico" type="button" data-sr="${act}" aria-label="${label}" title="${label}" ${extra}><svg viewBox="0 0 16 16" fill="none" stroke="currentColor" stroke-width="1.6" aria-hidden="true">${ICON[k]}</svg></button>`;

  // several jobs: a job's rows show when it was opened by hand, else (unless closed by hand) when it is the open job or holds the current hit
  function expanded(j) {
    const f = R.fold[j.id], cur = R.hits[R.hit];
    return f ?? (j.id === A.S.id || !!(cur && cur.job === j.id));
  }
  function listHTML() {
    const r = R.res, S = A.S;
    const cur = R.hits[R.hit], multi = r.jobs.length > 1 || R.scope === "all";
    let i = 0, body = "";
    for (const j of r.jobs) {
      const open = !multi || expanded(j);
      if (multi) body += `<button type="button" class="sr-job${j.id === S.id ? " here" : ""}" data-sr="job" data-job="${A.esc(j.id)}" aria-expanded="${open}" title="${open ? "Fold" : "Show its hits"}"><span class="ell">${A.esc(j.name)}</span><span class="sr-c">${j.hits.toLocaleString()}</span></button>`;
      for (const s of j.sections) {
        if (open) body += `<div class="sr-sec ell">${A.esc(s.label)}</div>`;
        for (const sh of s.sheets) {
          const first = i;
          i += sh.items.length;   // data-i counts every item, listed or not
          if (!open) continue;
          const here = j.id === S.id && sh.key === S.key, onCur = cur && cur.job === j.id && cur.key === sh.key;
          const listed = here || onCur ? sh.items.length : Math.min(sh.items.length, PER_SHEET);
          body += `<button type="button" class="sr-sh${here ? " here" : ""}" data-sr="hit" data-i="${first}"><span class="ell">${A.esc(sh.label)}</span>${sh.by_part.map((c, k) => c ? `<i style="--c:${pc(k)}" title="part ${k + 1}: ${c}"></i>` : "").join("")}<span class="sr-c">${sh.hits}</span></button>`;
          sh.items.forEach((it, n) => {
            if (n < listed) body += `<button type="button" class="sr-it${it.kind === "typo" ? " typo" : ""}${first + n === R.hit ? " on" : ""}" style="--c:${pc(it.part)}" data-sr="hit" data-i="${first + n}"${it.kind === "typo" ? ' title="Close match (one typo)"' : ""}><i></i><span>${snip(it)}</span></button>`;
          });
          if (listed < sh.items.length) body += `<button type="button" class="sr-it more" data-sr="hit" data-i="${first + listed}"><i></i><span>+${sh.items.length - listed} more</span></button>`;
          if (sh.hits > sh.items.length) body += `<div class="sr-more muted">${sh.hits - sh.items.length} more not listed</div>`;
        }
      }
    }
    if (!r.jobs.length) body = `<p class="empty">No hits${R.scope !== "all" ? ` in this ${R.scope === "page" ? "sheet" : R.scope}` : ""}.</p>`;
    if (r.truncated) body += `<p class="sr-more muted">Only the first ${R.hits.length.toLocaleString()} hits are listed; the counts cover all.</p>`;
    return body;
  }
  function panel() {
    stale();
    if (!active() || A.S.view === "list") return "";
    if (!R.res) return `<div class="cell sr-res">${headHTML()}</div>`;
    return `<div class="cell sr-res">${headHTML()}<div class="scroll sr-list" id="srlist">${listHTML()}</div></div>`;
  }
  // fold / unfold a job in place: no re-render, so the list keeps its scroll position and the drawing stays put
  function toggleJob(id) {
    const j = R.res && R.res.jobs.find(j => j.id === id); if (!j) return;
    R.fold[id] = !expanded(j);
    const L = document.getElementById("srlist"); if (!L) { A.render(); return; }
    const top = L.scrollTop;
    L.innerHTML = listHTML();
    L.scrollTop = top;
    const b = [...L.querySelectorAll(".sr-job")].find(b => b.dataset.job === id); if (b) b.focus({ preventScroll: true });
  }

  // where a job's hits are: its sheets with the most hits (ties in document order), "+N more" for the rest
  function topSheets(j) {
    const all = [];
    for (const s of j.sections) for (const sh of s.sheets) all.push(sh);
    return all.map((sh, n) => [sh, n]).sort((a, b) => b[0].hits - a[0].hits || a[1] - b[1]).map(([sh]) => sh);
  }
  function whereHTML(j) {
    const T = topSheets(j); if (!T.length) return "";
    const one = sh => `<span class="sr-ws"><span class="sr-wn">${A.esc(sh.label)}</span><b>${sh.hits.toLocaleString()}</b></span>`;
    const rest = T.length - TOP_SHEETS;
    const tip = T.slice(0, 12).map(sh => `${sh.label}: ${sh.hits}`).join("\n") + (T.length > 12 ? `\n+${T.length - 12} more sheets` : "");
    return `<span class="sr-where" title="${A.esc(tip)}"><span class="sr-wl">${T.slice(0, TOP_SHEETS).map(one).join("")}</span>${rest > 0 ? `<span class="sr-wm">+${rest} more</span>` : ""}</span>`;
  }
  function listJobs() {
    stale();
    if (!active() || R.scope !== "all") return null;
    if (R.err) return `<p class="empty">${A.esc(R.err)}</p>`;
    const L = R.res.jobs.filter(j => A.JBY[j.id]);
    if (!L.length) return `<p class="empty">No job has every part${parts(R.q).length > 1 ? ` together in one ${R.res.effective_together === "sheet" ? "sheet" : R.res.effective_together}` : ""}.</p>`;
    const badge = j => `<span class="sr-badge" title="${j.hits} hits">${j.hits.toLocaleString()}</span>`;
    if (!A.S.grid) return `<div class="jlist"><div class="jrow jhead"><span>Job</span><span>No.</span><span>Design</span><span>PM</span><span>First issued</span><span>Hits</span></div>${L.map(j =>
      A.jrow(A.JBY[j.id]).replace(/<span>[^<]*<\/span><\/a>$/, `<span class="sr-rowhits">${j.hits.toLocaleString()}</span>${whereHTML(j)}</a>`)).join("")}</div>`;
    return `<div class="jgrid">${L.map(j => A.jcard(A.JBY[j.id], false).replace('<span class="th">', `<span class="th">${badge(j)}`)
      .replace(/(<span class="sub">.*?<\/span>)(<\/span>\s*<span class="roll")/s, `$1${whereHTML(j)}$2`)).join("")}</div>`;
  }
  function listBand() {
    stale();
    if (!active() || R.scope !== "all") return null;
    const r = R.res;
    return `<div class="cell band pad"><div style="display:flex;align-items:center;gap:6px"><span class="lab" style="flex:1">Hits</span>${btn("x", "clear", "Clear the search (Esc)")}</div>
      <div class="stat">${r ? r.total.toLocaleString() : "–"}</div><div style="font-size:13px;opacity:.9">${r ? `${r.jobs.length} job${r.jobs.length === 1 ? "" : "s"} · ${r.ms} ms` : A.esc(R.err)}</div>
      ${sooHint(r)}${r && r.hits !== 0 ? `<div style="font-size:12.5px;opacity:.85;margin-top:10px">Open a job, then <span class="kbd sr-kbd">n</span> steps through its hits.</div>` : ""}</div>`;
  }

  function tocBadge(x) {   // a sheet key: its hit count (+ a dot per part on it); a manifest section: its total
    if (!R.res || !A.S.id) return "";
    const rec = k => R.sheets[A.S.id + "/" + k];
    const plural = n => `${n.toLocaleString()} hit${n === 1 ? "" : "s"}`;
    if (typeof x === "object") {
      const n = x.sheets.reduce((a, s) => a + ((rec(s.key) || {}).hits || 0), 0);
      return n ? `<span class="sr-tc sec" title="${plural(n)} in this drawing">${n.toLocaleString()}</span>` : "";
    }
    const sh = rec(x); if (!sh) return "";
    const multi = parts(R.q).filter(p => p.sign === "+").length > 1;
    const dots = multi ? sh.by_part.map((c, k) => (c ? `<i style="--c:${pc(k)}" title="part ${k + 1}: ${c}"></i>` : "")).join("") : "";
    return `<span class="sr-tc" title="${plural(sh.hits)}">${dots}<b>${sh.hits.toLocaleString()}</b></span>`;
  }

  /* ---------- on the sheet ---------- */
  function tight(v, it) {   // the hit's own text, measured, else the index's text block
    const g = it.el && v.svg.querySelector("#" + CSS.escape(it.el));
    const t = g && (g.querySelector(":scope > text") || g.querySelector("text"));
    const b = t && v.bboxOf(t);
    if (b && b[2] > 0.5 && b[3] > 0.5) {
      const [x, y, w, h] = it.box;   // keep it only if it sits on the indexed block
      if (b[0] < x + w + 20 && b[0] + b[2] > x - 20 && b[1] < y + h + 20 && b[1] + b[3] > y - 20) return b;
    }
    return it.box;
  }
  function note(v) {
    const S = A.S, rec = R.sheets[S.id + "/" + S.key];
    const n = rec ? rec.pictures || 0 : v.svg.querySelectorAll("foreignObject").length;
    let el = v.el.querySelector(".sr-note");
    if (!n) { if (el) el.remove(); return; }
    if (!el) { el = document.createElement("div"); el.className = "sr-note"; v.el.append(el); }
    el.textContent = `${n} picture shape${n === 1 ? "" : "s"} on this sheet ${n === 1 ? "isn't" : "aren't"} searchable`;
  }
  function paint() {
    const v = A.view, S = A.S;
    if (!v.svg) return;
    note(v);
    stale();
    const here = [];
    R.hits.forEach((h, i) => { if (h.job === S.id && h.key === S.key) here.push([h, i]); });
    if (!here.length) { v.clear("veil"); v.clear("hits"); return; }
    const sig = `${R.seq}/${S.id}/${S.key}`, first = R.painted !== sig;
    R.painted = sig;
    if (!R.boxes || R.boxes.sig !== sig) R.boxes = { sig, b: here.map(([h]) => tight(v, h.item)) };
    const B = R.boxes.b, cur = R.hits[R.hit], curHere = cur && cur.job === S.id && cur.key === S.key;
    const zsig = `${R.seq}/${R.hit}`, zoom = curHere && R.zoomed !== zsig;
    v.veil(B.map(b => ({ b })), 0.5);
    v.boxes(here.map(([h, i], n) => ({
      b: B[n], color: pc(h.item.part), pad: 3,
      cls: "sr-hit" + (h.item.kind === "typo" ? " sr-typo" : "") + (i === R.hit ? " sr-cur" : "") + (first || (zoom && i === R.hit) ? "" : " sr-still"),
    })), "hits");
    if (zoom) { R.zoomed = zsig; v.zoomTo(B[here.findIndex(([, i]) => i === R.hit)], 0.3); }
  }

  /* ---------- hooks ---------- */
  function before() {
    stale();
    const a = document.activeElement;
    R.focus = a && a.id === "q" ? [a.selectionStart, a.selectionEnd] : null;
    const text = R.text ?? "";
    return `<span class="sr-chips" id="srchips">${R.text != null ? chipsHTML(text) : ""}</span>`;
  }
  const after = () => `<span class="sr-ctl" id="srctl">${controlsHTML(R.text ?? "")}</span>`;
  function rendered() {
    const q = document.getElementById("q");
    if (q && R.focus) { q.focus(); try { q.setSelectionRange(...R.focus); } catch (_) {} }
    R.focus = null;
    const on = document.querySelector("#srlist .sr-it.on") || document.querySelector("#srlist .sr-sh.here");
    if (on) on.scrollIntoView({ block: "nearest" });
  }
  function typing(v) {
    if (!v.trim()) { if (active()) { clear(); return true; } R.text = null; refreshBar(""); return false; }
    if (!active() && !looksLikeSearch(v)) { R.text = null; refreshBar(""); return false; }
    R.text = v; refreshBar(v);
    if (A.S.jf || A.S.tf) {   // leave the filter: show everything again
      A.S.jf = A.S.tf = "";
      A.render();
    }
    return true;
  }
  function qKey(e) {
    if (e.key === "Enter") {
      e.preventDefault();
      const v = e.target.value.trim();
      if (R.res && v === R.q && R.hits.length && A.S.view !== "list") step(e.shiftKey ? -1 : 1);
      else if (v && !(R.res && v === R.q)) run(v);
      return true;
    }
    if (e.key === "Escape" && (active() || R.text != null)) { e.preventDefault(); e.target.value = ""; clear(); return true; }
    return false;
  }
  function key(e) {
    if (!R.hits.length || A.S.view === "list" && !R.hits.length) return false;
    if (e.key === "n" || e.key === "N" || e.key === "Enter") {
      if (e.key === "Enter" && e.target.closest && e.target.closest("button,a,[role=button],select,summary")) return false;
      e.preventDefault(); step(e.key === "N" || (e.key === "Enter" && e.shiftKey) ? -1 : 1); return true;
    }
    return false;
  }

  document.addEventListener("click", e => {
    const t = e.target.closest("[data-sr]"); if (!t || !A) return;
    const d = t.dataset.sr;
    if (d === "clear") { const q = document.getElementById("q"); if (q) q.value = ""; clear(); }
    else if (d === "prev") step(-1);
    else if (d === "next") step(1);
    else if (d === "hit") goHit(+t.dataset.i);
    else if (d === "job") toggleJob(t.dataset.job);
    else if (d === "soo") {
      R.soo = !R.soo;
      const q = document.getElementById("q"), v = (q && q.value.trim()) || R.q;
      if (v && (active() || R.text != null)) run(v); else refreshBar(R.text ?? "");
    }
  });
  document.addEventListener("change", e => {
    const k = e.target.dataset && e.target.dataset.srSel; if (!k || !A) return;
    if (k === "scope") R.pick = e.target.value; else R.together = e.target.value;
    const q = document.getElementById("q"), v = (q && q.value.trim()) || R.q;
    if (v) run(v);
  });

  window.Search = {
    init(ctx) { A = ctx; }, before, after, value: () => R.text, shown: v => active() && String(v).trim() === R.q, rendered, listJobs, listBand, panel, tocBadge, paint, typing, qKey, key,
    _parts: parts,
  };
})();
