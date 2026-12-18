/* Overrides and comments in the estimate viewer (#102, DESIGN.md › Estimating › Overrides and comments, Keys). The viewer
 * (viewer.js) calls these from its hooks; the state lives in the estimate's state.json (estimating/overrides.py has the
 * model) and comes back whole after every write.
 *   state.overrides  {fields: {target: {field: value}}, added: [{id, block, kind, at, after?, <field>…}], removed: {row id: at}}
 *                    an added row sits after the row `after` names ('' the top of its list; none: the end), as the server
 *                    places it (overrides.py › place); rows(d, b) gives a block's rows in that order
 *   state.comments   [{id, target, text, source, date, at}]       a target is a block id or a row id
 *   fields           block: name, qty   point: name, io.<type>, notes, device, device_qty   device row: name, qty
 * Shown: an overridden value in the Changed colour (--changed), the estimate's value on hover, its cell ringed (CSS);
 *   Added / Removed pills (a removed row stays, struck through); a comment marker with the count. The ROW card lists
 *   estimate vs override with Revert per field, then the row's fields, editable at once (no Override step: Enter or
 *   leaving a field saves it, Esc puts it back), then Comment (C), Revert (at once; the R key asks first), Remove / Restore (at once). A right click
 *   on a table row (or the menu key) selects it and opens its menu (/shell/menu.js): Insert row above / below (a blank
 *   row of the same kind, point or block device, right there, its name cell open to type in; Esc on it untouched deletes
 *   it), Comment, Revert, Remove / Restore (Delete row for an added one), each at once, no confirm. The Comments cell (panel colour) lists the row's and its block's comments; the ESTIMATE card has All
 *   comments. Double-click a table cell to edit it in place (Enter or leaving saves, Esc cancels, Tab / Shift+Tab save
 *   and move to the next / previous editable cell); E puts the focus in the ROW card's field of the cell last clicked.
 * API: /api/estimating/estimates/<id>/overrides and …/comments[/<cid>] (estimating/routes.py), same-origin JSON.
 * For other features (#104 swaps a row's device through here):
 *   Overrides.set(estimate id, target id, {field: value})   override fields of a block or row -> Promise of the state;
 *                                                           a value equal to the estimate's clears that override
 *   Overrides.revert(estimate id, target id, [field…] | "all")
 *   Overrides.val(doc, row or block, field)                 the value shown (the override, else the estimate's)
 * Hooks the viewer gives (Overrides.init): doc(id), id(), sel(), prep(doc), paint(), select(id, scroll), toBlock(id),
 *   folded(k), unfold(k). */
window.Overrides = (() => {
  "use strict";
  const { $, esc, ib } = Shell;
  const API = "/api/estimating/estimates";
  Shell.I.note = '<path d="M2.5 3.5h11v7h-6l-3 2.5v-2.5h-2z"/>';
  Shell.I.pen = '<path d="m3 13 .6-2.7L10.8 3.1l2.1 2.1-7.2 7.2zM9.6 4.3l2.1 2.1"/>';
  let V = null, saving = Promise.resolve();
  // form: the comment form {kind: "comment", target (row id), vals {key: text}, focus, cid, on}
  // edit: the ROW card's fields {row id, vals {key: text typed, not saved yet}}; fresh: an added row not yet edited (Esc
  //   deletes it); cell: the table cell edited in place {row id, k, v typed, c caret}; keep: the focus across a repaint
  // ren: a block header's name edited in place {b block id, v typed, c caret}
  const F = { form: null, confirm: null, err: "", field: null, edit: null, fresh: null, cell: null, ren: null, keep: null, painting: false };

  /* ---------------- reading the state ---------------- */
  function ov(d) {
    const o = d.state.overrides && typeof d.state.overrides === "object" ? d.state.overrides : (d.state.overrides = {});
    o.fields = o.fields || {}; o.added = o.added || []; o.removed = o.removed || {};
    return o;
  }
  const comments = d => (Array.isArray(d.state.comments) ? d.state.comments : (d.state.comments = []));
  const isBlock = x => Array.isArray(x.points);
  const own = (d, x) => (x.added ? {} : ov(d).fields[x.id] || {});
  const removed = (d, id) => !!ov(d).removed[id];
  const types = d => d.parsed.io_types || [];
  const num = v => { const n = +v; return Number.isFinite(n) ? n : 0; };

  // the rows an estimate doesn't have, as the viewer's rows (prep() adds b and its own flags)
  function added(d, b, kind) {
    return ov(d).added.filter(a => a.block === b.id && a.kind === kind).map(a => kind === "point"
      ? { id: a.id, row: null, name: a.name, io: Object.fromEntries(types(d).map(t => [t, a["io." + t]])), notes: a.notes || "", device: a.device, device_qty: a.device_qty, pt: true, added: true, at: a.at, after: a.after }
      : { id: a.id, row: null, name: a.name, qty: a.qty, kind: null, pt: false, added: true, at: a.at, after: a.after });
  }
  // the estimate's rows with the added ones in place (the server's rule, estimating/overrides.py › place): after the row
  // `after` names, at the top for '', else (none, or that row gone) at the end; placed in the order they were added
  function place(L, extra) {
    const out = [...L];
    let pending = [...extra];
    while (pending.length) {
      const left = [];
      for (const r of pending) {
        if (r.after == null) out.push(r);
        else if (r.after === "") out.unshift(r);
        else { const i = out.findIndex(x => x.id === r.after); if (i < 0) left.push(r); else out.splice(i + 1, 0, r); }
      }
      if (left.length === pending.length) { out.push(...left); break; }
      pending = left;
    }
    return out;
  }
  // a block's rows as the table shows them: its points, then its device list, each with its added rows in place
  const rows = (d, b) => [...place(b.points.map(r => ({ ...r, pt: true })), added(d, b, "point")), ...place(b.devices.map(r => ({ ...r, pt: false })), added(d, b, "device"))];
  function val(d, x, k) {
    if (isBlock(x) && k === "io") {
      const R = x.rows || [];
      if (!R.some(r => r.added || r.removed || Object.keys(own(d, r)).some(f => f.startsWith("io.")))) return x.io;
      return Object.fromEntries(types(d).map(t => [t, R.filter(r => r.pt && !r.removed).reduce((s, r) => s + num(val(d, r, "io")[t]), 0)]));
    }
    const o = own(d, x);
    if (k === "io") { const io = { ...(x.io || {}) }; for (const f in o) if (f.startsWith("io.")) io[f.slice(3)] = o[f]; return io; }
    return k in o ? o[k] : x[k];
  }
  const est = (x, k) => (k.startsWith("io.") ? (x.io || {})[k.slice(3)] : x[k]);
  const changed = (d, x, k) => k in own(d, x);
  const shown = v => (v === null || v === undefined || v === "" ? "blank" : String(v));
  // an overridden value: the Changed colour, the estimate's value on hover
  const wrap = (d, x, k, html) => (changed(d, x, k) ? `<span class="ov" title="Estimate: ${esc(shown(est(x, k)))}">${html === "" ? "&nbsp;" : html}</span>` : html);
  const rowCls = (d, r) => [(r.added || Object.keys(own(d, r)).length) && "chg", r.added && "add", r.removed && "rem"].filter(Boolean).join(" ");
  const onRow = (d, id) => comments(d).filter(c => c.target === id);
  const marker = n => (n ? `<span class="cmk" title="${n} comment${n > 1 ? "s" : ""}">${Shell.svgI("note")}${n}</span>` : "");
  const marks = (d, r) => (r.added ? `<span class="opill">Added</span>` : "") + (r.removed ? `<span class="opill">Removed</span>` : "") + marker(onRow(d, r.id).length);
  const blockMarks = (d, b) => marker(onRow(d, b.id).length) + `<button class="ico oadd" type="button" data-act="ov-add" data-b="${esc(b.id)}" data-kind="point" aria-label="Add a point to ${esc(val(d, b, "name"))}" title="Add a point to ${esc(val(d, b, "name"))}">${Shell.svgI("plus")}</button>`;

  /* ---------------- the ROW card: estimate vs override, actions, the override form ---------------- */
  const kb = k => `<span class="kbd">${k}</span>`;
  // [key, label, "text" | "num", target: "row" | "block"] of a row's form
  function formFields(d, r) {
    const B = [["name", "Equipment", "text", "block"], ["qty", "Units", "num", "block"]];
    if (!r.pt) return [...B, ["name", "Device", "text", "row"], ["qty", "Qty", "num", "row"]];
    return [...B, ["name", "Point", "text", "row"], ...types(d).map(t => ["io." + t, t, "num", "row"]),
      ["device_qty", "Qty", "num", "row"], ["device", "Device", "text", "row"], ["notes", "Notes", "text", "row"]];
  }
  const LABEL = { name: "Name", qty: "Qty", notes: "Notes", device: "Device", device_qty: "Device qty" };
  const fieldLabel = (x, k, pt) => (isBlock(x) ? (k === "name" ? "Equipment" : "Units") : k.startsWith("io.") ? k.slice(3) : k === "name" ? (pt ? "Point" : "Device") : !pt && k === "qty" ? "Qty" : LABEL[k] || k);
  const cur = (d, x, k) => (k.startsWith("io.") ? val(d, x, "io")[k.slice(3)] : val(d, x, k));
  const fkey = (where, k) => (where === "block" ? "b." : "") + k;

  function changesHTML(d, r) {
    const L = [];
    for (const [x, pt] of [[r.b, false], [r, r.pt]]) for (const k of Object.keys(own(d, x)))
      L.push(`<dt>${esc(fieldLabel(x, k, pt))}</dt><dd class="och"><span class="oest" title="The estimate's value">${esc(shown(est(x, k)))}</span><span class="oarr">→</span><span class="ov">${esc(shown(cur(d, x, k)))}</span><button type="button" class="olink" data-act="ov-rv" data-t="${esc(x.id)}" data-f="${esc(k)}">Revert</button></dd>`);
    if (r.added) L.push(`<dt>Added</dt><dd>${esc((r.at || "").slice(0, 10))} <span class="muted">not in the estimate</span></dd>`);
    if (r.removed) L.push(`<dt>Removed</dt><dd>${esc((ov(d).removed[r.id] || "").slice(0, 10))} <button type="button" class="olink" data-act="ov-restore" data-t="${esc(r.id)}">Restore</button></dd>`);
    return L.length ? `<dl class="kv ovl"><span class="sep"></span>${L.join("")}</dl>` : "";
  }
  // the row's fields, editable at once; one that differs from the estimate is marked in the Changed colour
  function editHTML(d, r) {
    const vals = F.edit && F.edit.row === r.id ? F.edit.vals : {};
    const fld = ([k, lab, how, where]) => {
      const key = fkey(where, k), x = where === "block" ? r.b : r, v = key in vals ? vals[key] : cur(d, x, k);
      const ph = x.added ? "" : `estimate: ${shown(est(x, k))}`, chg = changed(d, x, k);
      return `<label class="ofl${how === "num" ? " n" : ""}${k.startsWith("io.") ? " io" : ""}${chg ? " chg" : ""}"><span class="lab">${esc(lab)}</span><input class="fld" data-ovk="${esc(key)}"${how === "num" ? ' inputmode="decimal"' : ""} value="${esc(v ?? "")}" placeholder="${esc(ph)}" title="${esc(chg ? `Changed. Estimate: ${shown(est(x, k))}` : ph)}" autocomplete="off" spellcheck="false"></label>`;
    };
    const L = formFields(d, r), io = L.filter(([k]) => k.startsWith("io."));
    return `<div class="ovf oed" role="form" aria-label="Edit ${r.pt ? "point" : "device"}"><div class="ofg">${L.filter(([k]) => !k.startsWith("io.")).slice(0, 3).map(fld).join("")}</div>
      ${io.length ? `<div class="ofg ios6">${io.map(fld).join("")}</div>` : ""}
      <div class="ofg">${L.filter(([k]) => !k.startsWith("io.")).slice(3).map(fld).join("")}</div></div>`;
  }
  function confirmHTML(d, r) {
    const add = r.added;
    return `<div class="confirm ocf" role="alert"><span>${add ? "Delete this added row and its comments?" : "Revert every change to this row?"}</span><button type="button" class="btn danger" data-act="ov-yes">${add ? "Delete" : "Revert"}</button><button type="button" class="btn" data-act="ov-no">Cancel</button></div>`;
  }
  function rowActs(d, r) {
    const mine = Object.keys(own(d, r)).length || r.added || r.removed;
    const acts = `<div class="ova">
      <button type="button" class="btn" data-act="ov-cmt" title="Comment (C)">Comment</button>
      <button type="button" class="btn" data-act="ov-revert"${mine ? "" : " disabled"} title="${r.added ? "Delete" : "Revert"} (R)">${r.added ? "Delete" : "Revert"}</button>
      ${r.added ? "" : `<button type="button" class="btn" data-act="${r.removed ? "ov-restore" : "ov-remove"}" data-t="${esc(r.id)}">${r.removed ? "Restore" : "Remove"}</button>`}</div>`;
    return changesHTML(d, r) + editHTML(d, r) + (F.confirm === r.id ? confirmHTML(d, r) : acts) + (F.err ? `<p class="emsg" role="alert">${esc(F.err)}</p>` : "");
  }

  /* ---------------- comments: the row's cell, and All comments on the ESTIMATE card ---------------- */
  const today = () => { const t = new Date(); return new Date(t - t.getTimezoneOffset() * 60000).toISOString().slice(0, 10); };
  function commentForm(d, r) {
    const f = F.form, v = k => esc(f.vals[k] ?? "");
    return `<div class="ovf ocm" role="form" aria-label="${f.cid ? "Edit comment" : "Comment"}">
      ${f.cid ? "" : `<div class="pill oon" role="group" aria-label="On"><button type="button" data-act="ov-on" data-on="row" aria-pressed="${f.on === "row"}">${r.pt ? "Point" : "Device"}</button><button type="button" data-act="ov-on" data-on="block" aria-pressed="${f.on === "block"}">Block</button></div>`}
      <label class="ofl"><span class="lab">Comment</span><textarea class="fld" rows="3" data-ovk="text" placeholder="What's wrong, or what to know">${v("text")}</textarea></label>
      <div class="ofg"><label class="ofl"><span class="lab">Source</span><input class="fld" data-ovk="source" value="${v("source")}" placeholder="Document, page or sheet (optional)" autocomplete="off"></label>
      <label class="ofl dt"><span class="lab">Date</span><input class="fld" type="date" data-ovk="date" value="${v("date")}"></label></div>
      <div class="obtns"><button type="button" class="btn" data-act="ov-cancel">Cancel</button><button type="button" class="btn primary" data-act="ov-csave" title="Save (Ctrl+Enter)">Save</button></div></div>`;
  }
  function commentHTML(d, c, where) {
    if (F.confirm === "c:" + c.id) return `<div class="cm"><div class="confirm" role="alert"><span>Delete this comment?</span><button type="button" class="btn danger" data-act="ov-cdel-yes" data-c="${c.id}">Delete</button><button type="button" class="btn" data-act="ov-no">Cancel</button></div></div>`;
    return `<div class="cm"><p class="ctx">${esc(c.text)}</p><p class="cmeta">${where ? `<span class="opill">${where}</span>` : ""}${c.source ? `<span class="csrc">${esc(c.source)}</span>` : ""}<span class="mono">${esc(c.date)}</span>
      <span class="cacts">${ib("pen", "ov-cedit", "Edit comment", `data-c="${c.id}"`)}${ib("x", "ov-cdel", "Delete comment", `data-c="${c.id}"`)}</span></p></div>`;
  }
  function commentsCell(d, r) {
    const mine = onRow(d, r.id), blk = onRow(d, r.b.id), n = mine.length + blk.length;
    const form = F.form && F.form.kind === "comment" && F.form.target === r.id && !F.form.cid ? commentForm(d, r) : "";
    const one = (c, where) => (F.form && F.form.kind === "comment" && F.form.cid === c.id ? commentForm(d, r) : commentHTML(d, c, where));
    return `<div class="cell pad ccell${V.folded("cmt") ? " folded" : ""}" id="ccell">${Shell.foldHd("cmt", `Comments${n ? ` <span class="cn">${n}</span>` : ""}`, !V.folded("cmt"), ib("plus", "ov-cmt", "Add a comment (C)"))}
      <div class="cbody">${form}${mine.map(c => one(c, "")).join("")}${blk.map(c => one(c, "Block")).join("")}${!n && !form ? `<p class="muted sm">No comments. ${kb("C")} adds one.</p>` : ""}</div></div>`;
  }
  // every comment of the estimate, in document order, each opening its row or block
  function allComments(d) {
    const order = new Map(); let i = 0;
    for (const b of d.parsed.blocks) { order.set(b.id, i++); for (const r of b.rows) order.set(r.id, i++); }
    const L = comments(d).filter(c => order.has(c.target)).sort((a, b) => order.get(a.target) - order.get(b.target) || (a.at < b.at ? -1 : 1));
    const name = c => { const r = d.rows.get(c.target); if (r) return `${val(d, r.b, "name")} · ${val(d, r, "name")}`; const b = d.parsed.blocks.find(x => x.id === c.target); return b ? val(d, b, "name") : c.target; };
    return `<div class="allc"><span class="sep"></span><span class="lab">All comments${L.length ? ` ${L.length}` : ""}</span>
      ${L.length ? `<div class="acl">${L.map(c => `<button type="button" class="ac" data-act="ov-goc" data-t="${esc(c.target)}"><span class="ell acn">${esc(name(c))}</span><span class="ell">${esc(c.text)}</span><span class="mono acd">${esc(c.date)}</span></button>`).join("")}</div>` : `<p class="sm acn">None yet.</p>`}</div>`;
  }

  /* ---------------- writes: in order, the answer replaces the state ---------------- */
  async function send(method, path, body) {
    const res = await fetch(`${API}/${path}`, { method, headers: body ? { "Content-Type": "application/json" } : {}, body: body ? JSON.stringify(body) : undefined });
    const out = await res.json().catch(() => ({}));
    if (!res.ok) throw new Error(out.message || `Error ${res.status}`);
    return out;
  }
  function write(eid, method, sub, body) {
    const p = saving.then(() => send(method, `${eid}/${sub}`, body)).then(out => {
      const d = V.doc(eid);
      if (d) {
        // the answer's checklist whole: a deleted added row's check is gone; a revision's are its chain's (#103), so
        // rows this document doesn't have keep theirs
        d.state.overrides = out.overrides; d.state.comments = out.comments;
        if (out.checks) d.state.checks = out.checks;
        if (out.recheck) d.state.recheck = out.recheck;
        V.prep(d);
      }
      return out;
    });
    saving = p.catch(() => {});
    return p;
  }
  // after a write: a selected row that is gone (a deleted added row) is let go
  function repaint(eid) { whenUp(() => { const d = V.doc(eid); if (V.sel() && d && !d.rows.has(V.sel())) V.select(null); else V.paint(); }); }
  // a redraw while the mouse button is down waits for it to come up: a click that ended a field's edit (leaving it
  // saves) still lands on what was under the pointer, not on the redrawn copy of it
  let down = false, upQ = [];
  function whenUp(fn) { if (down) upQ.push(fn); else fn(); }
  addEventListener("mousedown", () => { down = true; }, true);
  addEventListener("mouseup", () => { down = false; const Q = upQ; upQ = []; if (Q.length) setTimeout(() => Q.forEach(f => f())); }, true);
  // a write from the page: shown when it lands, its refusal in the ROW card
  function run(eid, method, sub, body) {
    F.err = "";
    return write(eid, method, sub, body).then(out => { if (V.id() === eid) repaint(eid); return out; }, e => { F.err = `Not saved: ${e.message || e}`; if (V.id() === eid) whenUp(V.paint); return null; });
  }
  const set = (eid, target, values) => write(eid, "PUT", "overrides", { target, set: values }).then(out => { if (V.id() === eid) repaint(eid); return out; });
  const revert = (eid, target, which = "all") => write(eid, "PUT", "overrides", { target, revert: which }).then(out => { if (V.id() === eid) repaint(eid); return out; });

  /* ---------------- actions ---------------- */
  const selRow = () => { const d = V.doc(V.id()), id = V.sel(); return d && id ? [d, d.rows.get(id)] : [d, null]; };
  const fieldEl = key => [...document.querySelectorAll(".oed [data-ovk]")].find(i => i.dataset.ovk === key);
  // E: the focus in the ROW card's field of the cell last clicked (else the row's name)
  function edit(k) {
    const [d, r] = selRow(); if (!r) return false;
    F.confirm = null; F.err = "";
    const key = k || (F.field && F.field.row === r.id && F.field.k) || formFields(d, r)[2][0];
    V.unfold("row"); V.paint();
    const el = fieldEl(key) || $(".oed [data-ovk]"); if (el) { el.focus(); el.select(); }
    return true;
  }
  function comment(cid) {
    const [d, r] = selRow(); if (!r) return false;
    F.confirm = null; F.err = "";
    const c = cid && comments(d).find(x => x.id === cid);
    F.form = c ? { kind: "comment", target: r.id, cid, vals: { text: c.text, source: c.source || "", date: c.date }, focus: "text" }
      : { kind: "comment", target: r.id, on: "row", vals: { date: today() }, focus: "text" };
    V.unfold("cmt"); V.paint(); focusSoon();
    return true;
  }
  function askRevert() {
    const [d, r] = selRow(); if (!r) return false;
    F.form = null; F.err = "";
    if (!(Object.keys(own(d, r)).length || r.added || r.removed)) F.err = "Nothing to revert on this row.";
    else F.confirm = r.id;
    V.unfold("row"); V.paint();
    const y = $("[data-act=ov-yes]"); if (y) y.focus();
    return true;
  }
  // Revert / Delete row clicked (the ROW card's button, the row's menu): at once, no confirm (the R key still asks)
  function revertNow(r) { F.form = null; F.confirm = null; F.fresh = null; run(V.id(), "PUT", "overrides", { target: r.id, revert: "all" }); }
  function close() { F.form = null; F.confirm = null; F.err = ""; V.paint(); }
  const same = (a, b) => { const s = v => (v === null || v === undefined ? "" : String(v).trim()); return s(a) === s(b) || (s(a) !== "" && s(b) !== "" && +s(a) === +s(b)); };
  // one field of a row or its block -> saved when it differs from the value shown (the server clears an override that
  // equals the estimate's); a refused value stays typed in, the reason in the ROW card. Resolves true when saved
  async function commit(r, key, v) {
    const where = key.startsWith("b.") ? "block" : "row", k = where === "block" ? key.slice(2) : key, x = where === "block" ? r.b : r;
    const d = V.doc(V.id()), eid = V.id();
    if (!d || same(v, cur(d, x, k))) return true;
    F.fresh = null;
    return !!(await run(eid, "PUT", "overrides", { target: x.id, set: { [k]: v } }));
  }
  // a field of the ROW card: Enter or leaving it saves it
  async function commitField(el) {
    const [, r] = selRow(), key = el.dataset.ovk; if (!r) return;
    const v = el.value, ok = await commit(r, key, v);
    const E = F.edit && F.edit.row === r.id ? F.edit : null;
    if (ok) { if (E && E.vals[key] === v) delete E.vals[key]; }
    else if (V.sel() === r.id) { F.edit = E || { row: r.id, vals: {} }; F.edit.vals[key] = v; whenUp(V.paint); }
  }
  // Esc in a ROW card field: put back what is saved; on a new row not yet edited, delete it
  function escField(el) {
    const [, r] = selRow(), key = el.dataset.ovk; if (!r) return;
    if (F.edit && F.edit.row === r.id && key in F.edit.vals) { delete F.edit.vals[key]; F.err = ""; V.paint(); return; }
    if (F.fresh === r.id && r.added) { F.fresh = null; run(V.id(), "PUT", "overrides", { target: r.id, revert: "all" }); return; }
    el.blur();
  }
  async function saveComment() {
    const [, r] = selRow(), f = F.form; if (!r || !f) return;
    const body = { text: f.vals.text || "", source: f.vals.source || "", date: f.vals.date || "" };
    F.form = null;
    const out = f.cid ? await run(V.id(), "PUT", `comments/${f.cid}`, body) : await run(V.id(), "POST", "comments", { target: f.on === "block" ? r.b.id : r.id, ...body });
    if (!out) { F.form = f; V.paint(); focusSoon(); }
  }
  // a new, blank row (the block header's +, or Insert row above / below a row: pos {after | before: row id}): selected,
  // its name cell open in place to type in (Esc on it untouched deletes the row again)
  async function addRow(bid, kind, pos) {
    F.form = null; F.confirm = null; F.cell = null;
    const eid = V.id(), out = await run(eid, "POST", "overrides", { block: bid, ...(kind ? { kind } : {}), ...(pos || {}) });
    if (!out || V.id() !== eid) return;
    F.cell = { row: out.row, k: "name", fresh: true };
    V.unfold("row");
    V.select(out.row, true);
    F.fresh = out.row;
  }
  // the right-click menu of a table row (the row is selected first)
  function rowMenu(e, r) {
    const d = V.doc(V.id()), mine = Object.keys(own(d, r)).length || r.added || r.removed;
    Menu.open(e, [
      { act: "above", label: "Insert row above", title: `A blank ${r.pt ? "point" : "block device"} row above this one` },
      { act: "below", label: "Insert row below", title: `A blank ${r.pt ? "point" : "block device"} row below this one` },
      "-",
      { act: "cmt", label: "Comment…", title: "Comment (C)" },
      { act: "revert", label: r.added ? "Delete row" : "Revert", disabled: !mine, title: `${r.added ? "Delete this added row" : "Revert every change"} (R)` },
      ...(r.added ? [] : [{ act: r.removed ? "restore" : "remove", label: r.removed ? "Restore" : "Remove", title: r.removed ? "Take the Removed mark off" : "Keep the row, struck through, out of progress" }]),
    ], act => {
      const eid = V.id(); if (V.sel() !== r.id) return;
      if (act === "above" || act === "below") return addRow(r.b.id, null, { [act === "above" ? "before" : "after"]: r.id });
      if (act === "cmt") return comment();
      if (act === "revert") return revertNow(r);
      run(eid, "PUT", "overrides", { target: r.id, removed: act === "remove" });
    });
  }
  document.addEventListener("contextmenu", e => {
    const tr = V && V.id() && e.target.closest && e.target.closest(".et tr.row[data-r]"); if (!tr || e.target.closest(".cin")) return;
    const d = V.doc(V.id()), r = d && d.rows.get(tr.dataset.r); if (!r) return;
    e.preventDefault();
    if (V.sel() !== r.id) V.select(r.id);
    // the keyboard's menu key has no position: under the row's name (the row was just redrawn)
    const t = !e.clientX && !e.clientY && trOf(r.id), at = t ? (b => ({ x: b.left + 40, y: b.bottom }))(t.getBoundingClientRect()) : e;
    rowMenu(at, d.rows.get(r.id));
  });
  // the comment form's field gets the focus once it is drawn (and again once the click that opened it is done)
  function refocus() {
    if (!F.form) return;
    const el = [...document.querySelectorAll(".ocm [data-ovk]")].find(i => i.dataset.ovk === F.form.focus) || $(".ocm [data-ovk]");
    if (!el) return;
    el.focus();
    if (el.setSelectionRange && el.type !== "date") el.setSelectionRange(el.value.length, el.value.length);
  }
  function focusSoon() { refocus(); setTimeout(refocus, 0); }

  /* ---------------- a repaint: the field with the focus (and the cell edited in place) survive it ---------------- */
  const caret = el => { try { return [el.selectionStart, el.selectionEnd]; } catch (_) { return null; } };
  // the viewer calls this just before it redraws the <main>
  function before() {
    F.painting = true;
    const a = document.activeElement;
    F.keep = null;
    if (a && a.classList && a.classList.contains("cin")) F.keep = { cell: true, c: caret(a) };
    else if (a && a.dataset && a.dataset.ovk && a.closest(".ovf")) F.keep = { key: a.dataset.ovk, sel: a.closest(".oed") ? ".oed" : ".ocm", c: caret(a) };
    const n = $(".bh .bin");
    if (n && F.ren && n.dataset.b === F.ren.b) { F.ren.v = n.value; if (a === n) F.keep = { ren: true, c: caret(n) }; }
    const i = $(".et .cin");
    if (i && F.cell && i.dataset.r === F.cell.row && i.dataset.k === F.cell.k) F.cell.v = i.value;
  }
  function painted() {
    F.painting = false;
    const sel = V.sel();
    if (F.form && F.form.target !== sel) F.form = null;
    if (F.edit && F.edit.row !== sel) F.edit = null;
    if (F.fresh && F.fresh !== sel) F.fresh = null;
    if (F.cell && F.cell.row !== sel) F.cell = null;
    if (F.confirm && !String(F.confirm).startsWith("c:") && F.confirm !== sel) F.confirm = null;
    const k = F.keep; F.keep = null;
    if (F.ren) openRen(k && k.ren ? k.c : null);
    else if (F.cell) openCell(k && k.cell ? k.c : null);
    else if (k && k.key) {
      const el = [...document.querySelectorAll(`${k.sel} [data-ovk]`)].find(i => i.dataset.ovk === k.key);
      if (el) { el.focus(); if (k.c && k.c[0] != null) try { el.setSelectionRange(k.c[0], k.c[1]); } catch (_) { /* a date field */ } }
    }
  }

  /* ---------------- a table cell edited in place (double-click) ---------------- */
  // the field a row's cell shows: name, the I/O columns, qty, device, notes (the table's column order); null: not editable
  function fieldAt(d, r, td) {
    const T = types(d), i = td.cellIndex;
    if (i === 1) return r.pt ? "name" : null;
    if (i >= 2 && i < 2 + T.length) return r.pt ? "io." + T[i - 2] : null;
    if (i === 2 + T.length) return r.pt ? "device_qty" : "qty";
    if (i === 3 + T.length) return r.pt ? "device" : "name";
    if (i === 4 + T.length) return r.pt ? "notes" : null;
    return null;
  }
  const isNum = k => k.startsWith("io.") || k === "qty" || k === "device_qty";
  const trOf = id => [...document.querySelectorAll(".et tr.row[data-r]")].find(t => t.dataset.r === id);
  // the cell's content swapped for an input (the whole cell redraws with the row on the next paint)
  function openCell(c) {
    const C = F.cell, d = V.doc(V.id()), r = d && d.rows.get(C.row), tr = r && trOf(r.id);
    const td = tr && [...tr.cells].find(x => fieldAt(d, r, x) === C.k);
    if (!td) { F.cell = null; return; }
    const v = "v" in C ? C.v : cur(d, r, C.k), lab = fieldLabel(r, C.k, r.pt);
    td.style.minWidth = td.offsetWidth + "px";
    td.classList.add("ied");
    td.innerHTML = `<input class="cin${isNum(C.k) ? " n" : ""}${C.err ? " bad" : ""}" data-r="${esc(r.id)}" data-k="${esc(C.k)}"${isNum(C.k) ? ' inputmode="decimal"' : ""} value="${esc(v ?? "")}" aria-label="${esc(lab)}" title="${esc(C.err || `${r.added ? "" : `Estimate: ${shown(est(r, C.k))} · `}Enter saves, Esc cancels`)}" autocomplete="off" spellcheck="false">`;
    const i = td.firstChild, fresh = C.fresh;
    C.fresh = false;
    const v0 = i.value;
    // again once the double-click is done, only if its mouse-up took the focus away (typing already begun stays as is)
    const go = again => { if (!i.isConnected || (again && (document.activeElement === i || F.cell !== C))) return; i.focus(); if (fresh && i.value === v0) i.select(); else if (c && c[0] != null) i.setSelectionRange(c[0], c[1]); };
    go(false); if (fresh) setTimeout(() => go(true), 0);
  }
  function startCell(r, k) {
    F.cell = { row: r.id, k, fresh: true }; F.confirm = null; F.err = "";
    if (V.sel() !== r.id) V.select(r.id); else V.paint();
  }
  // the editable cells of the rows shown, in order: Tab's next and previous
  function neighbour(C, dir) {
    const d = V.doc(V.id()); if (!d) return null;
    const L = [];
    for (const tr of document.querySelectorAll(".et tr.row[data-r]")) {
      const r = d.rows.get(tr.dataset.r); if (!r) continue;
      for (const td of tr.cells) { const k = fieldAt(d, r, td); if (k) L.push({ row: r.id, k }); }
    }
    const i = L.findIndex(x => x.row === C.row && x.k === C.k);
    return i < 0 ? null : L[i + dir] || null;
  }
  // Enter, leaving it, Tab / Shift+Tab: save; Tab moves on to the next editable cell
  function commitCell(dir) {
    const C = F.cell, i = $(".et .cin"); if (!C) return;
    const v = i && i.dataset.r === C.row && i.dataset.k === C.k ? i.value : C.v;
    const d = V.doc(V.id()), r = d && d.rows.get(C.row);
    const next = dir ? neighbour(C, dir) : null;
    F.cell = next ? { ...next, fresh: true } : null;
    whenUp(() => { if (next && next.row !== V.sel()) V.select(next.row, true); else V.paint(); });
    if (r) commit(r, C.k, v).then(ok => {
      if (ok) return;
      F.cell = { row: C.row, k: C.k, v, fresh: false, err: F.err };   // refused: back in that cell, the reason on it and in the ROW card
      whenUp(() => { if (V.sel() !== C.row) V.select(C.row, true); else V.paint(); });
    });
  }
  // Esc: the cell as it was; a new row still blank and untouched (Insert row, +) is deleted again
  function cancelCell() {
    const C = F.cell; F.cell = null;
    const d = V.doc(V.id()), r = C && d && d.rows.get(C.row);
    if (r && r.added && F.fresh === r.id && !r.name) { F.fresh = null; run(V.id(), "PUT", "overrides", { target: r.id, revert: "all" }); return; }
    V.paint();
  }

  /* ---------------- a block header's name, renamed in place (double-click it, or its menu's Rename) ---------------- */
  // the equipment name is the block's `name` field, the same override as the ROW card's Equipment field
  const renaming = b => !!(F.ren && F.ren.b === b.id);
  // the header's name as an input (viewer.js › blockHTML draws it outside the fold button while renaming)
  function renInput(d, b) {
    const v = "v" in F.ren ? F.ren.v : val(d, b, "name");
    return `<input class="bin" data-b="${esc(b.id)}" value="${esc(v ?? "")}" size="${Math.max(8, String(v ?? "").length + 2)}" aria-label="Equipment name" title="${esc(`Estimate: ${shown(b.name)} · Enter saves, Esc cancels`)}" autocomplete="off" spellcheck="false">`;
  }
  function rename(bid) {
    const d = V.doc(V.id()); if (!d || !d.parsed.blocks.some(b => b.id === bid)) return;
    F.ren = { b: bid, fresh: true }; F.cell = null;
    V.paint();
  }
  function openRen(c) {
    const R = F.ren, i = [...document.querySelectorAll(".bh .bin")].find(x => x.dataset.b === R.b);
    if (!i) { F.ren = null; return; }
    const fresh = R.fresh; R.fresh = false;
    const go = again => { if (!i.isConnected || (again && (document.activeElement === i || F.ren !== R))) return; i.focus(); if (fresh) i.select(); else if (c && c[0] != null) i.setSelectionRange(c[0], c[1]); };
    go(false); if (fresh) setTimeout(() => go(true), 0);
  }
  // Enter or leaving it: saved when it differs from the name shown (the estimate's name again clears the override; a
  // blank name is not taken)
  function commitRen() {
    const R = F.ren; if (!R) return;
    const i = [...document.querySelectorAll(".bh .bin")].find(x => x.dataset.b === R.b), v = i ? i.value : R.v;
    F.ren = null;
    const d = V.doc(V.id()), b = d && d.parsed.blocks.find(x => x.id === R.b);
    whenUp(V.paint);
    if (!b || v == null || !String(v).trim() || same(v, val(d, b, "name"))) return;
    run(V.id(), "PUT", "overrides", { target: b.id, set: { name: String(v).trim() } });
  }
  function cancelRen() { F.ren = null; V.paint(); }
  // the right-click menu of a block header
  function blockMenu(e, b) {
    const d = V.doc(V.id());
    Menu.open(e, [
      { act: "ren", label: "Rename", title: "Rename this equipment (or double-click its name)" },
      ...(changed(d, b, "name") ? [{ act: "rv", label: "Revert name", title: `Back to the estimate's name: ${shown(b.name)}` }] : []),
      "-",
      { act: "add", label: "Insert row", title: "A blank point row at the end of this block" },
    ], act => {
      if (act === "ren") return rename(b.id);
      if (act === "rv") return run(V.id(), "PUT", "overrides", { target: b.id, revert: ["name"] });
      if (act === "add") return addRow(b.id, "point");
    });
  }
  document.addEventListener("contextmenu", e => {
    const h = V && V.id() && e.target.closest && e.target.closest(".eblk > .bh"); if (!h || e.target.closest(".bin")) return;
    const d = V.doc(V.id()), b = d && d.parsed.blocks.find(x => x.id === h.parentElement.dataset.b); if (!b) return;
    e.preventDefault();
    const at = !e.clientX && !e.clientY ? (r => ({ x: r.left + 40, y: r.bottom }))(h.getBoundingClientRect()) : e;
    blockMenu(at, b);
  });

  /* ---------------- events (the viewer routes them here first) ---------------- */
  function click(e) {
    if (e.target.closest(".et .cin")) return true;            // a click inside the cell being edited
    const td = e.target.closest(".et tr.row[data-r] > td");
    if (td) {
      const d = V.doc(V.id()), r = d && d.rows.get(td.parentElement.dataset.r);
      F.field = r ? { row: r.id, k: fieldAt(d, r, td) } : null;
      // a double-click on a cell edits it in place. Not the dblclick event: the first click selects the row and redraws
      // it, so the two clicks land on different elements and the browser never fires one
      if (r && e.detail === 2 && F.field.k && !e.target.closest("a,button,[data-copy]")) { e.preventDefault(); startCell(r, F.field.k); return true; }
    }
    const t = e.target.closest("[data-act^='ov-']"); if (!t) return false;
    const a = t.dataset.act, eid = V.id();
    e.preventDefault();
    switch (a) {
      case "ov-cmt": comment(); break;
      case "ov-revert": { const [, r] = selRow(); if (r) revertNow(r); break; }
      case "ov-yes": { const [, r] = selRow(); F.confirm = null; if (r) run(eid, "PUT", "overrides", { target: r.id, revert: "all" }); break; }
      case "ov-no": F.confirm = null; V.paint(); break;
      case "ov-rv": run(eid, "PUT", "overrides", { target: t.dataset.t, revert: [t.dataset.f] }); break;
      case "ov-remove": run(eid, "PUT", "overrides", { target: t.dataset.t, removed: true }); break;
      case "ov-restore": run(eid, "PUT", "overrides", { target: t.dataset.t, removed: false }); break;
      case "ov-add": addRow(t.dataset.b, t.dataset.kind); break;
      case "ov-cancel": close(); break;
      case "ov-csave": saveComment(); break;
      case "ov-on": if (F.form) { F.form.on = t.dataset.on; V.paint(); focusSoon(); } break;
      case "ov-cedit": comment(t.dataset.c); break;
      case "ov-cdel": F.confirm = "c:" + t.dataset.c; F.form = null; V.paint(); { const y = $("[data-act=ov-cdel-yes]"); if (y) y.focus(); } break;
      case "ov-cdel-yes": F.confirm = null; run(eid, "DELETE", `comments/${t.dataset.c}`); break;
      case "ov-goc": { const d = V.doc(eid), id = t.dataset.t; if (d && d.rows.has(id)) V.select(id, true); else V.toBlock(id); break; }
    }
    return true;
  }
  // keydown outside text fields (the viewer's key(), first): Esc closes the comment form or a confirm
  function key(e) {
    if (e.key === "Escape" && (F.form || F.confirm)) { e.preventDefault(); close(); return true; }
    return false;
  }
  // in the fields (app.js leaves keys in text fields alone, so no page key fires while typing):
  //   a cell edited in place: Enter saves, Esc cancels, Tab / Shift+Tab save and move on
  //   the ROW card's fields: Enter saves (the focus stays), Esc puts the saved value back (then leaves the field)
  //   the comment form: Ctrl+Enter saves (Enter in its text is a new line), Esc cancels
  document.addEventListener("keydown", e => {
    const el = e.target; if (!el.closest) return;
    if (el.matches(".et .cin")) {
      if (e.key === "Enter") { e.preventDefault(); commitCell(0); }
      else if (e.key === "Escape") { e.preventDefault(); cancelCell(); }
      else if (e.key === "Tab") { e.preventDefault(); commitCell(e.shiftKey ? -1 : 1); }
      return;
    }
    if (el.matches(".bh .bin")) {
      if (e.key === "Enter") { e.preventDefault(); commitRen(); }
      else if (e.key === "Escape") { e.preventDefault(); e.stopPropagation(); cancelRen(); }
      return;
    }
    if (el.matches(".oed [data-ovk]")) {
      if (e.key === "Enter") { e.preventDefault(); commitField(el); }
      else if (e.key === "Escape") { e.preventDefault(); escField(el); }
      return;
    }
    if (!F.form || !el.closest(".ocm")) return;
    if (e.key === "Escape") { e.preventDefault(); close(); }
    else if (e.key === "Enter" && (e.ctrlKey || e.metaKey || el.matches("input:not([type=date])"))) { e.preventDefault(); saveComment(); }
  });
  // leaving a field saves it (not when a repaint takes it away: before() / painted() carry it over)
  document.addEventListener("focusout", e => {
    if (F.painting) return;
    const el = e.target;
    if (el.matches && el.matches(".et .cin") && F.cell && el.dataset.r === F.cell.row && el.dataset.k === F.cell.k) commitCell(0);
    else if (el.matches && el.matches(".oed [data-ovk]") && el.isConnected) commitField(el);
    else if (el.matches && el.matches(".bh .bin") && F.ren && el.dataset.b === F.ren.b) commitRen();
  });
  document.addEventListener("input", e => {
    const el = e.target;
    if (el.matches(".et .cin")) { if (F.cell) F.cell.v = el.value; return; }
    if (el.matches(".bh .bin")) { if (F.ren) F.ren.v = el.value; return; }
    const k = el.dataset && el.dataset.ovk; if (!k) return;
    if (el.closest(".oed")) { const id = V.sel(); if (!F.edit || F.edit.row !== id) F.edit = { row: id, vals: {} }; F.edit.vals[k] = el.value; F.fresh = null; }
    else if (F.form) F.form.vals[k] = el.value;
  });
  document.addEventListener("focusin", e => { const k = e.target.dataset && e.target.dataset.ovk; if (k && F.form && e.target.closest(".ocm")) F.form.focus = k; });

  return {
    init(ctx) { V = ctx; }, val, wrap, rowCls, marks, blockMarks, rows, removed, rowActs, comments: commentsCell, allComments,
    edit, comment, askRevert, key, click, before, painted, set, revert, renaming, renInput, rename,
    reset() { F.form = null; F.confirm = null; F.err = ""; F.field = null; F.edit = null; F.fresh = null; F.cell = null; F.ren = null; F.keep = null; },
  };
})();
