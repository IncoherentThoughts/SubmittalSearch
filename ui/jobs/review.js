/* Synonym review (#5, DESIGN.md › Synonym sources and review): one card at a time in the right-hand Bento cell.
 * A card is an acronym and a proposed meaning (or no guess). Approve it, type what it actually means, or say
 * "I don't know"; Skip and Back move without deciding. Every answer is saved at once (PUT /api/synonyms) and the
 * search picks it up on its next query. Opens from the Guide's Synonyms section (data-act="review").
 *
 * Keys while open (not while typing): A approve, D don't know, S skip, ← back, T type the meaning, Esc close.
 * In the meaning box: Enter saves it, Esc leaves the box.
 *
 * Hooks app.js calls (one line each):
 *   Review.init({render, esc})   app context
 *   Review.cell()                the card for the aside while open, else null
 *   Review.toggle()              open / close
 *   Review.isOpen()
 *   Review.key(e)                keydown outside inputs: true = handled
 */
(function () {
  "use strict";
  let A = null, open = false, Q = [], i = 0, counts = null, err = "", busy = false, loaded = false;
  const esc = s => (A ? A.esc(s) : String(s ?? ""));
  const X = '<svg viewBox="0 0 16 16" fill="none" stroke="currentColor" stroke-width="1.6" aria-hidden="true"><path d="m4 4 8 8M12 4l-8 8"/></svg>';
  const KIND = { paren: "written out in brackets", tag: "tag and name together", nearby: "label beside it on a sheet",
    schedule: "schedule / BOM row", aligned: "same label written both ways", "shape data": "SystemDraw shape data",
    parts: "parts catalog", doc: "estimate / spec" };

  async function load() {
    err = "";
    try {
      const r = await fetch("/api/synonyms").then(r => r.json());
      Q = r.cards || []; counts = r.counts || null; i = 0;
    } catch (e) { err = "Could not load the review list."; Q = []; }
    loaded = true;
    paint();
  }
  function paint() { if (open && A) { const c = document.getElementById("review"); if (c) c.outerHTML = html(); else A.render(); } }

  async function decide(action, meaning) {
    const c = Q[i];
    if (!c || busy) return;
    busy = true; err = "";
    try {
      const r = await fetch("/api/synonyms", { method: "PUT", headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ id: c.id, action, meaning: meaning || "" }) });
      const j = await r.json().catch(() => ({}));
      if (!r.ok || !j.ok) { err = j.error || "Not saved."; busy = false; paint(); return; }
      const was = c.status;
      Object.assign(c, j.card);
      if (counts) {
        if (was && counts[was] != null) counts[was]--;
        if (counts[c.status] != null) counts[c.status]++;
      }
      busy = false;
      move(1);
    } catch (e) { err = "Not saved."; busy = false; paint(); }
  }
  function move(d) { i = Math.max(0, Math.min(Q.length, i + d)); paint(); }

  function said(c) {
    if (c.status === "approved") return c.meaning ? `You said: <b>${esc(c.meaning)}</b>` : "You approved this.";
    if (c.status === "unknown") return "You said you don't know.";
    return "";
  }

  function cardHTML(c) {
    const ex = (c.examples || []).slice(0, 2).map(e => `<div class="rv-ex"><span class="rv-q">${esc(e.text)}</span><span class="rv-w ell" title="${esc(e.where)}">${esc(e.where)}</span></div>`).join("");
    const from = (c.kinds || []).map(k => KIND[k] || k).join(" · ");
    return `<div class="rv-card">
      <div class="rv-acr mono">${esc(c.acr)}</div>
      <div class="rv-seen">on sheets in <b>${c.seen}</b> job${c.seen === 1 ? "" : "s"}</div>
      ${c.guess ? `<div class="rv-means"><span class="lab">Means</span><span class="rv-g">${esc(c.guess)}</span></div>
        <div class="rv-from">${esc(from)}${c.n ? ` · seen ${c.n}×` : ""}</div>${ex}`
        : `<div class="rv-means"><span class="lab">Means</span><span class="rv-g muted">no guess</span></div>`}
      ${said(c) ? `<div class="rv-said">${said(c)}</div>` : ""}
      <div class="rv-btns">
        ${c.guess ? `<button class="rv-b pri" type="button" data-rv="approve" ${busy ? "disabled" : ""}>Approve <kbd>A</kbd></button>` : ""}
        <button class="rv-b" type="button" data-rv="unknown" ${busy ? "disabled" : ""}>I don't know <kbd>D</kbd></button>
      </div>
      <form class="rv-form" data-rv-form>
        <input id="rv-m" type="text" autocomplete="off" spellcheck="false" maxlength="80" placeholder="${c.guess ? "No, it means…" : "It means…"}" aria-label="Type what ${esc(c.acr)} means">
        <button class="rv-b" type="submit" ${busy ? "disabled" : ""}>Save</button>
      </form>
      ${err ? `<div class="rv-err">${esc(err)}</div>` : ""}
      <div class="rv-nav">
        <button class="rv-b" type="button" data-rv="back" ${i ? "" : "disabled"}>← Back</button>
        <button class="rv-b" type="button" data-rv="skip">Skip <kbd>S</kbd></button>
      </div></div>`;
  }

  function doneHTML() {
    const left = Q.filter(c => c.status === "pending").length, unk = Q.filter(c => c.status === "unknown").length;
    return `<div class="rv-card rv-done"><p>${Q.length ? "End of the list." : "Nothing to review."}</p>
      ${left ? `<p class="muted">${left} skipped card${left === 1 ? "" : "s"} still waiting.</p>` : ""}
      ${unk ? `<p class="muted">${unk} in the “don't know” pile.</p>` : ""}
      <div class="rv-nav">${i ? '<button class="rv-b" type="button" data-rv="back">← Back</button>' : ""}
      ${left || unk ? '<button class="rv-b pri" type="button" data-rv="again">Go round again</button>' : ""}</div></div>`;
  }

  function html() {
    const c = Q[i];
    const tally = counts ? `<span class="mono rv-n">${Math.min(i + 1, Q.length)} / ${Q.length} · ${counts.approved} approved</span>` : "";
    return `<div class="cell rv scroll grow" id="review" role="region" aria-label="Synonym review">
      <div class="ch rv-ch"><span class="lab" style="flex:1">Synonyms</span>${tally}<button class="ico" type="button" data-act="review" aria-label="Close (Esc)" title="Close (Esc)">${X}</button></div>
      <div class="rv-body">${!loaded ? '<p class="muted">Loading…</p>' : c ? cardHTML(c) : doneHTML()}</div></div>`;
  }

  document.addEventListener("click", e => {
    const b = e.target.closest("[data-rv]");
    if (!b || !open) return;
    const a = b.dataset.rv;
    if (a === "approve" || a === "unknown") decide(a);
    else if (a === "skip") move(1);
    else if (a === "back") move(-1);
    else if (a === "again") load();
  });
  document.addEventListener("submit", e => {
    if (!e.target.matches("[data-rv-form]")) return;
    e.preventDefault();
    const v = (e.target.querySelector("#rv-m").value || "").trim();
    if (v) decide("meaning", v);
  });
  document.addEventListener("keydown", e => {
    if (open && e.target.id === "rv-m" && e.key === "Escape") { e.preventDefault(); e.stopPropagation(); e.target.blur(); }
  }, true);

  function key(e) {
    if (!open) return false;
    const c = Q[i];
    if (e.key === "Escape") { e.preventDefault(); toggle(); return true; }
    if (e.key === "ArrowLeft") { e.preventDefault(); move(-1); return true; }
    if (e.key === "s" || e.key === "S") { e.preventDefault(); move(1); return true; }
    if (!c) return false;
    if ((e.key === "a" || e.key === "A") && c.guess) { e.preventDefault(); decide("approve"); return true; }
    if (e.key === "d" || e.key === "D") { e.preventDefault(); decide("unknown"); return true; }
    if (e.key === "t" || e.key === "T") { e.preventDefault(); const m = document.getElementById("rv-m"); if (m) m.focus(); return true; }
    return false;
  }

  function toggle() {
    open = !open;
    if (open) { loaded = false; load(); }
    if (A) A.render();
  }

  window.Review = { init(ctx) { A = ctx; }, cell: () => (open ? html() : null), toggle, isOpen: () => open, key };
})();
