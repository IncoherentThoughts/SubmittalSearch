/* Revisions and change orders in the estimate viewer (#103, DESIGN.md › Estimating › Several documents per job, Layout).
 * The viewer (viewer.js) calls these from its hooks; the differences come from the server (GET …/estimates/<id> › diff,
 * estimating/revisions.py), one per revision or change order, against the job's Base, and the viewer loads every
 * document of the job, so the Base sees each one's diff.
 *   Base         a row a revision changed or removed gets an `R1` chip (mate colour) opening it in the revision; a row
 *                a revision added is one "Added in R1" line at the end of its block; a block a revision changed (its
 *                units) or removed gets an R1 chip / pill; a change order on a Base block is one chip, `CO1 +3 pts`,
 *                opening that block in the change order. Equipment only in a revision or change order is one line
 *                each at the end (name, units, `Added in R1 +4 pts`, `New in CO1 +2 pts`).
 *   Revision     shown in full, its differences from Base marked: a changed value in the mate colour (Base's value on
 *                hover) and a `Base` chip opening the row in Base; New rows and blocks; rows and blocks Base has and
 *                it doesn't as lines at the end of their block / the document.
 *   Change order its blocks matched to a Base block (chip to it) or New equipment.
 *   Checklist    Base and its revisions share one (state.checks, overrides, comments, recheck are the chain's; the
 *                viewer keeps the loaded documents of a chain on the same objects). A row a revision changed after it
 *                was ticked shows "re-check: changed in R1" until it is ticked again. The ESTIMATE card says whose
 *                checklist it is and, on a revision, what its upload carried over and what didn't match.
 * Chips are buttons with the viewer's own jumps: data-doc (+ data-row) opens a document (at a row), data-go + data-b a
 * block of one. Hooks the viewer gives (Revisions.init): doc(id), job() (the home list's entry: {docs}). */
window.Revisions = (() => {
  "use strict";
  const { esc } = Shell;
  let V = null;

  const docs = () => (V.job() ? V.job().docs : []);
  const lab = id => { const s = docs().find(x => x.id === id); return s ? s.label : ""; };
  const kind = d => d.summary.type;
  // the loaded documents of one type compared with this Base: [{s: summary, x: loaded document}]
  const against = (d, type) => docs().filter(s => s.type === type).map(s => ({ s, x: V.doc(s.id) }))
    .filter(o => o.x && o.x.diff && o.x.diff.base === d.summary.id);
  const shown = v => (v === null || v === undefined || v === "" ? "blank" : String(v));
  const FIELD = { notes: "notes", device: "device", device_qty: "device qty", qty: "qty" };
  const what = (ch, isBlock) => Object.entries(ch).map(([k, [a, b]]) => `${k.startsWith("io.") ? k.slice(3) : isBlock && k === "qty" ? "units" : FIELD[k] || k} ${shown(a)} → ${shown(b)}`).join(", ");
  const pts = n => `${n < 0 ? "−" : "+"}${Math.abs(n)} ${Math.abs(n) === 1 ? "pt" : "pts"}`;
  const units = q => (q === null || q === undefined || q === "" ? "" : `${esc(q)} ${q === 1 ? "unit" : "units"}`);
  // a chip in the mate colour, like jump to mate: opens a row, else a block, else the document
  const jump = (docId, row, block) => (row ? `data-doc="${docId}" data-row="${esc(row)}"` : block ? `data-go="${docId}" data-b="${esc(block)}"` : `data-doc="${docId}"`);
  const chip = (text, title, docId, row, block, cls = "") => `<button type="button" class="rchip${cls}" ${jump(docId, row, block)} title="${esc(title)}">${esc(text)}</button>`;
  const pill = (text, title = "") => `<span class="rpill"${title ? ` title="${esc(title)}"` : ""}>${esc(text)}</span>`;
  const isAdded = (diff, bid) => diff.blocks.added.some(o => o.id === bid);

  /* ---------------- rows ---------------- */
  function recheck(d, r) {
    const rc = (d.state.recheck || {})[r.id]; if (!rc) return "";
    const L = lab(rc) || "a revision";
    return pill(`re-check: changed in ${L}`, `Ticked before ${L} changed it: tick it again once it is checked`);
  }
  // chips on a row (the viewer's marks() hook, after the overrides' marks)
  function marks(d, r) {
    let out = recheck(d, r);
    if (kind(d) === "base") for (const { s, x } of against(d, "revision")) {
      const ch = x.diff.rows.changed[r.id];
      if (ch) out += chip(s.label, `Changed in ${s.label}: ${what(ch)}. Open it there`, s.id, r.id);
      else if (x.diff.rows.removed[r.id]) out += chip(s.label, `Removed in ${s.label}. Open its block there`, s.id, null, r.b.id, " out");
    }
    if (kind(d) === "revision" && d.diff) {
      const ch = d.diff.rows.changed[r.id];
      if (ch) out += chip("Base", `Changed from Base: ${what(ch)}. Open it in Base`, d.diff.base, r.id);
      else if (d.diff.rows.added[r.id]) out += pill("New", `Not in Base: new in ${d.summary.label}`);
    }
    return out;
  }
  // a value this revision changed from Base: the mate colour, Base's value on hover (inside the overrides' wrap)
  function wrap(d, x, k, html) {
    if (kind(d) !== "revision" || !d.diff) return html;
    const ch = (d.diff.rows.changed[x.id] || d.diff.blocks.changed[x.id] || {})[k];
    return ch ? `<span class="rvd" title="Base: ${esc(shown(ch[0]))}">${html === "" ? "&nbsp;" : html}</span>` : html;
  }
  // the end of a block's table: rows a revision added (on Base), or rows Base has and this revision doesn't
  function blockTail(d, b, cols) {
    const line = (label, name, c) => `<tr class="sub rvg"><td></td><td colspan="${cols - 1}"><span class="lab">${esc(label)}</span><span class="rvn">${esc(name)}</span>${c}</td></tr>`;
    let out = "";
    if (kind(d) === "base") for (const { s, x } of against(d, "revision"))
      for (const [id, o] of Object.entries(x.diff.rows.added)) if (o.block === b.id) out += line(`Added in ${s.label}`, o.name, chip(s.label, `Open it in ${s.label}`, s.id, id));
    if (kind(d) === "revision" && d.diff)
      for (const [id, o] of Object.entries(d.diff.rows.removed)) if (o.block === b.id) out += line("Not in this revision", o.name, chip("Base", "Open it in Base", d.diff.base, id));
    return out;
  }

  /* ---------------- blocks ---------------- */
  function blockPills(d, b) {
    let out = "";
    if (kind(d) === "base") {
      for (const { s, x } of against(d, "revision")) {
        if (x.diff.blocks.removed.some(o => o.id === b.id)) out += chip(`Removed in ${s.label}`, `${s.label} doesn't have this equipment`, s.id, null, null, " out");
        else if (x.diff.blocks.changed[b.id]) out += chip(s.label, `Changed in ${s.label}: ${what(x.diff.blocks.changed[b.id], true)}. Open it there`, s.id, null, b.id);
      }
      for (const { s, x } of against(d, "change")) {
        const n = x.diff.blocks.pts[b.id];
        if (n !== undefined && !isAdded(x.diff, b.id)) out += chip(`${s.label} ${pts(n)}`, `Change order ${s.label}: ${n} points on this equipment. Open them there`, s.id, null, b.id, " co");
      }
    } else if (d.diff) {
      if (isAdded(d.diff, b.id)) out += pill(kind(d) === "change" ? "New equipment" : "New", "Not in Base");
      else if (kind(d) === "change") out += chip("Base", "The Base block this adds to. Open it", d.diff.base, null, b.id);
    }
    return out;
  }
  // equipment only in a revision or change order (on Base), or only in Base (on a revision): one line each at the end
  function tail(d) {
    const line = (docId, o, text) => `<button type="button" class="etl" data-go="${docId}" data-b="${esc(o.id)}"><b>${esc(o.name)}</b><span class="u">${units(o.qty)}</span><span class="rpill">${esc(text)}</span></button>`;
    let L = [], head = "";
    if (kind(d) === "base") {
      head = "Only in other documents";
      for (const { s, x } of against(d, "revision")) L.push(...x.diff.blocks.added.map(o => line(s.id, o, `Added in ${s.label} ${pts(o.pts)}`)));
      for (const { s, x } of against(d, "change")) L.push(...x.diff.blocks.added.map(o => line(s.id, o, `New in ${s.label} ${pts(o.pts)}`)));
    } else if (kind(d) === "revision" && d.diff) {
      head = "In Base, not in this revision";
      L = d.diff.blocks.removed.map(o => line(d.diff.base, o, `Base ${pts(o.pts)}`));
    }
    return L.length ? `<section class="etails"><p class="lab">${head}</p>${L.join("")}</section>` : "";
  }

  /* ---------------- right column ---------------- */
  // the ROW card: what each revision did to this row (Base), or what this revision did to Base's (revision)
  function rowInfo(d, r) {
    const L = [];
    const rc = (d.state.recheck || {})[r.id];
    if (rc) L.push(`<dt>Re-check</dt><dd>changed in ${esc(lab(rc) || "a revision")} after it was ticked</dd>`);
    if (kind(d) === "base") for (const { s, x } of against(d, "revision")) {
      const ch = x.diff.rows.changed[r.id];
      if (ch) L.push(`<dt>${chip(s.label, `Open it in ${s.label}`, s.id, r.id)}</dt><dd>${esc(what(ch))}</dd>`);
      else if (x.diff.rows.removed[r.id]) L.push(`<dt>${chip(s.label, `Open its block in ${s.label}`, s.id, null, r.b.id)}</dt><dd>removed</dd>`);
    }
    if (kind(d) === "revision" && d.diff) {
      const ch = d.diff.rows.changed[r.id];
      if (ch) L.push(`<dt>${chip("Base", "Open it in Base", d.diff.base, r.id)}</dt><dd>${esc(what(ch))}</dd>`);
      else if (d.diff.rows.added[r.id]) L.push(`<dt>Base</dt><dd>not in Base</dd>`);
    }
    return L.length ? `<dl class="kv rvl"><span class="sep"></span>${L.join("")}</dl>` : "";
  }
  // the ESTIMATE card: whose checklist this is, and a revision's carry-over
  function est(d) {
    const t = kind(d), mates = docs().filter(s => s.id !== d.summary.id && s.type !== "change" && V.doc(s.id) && V.doc(s.id).shared === d.shared);
    const who = t === "change" ? "its own (a change order keeps its own checks)" : mates.length ? `shared with ${mates.map(s => esc(s.label)).join(", ")}` : "";
    const c = t === "revision" && d.state.carry;
    if (!who && !c) return "";
    let out = `<div class="rvc"><span class="sep"></span>${who ? `<p class="sm"><span class="lab">Checklist</span> ${who}</p>` : ""}`;
    if (c) {
      const from = lab(c.from) || "the document it revises", U = c.unmatched || [];
      const nums = [`${c.checks} tick${c.checks === 1 ? "" : "s"} kept`, `${(c.rechecked || []).length} to re-check`, c.settled ? `${c.settled} override${c.settled === 1 ? "" : "s"} now in the estimate` : ""].filter(Boolean).join(", ");
      out += `<p class="sm"><span class="lab">Carried over from ${esc(from)}</span> ${esc(nums)}${U.length ? `; ${U.length} didn't match:` : "; everything matched."}</p>`;
      if (U.length) out += `<div class="acl">${U.map(u => `<button type="button" class="ac" ${jump(c.from, u.id)}><span class="ell acn">${esc(u.block ? u.block + " · " : "")}${esc(u.what.join(", "))}</span><span class="ell">${esc(u.name)}</span></button>`).join("")}</div>`;
    }
    return out + "</div>";
  }

  // the documents whose progress makes the job's: the newest of Base and its revisions (one shared checklist, counted
  // once) and every change order (the server's rule, estimating/revisions.py › current)
  function current(list) {
    const chain = list.filter(s => s.type === "base" || s.type === "revision");
    const out = list.filter(s => !(s.type === "base" || s.type === "revision"));
    if (chain.length) out.push(chain.reduce((a, s) => ((s.uploaded || "") > (a.uploaded || "") || ((s.uploaded || "") === (a.uploaded || "") && s.id > a.id) ? s : a)));
    return out;
  }

  return { init(ctx) { V = ctx; }, marks, wrap, blockTail, blockPills, tail, rowInfo, est, current };
})();
