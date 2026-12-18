/* Overrides and comments in the estimate viewer (#102, DESIGN.md › Estimating › Overrides and comments, Keys). The viewer
 * (viewer.js) calls these from its hooks; the state lives in the estimate's state.json (estimating/overrides.py has the
 * model) and comes back whole after every write.
 *   state.overrides  {fields: {target: {field: value}}, added: [{id, block, kind, at, <field>…}], removed: {row id: at}}
 *   state.comments   [{id, target, text, source, date, at}]       a target is a block id or a row id
 *   fields           block: name, qty   point: name, io.<type>, notes, device, device_qty   device row: name, qty
 * Shown: an overridden value in the Changed colour (--changed), the estimate's value on hover; a mark at the row's edge;
 *   Added / Removed pills (a removed row stays, struck through); a comment marker with the count. The ROW card lists
 *   estimate vs override with Revert per field, then Override (E), Comment (C), Revert (R, asks first), Remove / Restore,
 *   Add point / Add device. The Comments cell (panel colour) lists the row's and its block's comments; the ESTIMATE card
 *   has All comments. Double-click a cell, or click it then E, to override that field.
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
  // form: {kind: "edit" | "comment", target (row id), vals {key: text}, focus, fresh (an added row not yet edited), cid, on}
  const F = { form: null, confirm: null, err: "", field: null };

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
      ? { id: a.id, row: null, name: a.name, io: Object.fromEntries(types(d).map(t => [t, a["io." + t]])), notes: a.notes || "", device: a.device, device_qty: a.device_qty, pt: true, added: true, at: a.at }
      : { id: a.id, row: null, name: a.name, qty: a.qty, kind: null, pt: false, added: true, at: a.at });
  }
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
  function editHTML(d, r) {
    const f = F.form;
    const fld = ([k, lab, how, where]) => {
      const key = fkey(where, k), x = where === "block" ? r.b : r, v = key in f.vals ? f.vals[key] : cur(d, x, k);
      const ph = x.added ? "" : `estimate: ${shown(est(x, k))}`;
      return `<label class="ofl${how === "num" ? " n" : ""}${k.startsWith("io.") ? " io" : ""}"><span class="lab">${esc(lab)}</span><input class="fld" data-ovk="${esc(key)}"${how === "num" ? ' inputmode="decimal"' : ""} value="${esc(v ?? "")}" placeholder="${esc(ph)}" title="${esc(ph)}" autocomplete="off" spellcheck="false"></label>`;
    };
    const L = formFields(d, r), io = L.filter(([k]) => k.startsWith("io."));
    return `<div class="ovf" role="form" aria-label="Override"><div class="ofg">${L.filter(([k]) => !k.startsWith("io.")).slice(0, 3).map(fld).join("")}</div>
      ${io.length ? `<div class="ofg ios6">${io.map(fld).join("")}</div>` : ""}
      <div class="ofg">${L.filter(([k]) => !k.startsWith("io.")).slice(3).map(fld).join("")}</div>
      <div class="obtns"><button type="button" class="btn" data-act="ov-cancel">Cancel</button><button type="button" class="btn primary" data-act="ov-save" title="Save (Enter)">Save</button></div></div>`;
  }
  function confirmHTML(d, r) {
    const add = r.added;
    return `<div class="confirm ocf" role="alert"><span>${add ? "Delete this added row and its comments?" : "Revert every change to this row?"}</span><button type="button" class="btn danger" data-act="ov-yes">${add ? "Delete" : "Revert"}</button><button type="button" class="btn" data-act="ov-no">Cancel</button></div>`;
  }
  function rowActs(d, r) {
    const mine = Object.keys(own(d, r)).length || r.added || r.removed;
    const acts = `<div class="ova">
      <button type="button" class="btn" data-act="ov-edit" title="Override (E)">Override</button>
      <button type="button" class="btn" data-act="ov-cmt" title="Comment (C)">Comment</button>
      <button type="button" class="btn" data-act="ov-revert"${mine ? "" : " disabled"} title="${r.added ? "Delete" : "Revert"} (R)">${r.added ? "Delete" : "Revert"}</button>
      ${r.added ? "" : `<button type="button" class="btn" data-act="${r.removed ? "ov-restore" : "ov-remove"}" data-t="${esc(r.id)}">${r.removed ? "Restore" : "Remove"}</button>`}
      <span class="oadds"><button type="button" class="olink" data-act="ov-add" data-b="${esc(r.b.id)}" data-kind="point">+ point</button><button type="button" class="olink" data-act="ov-add" data-b="${esc(r.b.id)}" data-kind="device">+ device</button></span></div>`;
    const body = F.confirm === r.id ? confirmHTML(d, r) : F.form && F.form.kind === "edit" && F.form.target === r.id ? editHTML(d, r) : acts;
    return changesHTML(d, r) + body + (F.err ? `<p class="emsg" role="alert">${esc(F.err)}</p>` : "");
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
  function repaint(eid) { const d = V.doc(eid); if (V.sel() && d && !d.rows.has(V.sel())) V.select(null); else V.paint(); }
  // a write from the page: shown when it lands, its refusal in the ROW card
  function run(eid, method, sub, body) {
    F.err = "";
    return write(eid, method, sub, body).then(out => { if (V.id() === eid) repaint(eid); return out; }, e => { F.err = `Not saved: ${e.message || e}`; if (V.id() === eid) V.paint(); return null; });
  }
  const set = (eid, target, values) => write(eid, "PUT", "overrides", { target, set: values }).then(out => { if (V.id() === eid) repaint(eid); return out; });
  const revert = (eid, target, which = "all") => write(eid, "PUT", "overrides", { target, revert: which }).then(out => { if (V.id() === eid) repaint(eid); return out; });

  /* ---------------- actions ---------------- */
  const selRow = () => { const d = V.doc(V.id()), id = V.sel(); return d && id ? [d, d.rows.get(id)] : [d, null]; };
  function edit(k) {
    const [d, r] = selRow(); if (!r) return false;
    F.confirm = null; F.err = "";
    const focus = k || (F.field && F.field.row === r.id ? F.field.k : null) || formFields(d, r)[2][0];
    F.form = { kind: "edit", target: r.id, vals: {}, focus, fresh: false };
    V.unfold("row"); V.paint(); focusSoon();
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
  function close() {
    const f = F.form; F.form = null; F.confirm = null; F.err = "";
    if (f && f.fresh) { const [, r] = selRow(); if (r && r.added && r.id === f.target) return void run(V.id(), "PUT", "overrides", { target: r.id, revert: "all" }); }
    V.paint();
  }
  const same = (a, b) => { const s = v => (v === null || v === undefined ? "" : String(v).trim()); return s(a) === s(b) || (s(a) !== "" && s(b) !== "" && +s(a) === +s(b)); };
  async function saveEdit() {
    const [d, r] = selRow(), f = F.form; if (!r || !f) return;
    const sets = { row: {}, block: {} };
    for (const [k, , , where] of formFields(d, r)) {
      const key = fkey(where, k); if (!(key in f.vals)) continue;
      const x = where === "block" ? r.b : r;
      if (!same(f.vals[key], cur(d, x, k))) sets[where][k] = f.vals[key];
    }
    const eid = V.id(), jobs = [];
    if (Object.keys(sets.row).length) jobs.push([r.id, sets.row]);
    if (Object.keys(sets.block).length) jobs.push([r.b.id, sets.block]);
    F.form = null;
    for (const [t, v] of jobs) if (!(await run(eid, "PUT", "overrides", { target: t, set: v }))) { F.form = f; return V.paint(); }
    if (!jobs.length) V.paint();
  }
  async function saveComment() {
    const [d, r] = selRow(), f = F.form; if (!r || !f) return;
    const body = { text: f.vals.text || "", source: f.vals.source || "", date: f.vals.date || "" };
    F.form = null;
    const out = f.cid ? await run(V.id(), "PUT", `comments/${f.cid}`, body) : await run(V.id(), "POST", "comments", { target: f.on === "block" ? r.b.id : r.id, ...body });
    if (!out) { F.form = f; V.paint(); focusSoon(); }
  }
  async function addRow(bid, kind) {
    F.form = null; F.confirm = null;
    const eid = V.id(), out = await run(eid, "POST", "overrides", { block: bid, kind });
    if (!out || V.id() !== eid) return;
    V.select(out.row, true);
    F.form = { kind: "edit", target: out.row, vals: {}, focus: "name", fresh: true };
    V.unfold("row"); V.paint(); focusSoon();
  }
  // after a repaint: the form field that had the focus gets it back (the cell was redrawn under it)
  function refocus(force) {
    if (!F.form) return;
    const a = document.activeElement;
    if (!force && a && a !== document.body) return;
    const el = [...document.querySelectorAll(".ovf [data-ovk]")].find(i => i.dataset.ovk === F.form.focus) || $(".ovf [data-ovk]");
    if (!el) return;
    el.focus();
    if (F.form.fresh && el.select) el.select();          // a new row's default name: typing replaces it
    else if (el.setSelectionRange && el.type !== "date") el.setSelectionRange(el.value.length, el.value.length);
  }
  // after the paint, and again once the event that opened the form is done (a double-click's mouse-up takes the focus)
  function focusSoon() { refocus(true); setTimeout(() => refocus(true), 0); }
  function painted() {
    if (F.form && F.form.target !== V.sel()) F.form = null;
    if (F.confirm && !String(F.confirm).startsWith("c:") && F.confirm !== V.sel()) F.confirm = null;
    refocus(false);
  }
  // the field a click on a row's cell picks for E: name, the I/O columns, qty, device, notes (the table's column order)
  function fieldAt(d, r, td) {
    const T = types(d), i = td.cellIndex;
    if (i === 1) return r.pt ? "name" : null;
    if (i >= 2 && i < 2 + T.length) return r.pt ? "io." + T[i - 2] : null;
    if (i === 2 + T.length) return r.pt ? "device_qty" : "qty";
    if (i === 3 + T.length) return r.pt ? "device" : "name";
    if (i === 4 + T.length) return r.pt ? "notes" : null;
    return null;
  }

  /* ---------------- events (the viewer routes them here first) ---------------- */
  function click(e) {
    const td = e.target.closest(".et tr.row[data-r] > td");
    if (td) {
      const d = V.doc(V.id()), r = d && d.rows.get(td.parentElement.dataset.r);
      F.field = r ? { row: r.id, k: fieldAt(d, r, td) } : null;
      // a double-click on a cell overrides that field. Not the dblclick event: the first click selects the row and
      // redraws it, so the two clicks land on different elements and the browser never fires one
      if (r && e.detail === 2 && !td.classList.contains("cbc")) { e.preventDefault(); if (V.sel() !== r.id) V.select(r.id); edit(F.field.k); return true; }
    }
    const t = e.target.closest("[data-act^='ov-']"); if (!t) return false;
    const a = t.dataset.act, eid = V.id();
    e.preventDefault();
    switch (a) {
      case "ov-edit": edit(); break;
      case "ov-cmt": comment(); break;
      case "ov-revert": askRevert(); break;
      case "ov-yes": { const [, r] = selRow(); F.confirm = null; if (r) run(eid, "PUT", "overrides", { target: r.id, revert: "all" }); break; }
      case "ov-no": F.confirm = null; V.paint(); break;
      case "ov-rv": run(eid, "PUT", "overrides", { target: t.dataset.t, revert: [t.dataset.f] }); break;
      case "ov-remove": run(eid, "PUT", "overrides", { target: t.dataset.t, removed: true }); break;
      case "ov-restore": run(eid, "PUT", "overrides", { target: t.dataset.t, removed: false }); break;
      case "ov-add": addRow(t.dataset.b, t.dataset.kind); break;
      case "ov-cancel": close(); break;
      case "ov-save": saveEdit(); break;
      case "ov-csave": saveComment(); break;
      case "ov-on": if (F.form) { F.form.on = t.dataset.on; V.paint(); focusSoon(); } break;
      case "ov-cedit": comment(t.dataset.c); break;
      case "ov-cdel": F.confirm = "c:" + t.dataset.c; F.form = null; V.paint(); { const y = $("[data-act=ov-cdel-yes]"); if (y) y.focus(); } break;
      case "ov-cdel-yes": F.confirm = null; run(eid, "DELETE", `comments/${t.dataset.c}`); break;
      case "ov-goc": { const d = V.doc(eid), id = t.dataset.t; if (d && d.rows.has(id)) V.select(id, true); else V.toBlock(id); break; }
    }
    return true;
  }
  // keydown outside text fields (the viewer's key(), first): Esc closes a form or a confirm
  function key(e) {
    if (e.key === "Escape" && (F.form || F.confirm)) { e.preventDefault(); close(); return true; }
    return false;
  }
  // in the forms: Enter saves an override, Ctrl+Enter a comment (Enter in its text is a new line), Esc cancels
  document.addEventListener("keydown", e => {
    const el = e.target; if (!F.form || !el.closest || !el.closest(".ovf")) return;
    if (e.key === "Escape") { e.preventDefault(); close(); }
    else if (e.key === "Enter" && F.form.kind === "edit" && el.matches("input")) { e.preventDefault(); saveEdit(); }
    else if (e.key === "Enter" && F.form.kind === "comment" && (e.ctrlKey || e.metaKey || el.matches("input:not([type=date])"))) { e.preventDefault(); saveComment(); }
  });
  document.addEventListener("input", e => {
    const k = e.target.dataset && e.target.dataset.ovk; if (!k || !F.form) return;
    F.form.vals[k] = e.target.value; F.form.fresh = false;
  });
  document.addEventListener("focusin", e => { const k = e.target.dataset && e.target.dataset.ovk; if (k && F.form) F.form.focus = k; });

  return {
    init(ctx) { V = ctx; }, val, wrap, rowCls, marks, blockMarks, added, removed, rowActs, comments: commentsCell, allComments,
    edit, comment, askRevert, key, click, painted, set, revert,
    reset() { F.form = null; F.confirm = null; F.err = ""; F.field = null; },
  };
})();
