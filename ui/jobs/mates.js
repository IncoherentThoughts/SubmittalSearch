/* Jump to mate (DESIGN.md › Jump to mate, issue #4), on top of a SheetView.
 *
 *   Mates.attach(view, {state() -> {id, key}, open(key), label(key) -> sheet label | null})
 *   Mates.sheet(id, key)   call after each sheet load (the app's showSheet); idempotent for the same sheet
 *
 * Click a cable end (Cable / Cable Dup) → it is highlighted in the Mate colour and the mate bar shows
 * "→ mate: sheet X". Click that, or press M: the mate's sheet loads (or, same sheet, the view moves), zooms to the
 * mate and flashes it. Back (Alt+← or the bar's button) returns to the cable, at the same pan / zoom.
 * Data: /api/mates/<job id> (submittals/matesapi.py). A cable without a `mate` there is "mate unknown" + its stored grid hint;
 * nothing is guessed. Drawing goes to the overlay layers "mate" and "mateflash" only.
 */
(function () {
  "use strict";
  const esc = s => String(s ?? "").replace(/[&<>"']/g, c => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
  const grid = g => String(g || "").replace(/\s*,\s*/g, ", ");
  const mateColor = () => getComputedStyle(document.documentElement).getPropertyValue("--mate").trim() || "#3e778e";

  let V = null, C = null, bar = null;
  const DATA = {};          // job id -> {sheets} | promise | null (no mates file)
  let cur = { id: null, key: null, svg: null };
  let sel = null;           // {sid, rec} the selected cable on this sheet
  let note = "";            // "mate not found on this sheet" after a jump whose target vanished
  let pending = null;       // what to do once a sheet loads: {key, sid, flash} or {key, sid, view}
  const back = [];          // [{id, key, sid, view}]

  function data(id) {
    if (!(id in DATA)) DATA[id] = fetch(`/api/mates/${id}`).then(r => (r.ok ? r.json() : null), () => null).then(d => (DATA[id] = d));
    return Promise.resolve(DATA[id]);
  }
  const recs = () => { const d = DATA[cur.id]; return d && !(d instanceof Promise) ? (d.sheets || {})[cur.key] || {} : {}; };

  /* ---- highlight ---- */
  function unpaint() { if (V) V.clear("mate"); }
  function paint(sid) {   // an outline around the cable only: its own linework and bubble keep their look
    const b = V.shapeBox(sid);
    if (b) V.boxes([{ b, color: mateColor(), pad: 4, cls: "mate-sel" }], "mate");
    return b;
  }
  function flash(b) {
    V.boxes([{ b, color: mateColor(), pad: 6, cls: "mate-flash" }], "mateflash");
    clearTimeout(flash.t); flash.t = setTimeout(() => V && V.clear("mateflash"), 2600);
  }

  /* ---- selection and jumps ---- */
  function select(sid) {
    unpaint(); note = "";
    const rec = sid != null ? recs()[sid] : null;
    sel = rec ? { sid, rec } : null;
    const b = sel ? paint(sid) : null;
    paintBar();
    return b;
  }
  function jump() {
    if (!sel || !sel.rec.mate) return;
    const t = sel.rec.mate;
    back.push({ id: cur.id, key: cur.key, sid: sel.sid, view: V.view() });
    if (t.sheet === cur.key) arrive(t.shape);
    else { pending = { key: t.sheet, sid: t.shape, flash: true }; C.open(t.sheet); }
  }
  function arrive(sid) {   // on the mate's sheet: zoom to it, flash it, select it (its own bar points back)
    const b = select(sid);
    if (!b) { unpaint(); sel = null; note = "Mate not found on this sheet (rendered before the drawing changed?)"; paintBar(); return; }
    V.zoomTo(b, 0.3); flash(b);
  }
  function goBack() {
    const e = back.pop(); if (!e) return;
    if (e.id !== cur.id) { back.length = 0; paintBar(); return; }
    if (e.key === cur.key) { V.setView(e.view, true); select(e.sid); }
    else { pending = { key: e.key, sid: e.sid, view: e.view }; C.open(e.key); }
  }

  /* ---- the mate bar (inside the stage, so it stays in fullscreen too) ---- */
  function paintBar() {
    if (!bar) return;
    const r = sel && sel.rec, parts = [];
    if (r) {
      parts.push(`<span class="mb-tag" title="${esc(r.cls || "Cable")}">${esc(r.tag || r.cls || "Cable")}</span>`);
      if (r.mate) {
        const lab = C.label(r.mate.sheet) || "?", same = r.mate.sheet === cur.key;
        parts.push(`<button type="button" class="mb-go" data-mate="go" title="Go to the mate (M)">→ mate: sheet ${esc(lab)}${same ? ' <i>this sheet</i>' : ""} <span class="mb-k">M</span></button>`);
      } else {
        const h = [r.mate_grid && `grid ${grid(r.mate_grid)}`, r.mate_device, r.mate_terminal && `term ${r.mate_terminal}`].filter(Boolean);
        parts.push(`<span class="mb-unk">mate unknown</span>${h.length ? `<span class="mb-hint">${h.map(esc).join(" · ")}</span>` : ""}`);
      }
    } else if (note) parts.push(`<span class="mb-unk">${esc(note)}</span>`);
    if (back.length) parts.unshift(`<button type="button" class="mb-back" data-mate="back" title="Back (Alt+←)">← Back</button>`);
    if (r || note) parts.push(`<button type="button" class="mb-x" data-mate="clear" title="Clear" aria-label="Clear">×</button>`);
    bar.innerHTML = parts.join("");
    bar.hidden = !parts.length;
  }

  /* ---- hooks ---- */
  function cableOf(el, R) {   // the cable (top-level shape in R) an element belongs to, or null
    for (let g = el; g && V.svg && V.svg.contains(g); g = g.parentNode) {
      const s = g.getAttribute && g.getAttribute("data-s");
      if (s != null && R[s]) return s;
    }
    return null;
  }
  // Cable linework is hairline-thin, so a click on blank paper takes a cable whose own drawing (wires, labels) is
  // within a few screen pixels. Only its drawn parts count, never its bounding box: a click on any other shape, or
  // on paper that is merely inside a cable's box, never picks the cable.
  function near(e, R) {
    if (!e) return null;
    for (const r of [2, 4, 6]) for (let a = 0; a < 12; a++) {
      const t = a * Math.PI / 6, sid = cableOf(document.elementFromPoint(e.clientX + r * Math.cos(t), e.clientY + r * Math.sin(t)), R);
      if (sid != null) return sid;
    }
    return null;
  }
  function onClick(hit, e) {
    if (!cur.key) return;
    const R = recs();
    // the cable is the top-level shape; a click may land on a sub-shape. A click on another shape is that shape's.
    let sid = hit && hit.el ? cableOf(hit.el, R) : null;
    if (sid == null && !hit) sid = near(e, R);
    if (sid != null || sel || note) select(sid);
  }
  function attach(view, ctx) {
    V = view; C = ctx;
    bar = document.createElement("div");
    bar.className = "mate-bar"; bar.hidden = true;
    bar.addEventListener("pointerdown", e => e.stopPropagation());   // keep the stage's pan from capturing bar clicks
    bar.addEventListener("dblclick", e => e.stopPropagation());
    bar.addEventListener("click", e => {
      const b = e.target.closest("[data-mate]"); if (!b) return;
      ({ go: jump, back: goBack, clear: () => select(null) })[b.dataset.mate]();
    });
    (V.dock || V.el).append(bar);   // the stage's bottom-left dock (the selection bar stacks above it)
    const prev = V.opts.onShapeClick;
    V.opts.onShapeClick = (hit, e) => { if (prev) prev(hit, e); onClick(hit, e); };
    document.addEventListener("keydown", e => {
      if (!V.el.isConnected || !cur.key || /^(INPUT|TEXTAREA|SELECT)$/.test(e.target.tagName)) return;
      if (e.altKey && !e.ctrlKey && !e.metaKey && e.key === "ArrowLeft" && back.length) { e.preventDefault(); goBack(); }
      else if (!e.altKey && !e.ctrlKey && !e.metaKey && (e.key === "m" || e.key === "M") && sel && sel.rec.mate) { e.preventDefault(); jump(); }
    });
  }
  async function sheet(id, key) {
    if (!V) return;
    if (id === cur.id && key === cur.key && V.svg === cur.svg) return;   // a re-render of the same sheet
    if (id !== cur.id) back.length = 0;
    sel = null; note = "";
    cur = { id, key, svg: V.svg };
    await data(id);
    if (cur.key !== key || cur.svg !== V.svg) return;
    const p = pending; pending = null;
    if (p && p.key === key) {
      if (p.flash) { arrive(p.sid); return; }
      V.setView(p.view); select(p.sid); return;
    }
    paintBar();
  }

  window.Mates = { attach, sheet };
})();
