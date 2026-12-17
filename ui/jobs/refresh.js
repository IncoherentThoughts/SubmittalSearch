/* Refresh (#9, DESIGN.md › Keeping it current): a panel in the right-hand Bento cell.
 *   Check   POST /api/refresh?dry_run=1: compares source drawing dates with the local copies, writes nothing, and
 *           lists new / changed / removed drawings per job with both dates.
 *   Update  POST /api/refresh: copies, indexes, renders (hidden Visio), slims and rebuilds only what changed.
 * Progress comes from GET /api/refresh (polled once a second while running). Manual only: nothing runs by itself.
 * When an update finishes the app reloads the job list and drops cached manifests (the server already serves the
 * rebuilt files; no restart).
 *
 * Hooks app.js calls (one line each):
 *   Refresh.init({render, reload, esc})  app context; reload() refetches the job list
 *   Refresh.button()                     the header button
 *   Refresh.cell()                       the panel for the aside while open, else null
 *   Refresh.toggle()                     open / close (data-act="refresh")
 *   Refresh.isOpen()
 */
(function () {
  "use strict";
  let A = null, open = false, st = null, timer = null, seenFinish = null;
  const esc = s => (A ? A.esc(s) : String(s ?? ""));
  const STEPS = { compare: "Comparing dates", copy: "Copying drawings", jobs: "Job list", index: "Reading drawings",
    meta: "Job info", render: "Rendering (hidden Visio)", library: "Slimming and manifests", mates: "Cable mates", shapes: "Shape names", attached: "Parts attached to shapes",
    search: "Search index", done: "Done", start: "Starting" };
  const ICON = '<svg viewBox="0 0 16 16" fill="none" stroke="currentColor" stroke-width="1.6" aria-hidden="true"><path d="M13.5 8A5.5 5.5 0 1 1 11.9 4.1M13.5 2v3h-3"/></svg>';
  const X = '<svg viewBox="0 0 16 16" fill="none" stroke="currentColor" stroke-width="1.6" aria-hidden="true"><path d="m4 4 8 8M12 4l-8 8"/></svg>';

  async function poll() {
    clearTimeout(timer);
    try { st = await fetch("/api/refresh").then(r => r.json()); } catch (_) { st = null; }
    if (st && st.state === "running") timer = setTimeout(poll, 1000);
    else if (st && st.state === "done" && !st.dry_run && st.finished !== seenFinish) { seenFinish = st.finished; if (A) await A.reload(); }
    paint();
  }
  async function start(dry) {
    const r = await fetch("/api/refresh" + (dry ? "?dry_run=1" : ""), { method: "POST" });
    st = await r.json().catch(() => null);
    paint(); poll();
  }
  function paint() { if (open && A) { const c = document.getElementById("refresh"); if (c) c.outerHTML = html(); else A.render(); } }

  const n = (k, t) => (t && t[k]) || 0;
  function planHTML(p) {
    if (!p) return "";
    const t = p.totals, jobs = p.jobs.filter(j => j.state === "new" || j.state === "changed" || j.state === "missing");
    const head = `<div class="rf-tot"><span><b>${n("drawings_new", t)}</b> new</span><span><b>${n("drawings_changed", t)}</b> changed</span><span><b>${n("drawings_removed", t)}</b> removed</span><span class="muted">${n("drawings_same", t)} unchanged</span></div>
      <div class="muted rf-sub">${n("jobs_new", t)} new jobs · ${n("jobs_changed", t)} changed · ${n("jobs_same", t)} unchanged${n("jobs_excluded", t) ? ` · ${n("jobs_excluded", t)} left out` : ""}</div>`;
    if (!jobs.length) return head + '<p class="rf-p">Everything is up to date.</p>';
    return head + jobs.map(j => `<div class="rf-job"><div class="rf-jn"><span class="rf-st ${j.state}">${j.state}</span><b class="ell" title="${esc(j.name)}">${esc(j.name)}</b>${j.in_progress ? '<span class="rf-ip">in progress</span>' : ""}</div>
      ${j.drawings.filter(r => r.state !== "same").map(r => `<div class="rf-dr"><span class="rf-st ${r.state}">${r.state}</span><span class="ell" title="${esc(r.file)}">${esc(r.file.replace(/\.vsdx$/i, ""))}</span><span class="rf-dt mono" title="source saved${r.local_saved ? " · local copy " + esc(r.local_saved) : ""}">${esc(r.source_saved || r.local_saved)}</span></div>`).join("")}
      ${j.subs_changed ? '<div class="rf-dr muted">issued submittals changed</div>' : ""}</div>`).join("");
  }
  function summaryHTML(s) {
    if (!s || s.dry_run) return "";
    const L = (k, lab) => (s[k] && s[k].length ? `<div class="rf-row"><span>${lab}</span><b>${s[k].length}</b></div>` : "");
    const pages = (s.rendered || []).reduce((a, r) => a + r.pages, 0);
    return `<div class="rf-sum">${L("jobs_new", "New jobs")}${L("jobs_changed", "Changed jobs")}${L("drawings_copied", "Drawings copied")}
      ${s.rendered && s.rendered.length ? `<div class="rf-row"><span>Re-rendered</span><b>${s.rendered.length} drawings · ${pages} pages</b></div>` : ""}
      ${L("drawings_removed", "Drawings removed")}${L("render_failed", "Render failed")}${L("not_rendered", "Nothing to render")}
      ${s.seconds ? `<div class="rf-row"><span>Took</span><b>${s.seconds < 90 ? s.seconds + " s" : Math.round(s.seconds / 60) + " min"}</b></div>` : ""}
      ${(s.render_failed || []).map(x => `<div class="rf-dr rf-bad ell" title="${esc(x)}">${esc(x)}</div>`).join("")}</div>`;
  }
  function html() {
    const s = st || { state: "idle" }, run = s.state === "running", p = s.plan, t = p && p.totals;
    const todo = t ? n("drawings_new", t) + n("drawings_changed", t) + n("drawings_removed", t) + (p.jobs || []).filter(j => j.subs_changed && j.state === "changed").length : 0;
    const step = s.step || {}, pct = step.n ? Math.round(100 * (step.i || 0) / step.n) : null;
    const status = run ? `<div class="rf-prog"><div class="rf-pl"><b>${esc(STEPS[step.step] || step.step || "")}</b>${step.n ? `<span class="mono">${step.i || 0} / ${step.n}</span>` : ""}</div>
        <div class="rf-bar${pct == null ? " ind" : ""}"><i style="width:${pct ?? 30}%"></i></div><div class="rf-msg mono ell" title="${esc(step.msg || "")}">${esc(step.msg || "")}</div></div>`
      : s.state === "error" ? `<p class="rf-p rf-bad">${esc(s.error || "Refresh failed")}</p>`
      : s.state === "done" && !s.dry_run ? `<p class="rf-p">Updated ${esc((s.finished || "").replace("T", " "))}. The job list is reloaded.</p>` : "";
    const buttons = run ? "" : `<div class="rf-btns"><button type="button" class="rf-b" data-act="rf-check">${p ? "Check again" : "Check for changes"}</button>
        ${p && s.dry_run && todo ? `<button type="button" class="rf-b pri" data-act="rf-run">Update ${todo} drawing${todo === 1 ? "" : "s"}</button>` : ""}</div>`;
    return `<div class="cell rf scroll grow" id="refresh" role="region" aria-label="Refresh">
      <div class="ch rf-ch"><span class="lab" style="flex:1">Refresh</span><button class="ico" type="button" data-act="refresh" aria-label="Close" title="Close">${X}</button></div>
      <div class="rf-body"><p class="rf-p muted">Compares the source drawings' dates with the local copies. Only new and changed drawings are copied, rendered and re-indexed; the source folders are only read.</p>
      ${buttons}${status}${summaryHTML(s.summary)}${s.dry_run ? planHTML(p) : ""}
      ${s.state === "error" && s.log && s.log.length ? `<pre class="rf-log mono">${esc(s.log.slice(-12).join("\n"))}</pre>` : ""}</div></div>`;
  }

  document.addEventListener("click", e => {
    const b = e.target.closest("[data-act^=rf-]"); if (!b) return;
    if (b.dataset.act === "rf-check") start(true);
    else if (b.dataset.act === "rf-run") start(false);
  });

  window.Refresh = {
    init(ctx) { A = ctx; },
    button: () => `<button class="ico rf-open" type="button" data-act="refresh" aria-pressed="${open}" aria-label="Refresh: check for changed drawings" title="Refresh: check for changed drawings">${ICON}</button>`,
    cell: () => (open ? html() : null),
    toggle() { open = !open; if (open) poll(); if (A) A.render(); },
    isOpen: () => open,
  };
})();
