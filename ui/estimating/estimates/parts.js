/* Catalog links in the estimate viewer (#104, DESIGN.md › Estimating › Catalog links, E7 E24 E25). Load it before
 * viewer.js, which calls it from its hooks:
 *   EstParts.init({ paint })      paint(): redraw the viewer's <main> (after links arrive, a pick, the picker's state)
 *   EstParts.device(name, mark)   a device name: linked (a catalog part number, or picked for the name), used as typed, or
 *                                 plain. mark(s) is the viewer's find highlight.
 *   EstParts.notes(text, mark)    notes with the catalog part numbers inside them linked to the Parts tab
 *   EstParts.cell(name, row, eid) the cells under the ROW card for that device: the part card (as on the Parts tab:
 *                                 header-colour cell, the standard-part cell in the mate colour), Pick part, or the picker
 *   EstParts.painted()            after a paint: the picker's box keeps the focus
 * Which names and notes link is the server's (estimating/catalog.py): every name and note the viewer draws is asked for
 * once, in batches (POST /api/estimating/parts/links); the answers are kept by name, so a name picked once links in every
 * estimate. The picker searches the Parts tab's index (GET /api/estimating/parts/search: standard parts first) and saves
 * picks in the shared name -> part map (PUT /api/estimating/aliases). Open in Parts is the Parts tab's deep link
 * /#parts/<part number>.
 * Picker keys (its box): ↑ ↓ choose, Enter picks, Esc closes. */
window.EstParts = (() => {
  "use strict";
  const { $, $$, esc, cp } = Shell;
  const API = "/api/estimating/";
  const NAMES = new Map(), NOTES = new Map(), PARTS = new Map();   // name -> link | null; text -> spans; key -> card
  const want = { names: new Set(), notes: new Set() };
  let A = { paint() {} }, busy = false, timer = 0;
  let PK = null, ERR = "";        // the open picker: {name, rid, eid, pt, q, res, sel, ask, err, focus}
  let sT = 0, sCtl = null;

  /* ---------------- links: asked for in batches, kept by name ---------------- */
  function ask(kind, s) { want[kind].add(s); if (!timer && !busy) timer = setTimeout(flush, 0); }
  async function flush() {
    timer = 0;
    const names = [...want.names], notes = [...want.notes];
    want.names.clear(); want.notes.clear();
    if (!names.length && !notes.length) return;
    busy = true;
    try {
      const r = await fetch(API + "parts/links", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ names, notes }) });
      const out = await r.json();
      if (!r.ok) throw new Error(out.message || `HTTP ${r.status}`);
      for (const [k, v] of Object.entries(out.parts)) PARTS.set(k, v);
      for (const n of names) NAMES.set(n, out.names[n] || null);
      for (const t of notes) NOTES.set(t, out.notes[t] || []);
    } catch (_) {                                     // no links this time: the names show plain, not asked again
      for (const n of names) NAMES.set(n, null);
      for (const t of notes) NOTES.set(t, []);
    }
    busy = false;
    if (want.names.size || want.notes.size) timer = setTimeout(flush, 0);
    A.paint();
  }
  function link(name) {
    if (!NAMES.has(name)) { ask("names", name); return undefined; }
    return NAMES.get(name);
  }
  // a pick changes what names link to: ask again for every name and note on screen
  function forget() { NAMES.clear(); NOTES.clear(); PARTS.clear(); }

  /* ---------------- device names and notes in the table and the ROW card ---------------- */
  const tip = c => [c.PartNumber, c.Manufacturer, c.Description].filter(Boolean).join(" · ");
  function device(name, mark) {
    const l = name ? link(name) : null, c = l && l.part && PARTS.get(l.part);
    if (c) return `<span class="dv lk" title="${esc((l.how === "alias" ? "Picked: " : "Catalog part: ") + tip(c))}">${mark(name)}</span>`;
    if (l && l.how === "typed") return `<span class="dv tp" title="Used as typed: not a catalog part">${mark(name)}</span>`;
    return `<span class="dv">${mark(name)}</span>`;
  }
  const partHref = pn => `/#parts/${encodeURIComponent(pn)}`;
  function notes(text, mark) {
    text = text == null ? "" : String(text);
    if (!text) return "";
    if (!NOTES.has(text)) { ask("notes", text); return mark(text); }
    let out = "", i = 0;
    for (const [a, b, k] of NOTES.get(text)) {
      const c = PARTS.get(k); if (!c) continue;
      out += mark(text.slice(i, a)) + `<a class="pl" href="${partHref(c.PartNumber)}" title="${esc("Open in Parts: " + tip(c))}">${mark(text.slice(a, b))}</a>`;
      i = b;
    }
    return out + mark(text.slice(i));
  }

  /* ---------------- the part card (laid out as on the Parts tab), Pick part, the picker ---------------- */
  const stdTag = c => (c.standard ? `<span class="ptag std" title="On the company standard parts list">${c.standard.Preferred ? "PREFERRED" : "STANDARD"}</span>` : "")
    + (c.nosd ? `<span class="ptag" title="On the standard list, not in the SystemDraw parts export">NOT IN SD</span>` : "");
  const btn = (act, label, cls = "", extra = "") => `<button type="button" class="btn ${cls}" data-pk="${act}" ${extra}>${label}</button>`;
  function cutsheet(c) {
    const s = c.Cutsheet; if (!s) return "";
    return `<dt>Cutsheet</dt><dd>${/^https?:\/\//i.test(s) ? `<a href="${esc(s)}" target="_blank" rel="noopener noreferrer">Open cutsheet</a>` : cp(s)}</dd>`;
  }
  function stdCell(c) {
    const r = c.standard, row = (k, v) => (v ? `<dt>${k}</dt><dd>${esc(v)}</dd>` : "");
    return `<div class="cell pad pkstd"><div class="lab">${r.Preferred ? "Standard part · preferred" : "Standard part"}</div><dl class="kv">
      ${row("Section", [r.Category, r.Subcategory].filter(Boolean).join(" › "))}${row("Distributor", r.Distributor)}${row("Range", r.Range)}${row("Signal", r.Signal)}${row("Notes", r.Notes)}
      ${r.Link && /^https?:/i.test(r.Link) ? `<dt>Link</dt><dd><a href="${esc(r.Link)}" target="_blank" rel="noopener noreferrer">Product page</a></dd>` : ""}</dl></div>`;
  }
  const cardAttrs = (name, row, eid) => `id="partcard" data-name="${esc(name)}" data-rid="${esc(row.id)}" data-eid="${esc(eid || "")}" data-pt="${row.pt ? 1 : ""}"`;
  const errP = () => (ERR ? `<p class="pkerr" role="alert">${esc(ERR)}</p>` : "");
  function card(name, row, eid, l, c) {
    const how = l.how === "alias" ? `Picked for “${esc(name)}”` : "Catalog part number";
    return `<div class="cell hd pad pkcard" ${cardAttrs(name, row, eid)}><div class="lab">Part · ${how}</div>
      <h2 class="dname pkpn">${esc(c.PartNumber)}${stdTag(c)}</h2>
      ${c.Description ? `<p class="pkdesc">${esc(c.Description)}</p>` : ""}<dl class="kv">
      <dt>Part no.</dt><dd>${cp(c.PartNumber)}</dd>
      ${c.Manufacturer ? `<dt>Maker</dt><dd>${esc(c.Manufacturer)}</dd>` : ""}
      ${c.Category ? `<dt>Category</dt><dd>${esc(c.Category)}</dd>` : ""}${cutsheet(c)}</dl>
      ${c.dups > 1 ? `<p class="pknote">${c.dups} catalog records share this part number.</p>` : ""}${errP()}
      <div class="acts"><a class="btn primary" href="${partHref(c.PartNumber)}" title="The Submittals Parts tab at this part">Open in Parts</a>${btn("open", "Change")}${l.how === "alias" ? btn("clear", "Clear pick", "ghost", `title="Forget the part picked for “${esc(name)}” (every estimate)"`) : ""}</div></div>
      ${c.standard ? stdCell(c) : ""}`;
  }
  function none(name, row, eid, l) {
    const msg = l && l.how === "typed" ? `Used as typed: not a catalog part.`
      : l && l.missing ? `The part picked for this name, ${esc(l.missing)}, is no longer in the catalog.`
      : `“${esc(name)}” is not a catalog part number.`;
    return `<div class="cell pad pkcard" ${cardAttrs(name, row, eid)}><div class="lab">Part</div><p class="pkmsg">${msg}</p>${errP()}
      <div class="acts">${btn("open", "Pick part", "primary")}${l && (l.how === "typed" || l.missing) ? btn("clear", "Clear", "ghost", `title="Forget what was set for “${esc(name)}” (every estimate)"`) : ""}</div></div>`;
  }
  function hitsHTML() {
    if (!PK.q.trim()) return `<p class="muted sm">Type a part number, maker or words.</p>`;
    if (!PK.res || PK.res.q !== PK.q.trim()) return `<p class="muted sm">Searching…</p>`;
    if (PK.res.error) return `<p class="pkerr">${esc(PK.res.error)}</p>`;
    if (!PK.res.hits.length) return `<p class="muted sm">No parts match. Try fewer words, a maker or part of the number, or use it as typed.</p>`;
    return `<div role="listbox" aria-label="Parts">${PK.res.hits.map((c, i) => `<button type="button" class="pkhit${c.standard ? " std" : ""}" role="option" data-pk="hit" data-i="${i}" aria-selected="${i === PK.sel}">
        <span class="pn">${esc(c.PartNumber)}${stdTag(c)}</span><span class="mk">${esc(c.Manufacturer)}</span><span class="ds">${esc(c.Description)}${c.Category ? ` · ${esc(c.Category)}` : ""}</span></button>`).join("")}</div>
      ${PK.res.total > PK.res.hits.length ? `<p class="muted sm">First ${PK.res.hits.length} of ${PK.res.total}: type more to narrow.</p>` : ""}`;
  }
  function pickerHTML() {
    const a = PK.ask;
    const what = a && (a.typed ? "as typed" : esc(a.card.PartNumber));
    return `<div class="cell pad pk" id="picker" role="dialog" aria-label="Pick part"><div class="ch pkch"><span class="lab" style="flex:1">Pick part · ${esc(PK.name)}</span><button class="ico" type="button" data-pk="close" aria-label="Close (Esc)" title="Close (Esc)">${Shell.svgI("x")}</button></div>
      ${a ? `<div class="pkask" role="alert"><p>Use ${what} for:</p><div class="acts">${btn("ask-name", `Every “${esc(PK.name)}”`, "primary", 'title="Update the name map: every estimate that uses this name"')}${btn("ask-row", "This row only", "", 'title="Swap this row’s device (an override)"')}${btn("ask-no", "Cancel", "ghost")}</div></div>` : ""}
      <input type="search" id="pkq" class="fld" autocomplete="off" spellcheck="false" aria-label="Search the parts catalog" placeholder="Search part number, maker or words" value="${esc(PK.q)}">
      <div class="pklist scroll" id="pklist">${hitsHTML()}</div>
      ${PK.err ? `<p class="pkerr" role="alert">${esc(PK.err)}</p>` : ""}
      <div class="acts">${btn("typed", "Use as typed", "", 'title="Not in the catalog: keep the name as written"')}${btn("close", "Cancel", "ghost")}</div></div>`;
  }
  function cell(name, row, eid) {
    if (PK && (PK.rid !== (row && row.id) || PK.name !== name)) PK = null;   // another row: the picker closes
    if (!name) return "";
    if (PK) return pickerHTML();
    const l = link(name);
    if (l === undefined) return "";
    const c = l && l.part && PARTS.get(l.part);
    return c ? card(name, row, eid, l, c) : none(name, row, eid, l);
  }

  /* ---------------- the picker ---------------- */
  function open(name, rid, eid, pt) {
    PK = { name, rid, eid, pt, q: name, res: null, sel: 0, ask: null, err: "", focus: true };
    search(); A.paint();
  }
  function search() {
    const q = PK.q.trim(); clearTimeout(sT);
    if (!q) { PK.res = null; return paintList(); }
    sT = setTimeout(async () => {
      if (sCtl) sCtl.abort(); sCtl = new AbortController();
      const P = PK;
      try {
        const r = await fetch(API + "parts/search?q=" + encodeURIComponent(q), { signal: sCtl.signal });
        const out = await r.json();
        P.res = r.ok ? out : { q, error: out.message || `HTTP ${r.status}` };
      } catch (e) { if (e.name === "AbortError") return; P.res = { q, error: "Parts search failed." }; }
      P.sel = 0;
      if (PK === P) paintList();
    }, 140);
  }
  // only the list redraws while typing (the box keeps its focus and caret)
  function paintList() { const el = $("#pklist"); if (el) el.innerHTML = hitsHTML(); else A.paint(); }
  function moveSel(d) {
    const n = PK.res && PK.res.hits ? PK.res.hits.length : 0; if (!n) return;
    PK.sel = (PK.sel + d + n) % n;
    $$(".pkhit").forEach((b, i) => b.setAttribute("aria-selected", i === PK.sel));
    const on = $(`.pkhit[data-i="${PK.sel}"]`); if (on) on.scrollIntoView({ block: "nearest" });
  }
  // a part (or "as typed") was chosen: for the name (the map, every estimate) or for this row (an override, #102);
  // it asks which when both fit. A name that is itself a catalog part number can only be swapped on its row.
  function choose(choice) {
    const l = NAMES.get(PK.name), nameFits = !(l && l.how === "exact"), rowFits = canSwapRow();
    if (nameFits && rowFits) { PK.ask = choice; return A.paint(); }
    if (nameFits) return pickName(choice);
    if (rowFits) return swapRow(choice);
    PK.err = "This name is itself a catalog part number. Swapping one row's device needs overrides, which are not built yet.";
    A.paint();
  }
  async function pickName(choice) {
    const body = choice.typed ? { name: PK.name, typed: true } : { name: PK.name, part: { id: choice.card.ID, number: choice.card.PartNumber } };
    await putAlias(body);
  }
  async function putAlias(body) {
    try {
      const r = await fetch(API + "aliases", { method: "PUT", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) });
      const out = await r.json().catch(() => ({}));
      if (!r.ok) throw new Error(out.message || `Error ${r.status}`);
      PK = null; ERR = ""; forget();
    } catch (e) { if (PK) PK.err = `Not saved: ${e.message || e}`; else ERR = `Not saved: ${e.message || e}`; }
    A.paint();
  }
  // Swapping one row's device is an override (DESIGN.md › Catalog links: "swapping overrides that row only"), made through
  // #102's override model: Overrides.set(estimate id, row id, {field: value}), field `device` on a point and `name` on a
  // device-list row; the value is the part number, or the text in the picker's box for "Use as typed". Until #102 is on
  // main window.Overrides is undefined: canSwapRow() is false, so the picker never offers "This row only" and swapRow()
  // is never called. TODO(#102): check Overrides.set's signature once #102 lands.
  const canSwapRow = () => !!(window.Overrides && typeof window.Overrides.set === "function");
  async function swapRow(choice) {
    const P = PK; if (!P || !canSwapRow()) return;
    const value = choice.typed ? P.q.trim() || P.name : choice.card.PartNumber;
    try { await window.Overrides.set(P.eid, P.rid, { [P.pt ? "device" : "name"]: value }); if (PK === P) PK = null; }
    catch (e) { if (PK === P) PK.err = `Not saved: ${e.message || e}`; }
    A.paint();
  }

  /* ---------------- events: the picker's own (the viewer routes nothing here) ---------------- */
  document.addEventListener("click", e => {
    const t = e.target.closest("[data-pk]"); if (!t || !t.closest("main.est-view")) return;
    const act = t.dataset.pk;
    const pc = t.closest("#partcard");
    if (act === "open") { if (pc) { ERR = ""; open(pc.dataset.name, pc.dataset.rid, pc.dataset.eid, !!pc.dataset.pt); } return; }
    if (!PK && act !== "clear") return;
    if (act === "close" || act === "ask-no") { if (act === "ask-no") PK.ask = null; else PK = null; return A.paint(); }
    if (act === "hit") { const c = PK.res && PK.res.hits[+t.dataset.i]; if (c) { PK.sel = +t.dataset.i; choose({ card: c }); } return; }
    if (act === "typed") return choose({ typed: true });
    if (act === "ask-name") { const c = PK.ask; PK.ask = null; return pickName(c); }
    if (act === "ask-row") { const c = PK.ask; PK.ask = null; return swapRow(c); }
    if (act === "clear" && pc) putAlias({ name: pc.dataset.name, clear: true });
  });
  document.addEventListener("input", e => { if (e.target.id === "pkq" && PK) { PK.q = e.target.value; PK.ask = null; search(); } });
  document.addEventListener("keydown", e => {
    if (e.target.id !== "pkq" || !PK) return;
    if (e.key === "ArrowDown" || e.key === "ArrowUp") { e.preventDefault(); moveSel(e.key === "ArrowDown" ? 1 : -1); }
    else if (e.key === "Enter") { e.preventDefault(); const c = PK.res && PK.res.hits && PK.res.hits[PK.sel]; if (c) choose({ card: c }); }
    else if (e.key === "Escape") { e.preventDefault(); e.stopImmediatePropagation(); PK = null; A.paint(); }
  });
  // the box keeps the focus across the viewer's repaints while it has it
  document.addEventListener("focusin", e => { if (PK) PK.focus = e.target.id === "pkq"; });
  function painted() {
    const q = PK && PK.focus && $("#pkq");
    if (q && document.activeElement !== q) { q.focus({ preventScroll: true }); q.setSelectionRange(q.value.length, q.value.length); }
  }

  return { init(ctx) { A = ctx; }, device, notes, cell, painted };
})();
