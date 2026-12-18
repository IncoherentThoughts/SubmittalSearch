/* Select and copy to Visio (#66), on top of a SheetView. Behaves as SystemDraw / Visio do where the viewer allows.
 *
 *   Select.attach(view, {state() -> {id, key}, shapes(id) -> promise of /api/jobs/<id>/shapes, onChange()})
 *   Select.sheet(id, key)   call after each sheet load (the app's showSheet); a new sheet clears the selection
 *   Select.has(id)          is this top-level shape selected
 *   Select.wasRemoved()     the last click was a Shift+click that removed a shape (the app shows no pick for it)
 *
 * Click a shape: select just it (a click on a selected shape keeps the selection). Click off it: clear.
 * Shift+click: add / remove. Right-drag: box-select (shapes wholly inside; Shift adds). Ctrl+A: every copyable shape,
 * or nothing when all are selected. Ctrl+C: copy (selected text on the page copies as text instead). Esc: clear.
 * A right click without moving opens a menu with the same actions. Copyable = a top-level shape in the shapes file's
 * `boxes` and not in its `excluded` (cables, cable ends, zones, lists): excluded shapes can't be selected.
 * Each selected shape gets a tight outline; several also get one rectangle around them all (layer "select", colour
 * role --select). The selection bar sits in the stage's bottom-left dock: "n selected · Copy · ×"; after a copy it turns
 * green with "n shapes copied", then fades; the selection stays (as in Visio) and the bar returns when it changes.
 * Copy: POST /api/copy-shapes {sheet, shapes} (submittals/copyapi.py): the server puts the shapes on the Windows clipboard.
 */
(function () {
  "use strict";
  const esc = s => String(s ?? "").replace(/[&<>"']/g, c => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
  const mod = e => (e.ctrlKey || e.metaKey) && !e.altKey;
  const ERRS = { "clipboard-busy": "Clipboard busy: try again", "clipboard-failed": "Couldn't write the clipboard",
    "no-clipboard": "No clipboard on this server", "build-failed": "Couldn't build the shapes", "unknown-sheet": "Sheet not found",
    "no-drawing": "This sheet's drawing isn't in the library", "bad-request": "Copy failed", "nothing-to-copy": "Nothing to copy" };

  let V = null, C = null, bar = null, menu = null;
  let cur = { id: null, key: null, svg: null };
  let D = null;             // this job's shapes file, or null while loading / not built
  let sel = [];             // selected top-level shape ids, in selection order
  let geo = {};             // id -> [x, y, w, h] drawn box (measured once per sheet)
  let state = "idle";       // idle | busy | ok | err  (the bar)
  let msg = "";             // the bar's text after a copy
  let quiet = "";           // the selection a finished copy was for: the bar stays hidden until it changes
  let fadeT = 0;
  let removed = false;      // the last click was a Shift+click that took a shape out (the app then shows no pick for it)

  const boxes = () => (D && cur.key && (D.boxes || {})[cur.key]) || {};
  const excluded = () => (D && cur.key && (D.excluded || {})[cur.key]) || {};
  const copyable = id => id != null && id in boxes() && !(id in excluded());
  const allIds = () => Object.keys(boxes()).filter(copyable);
  const sig = () => cur.key + ":" + sel.join(",");
  function box(id) {
    if (!(id in geo)) geo[id] = V.shapeBox(id) || boxes()[id] || null;
    return geo[id];
  }
  function topId(el) {    // the top-level shape a click landed in: the outermost data-s the shapes file knows
    const B = boxes(), X = excluded(); let found = null;
    for (let g = el; g && V.svg && V.svg.contains(g); g = g.parentNode) {
      const s = g.getAttribute && g.getAttribute("data-s");
      if (s != null && (s in B || s in X)) found = s;
    }
    return found;
  }

  /* ---- changing the selection ---- */
  function set(ids) {
    const seen = new Set(), next = ids.filter(id => copyable(id) && !seen.has(id) && seen.add(id));
    if (next.join(",") === sel.join(",")) return;
    sel = next; quiet = "";   // any change brings the bar back, even to a set that was copied before
    if (state !== "busy") { state = "idle"; msg = ""; }
    paint();
    if (C.onChange) C.onChange();
  }
  const clear = () => set([]);
  const toggle = id => set(sel.includes(id) ? sel.filter(x => x !== id) : sel.concat(id));
  const allOrNone = () => { const A = allIds(); set(A.length && A.every(id => sel.includes(id)) ? [] : A); };

  function onClick(hit, e) {
    if (!cur.key || !D) return;
    closeMenu();
    const id = hit && hit.el ? topId(hit.el) : null;
    removed = !!(e && e.shiftKey && copyable(id) && sel.includes(id));
    if (e && e.shiftKey) { if (copyable(id)) toggle(id); return; }
    if (copyable(id)) { if (!sel.includes(id)) set([id]); }
    else clear();
  }
  function onMarquee(b, e) {
    if (!cur.key || !D) return;
    closeMenu();
    const [x0, y0, w, h] = b, inside = id => { const r = box(id); return r && r[0] >= x0 && r[1] >= y0 && r[0] + r[2] <= x0 + w && r[1] + r[3] <= y0 + h; };
    const hits = allIds().filter(inside);
    set(e && e.shiftKey ? sel.concat(hits) : hits);
  }

  /* ---- drawing ---- */
  function paint() {
    if (!V) return;
    const list = sel.map(id => ({ b: box(id), pad: 3, cls: "selx" })).filter(x => x.b);
    if (list.length > 1) {
      const x0 = Math.min(...list.map(x => x.b[0])), y0 = Math.min(...list.map(x => x.b[1]));
      const x1 = Math.max(...list.map(x => x.b[0] + x.b[2])), y1 = Math.max(...list.map(x => x.b[1] + x.b[3]));
      list.push({ b: [x0, y0, x1 - x0, y1 - y0], pad: 9, cls: "selall" });
    }
    V.boxes(list, "select", true);
    paintBar();
  }
  function paintBar(anim) {
    if (!bar) return;
    clearTimeout(fadeT);
    const n = sel.length;
    if (state === "idle" && (!n || quiet === sig())) { bar.hidden = true; return; }
    const w0 = bar.hidden ? 0 : bar.getBoundingClientRect().width;
    bar.className = "sel-bar" + (state === "ok" ? " ok" : state === "err" ? " err" : "");
    if (state === "ok") bar.innerHTML = `<span class="sb-t">${esc(msg)}</span>`;
    else if (state === "err") bar.innerHTML = `<span class="sb-t">${esc(msg)}</span><button type="button" class="sb-x" data-sel="dismiss" title="Dismiss" aria-label="Dismiss">×</button>`;
    else bar.innerHTML = `<span class="sb-n">${n} selected</span>` +
      `<button type="button" class="sb-copy" data-sel="copy" title="Copy to the clipboard, then paste in Visio (Ctrl+C)"${state === "busy" ? " disabled" : ""}>${state === "busy" ? "Copying…" : "Copy"} <span class="sb-k">Ctrl+C</span></button>` +
      `<button type="button" class="sb-x" data-sel="clear" title="Clear the selection (Esc)" aria-label="Clear the selection">×</button>`;
    bar.hidden = false;
    if (anim && w0) {   // the bar resizes to its new text rather than jumping
      const w1 = bar.getBoundingClientRect().width;
      if (Math.abs(w1 - w0) > 1) bar.animate([{ width: w0 + "px" }, { width: w1 + "px" }], { duration: 180, easing: "cubic-bezier(.16,1,.3,1)" });
    }
    if (state === "ok") fadeT = setTimeout(() => {
      const a = bar.animate([{ opacity: 1 }, { opacity: 0 }], { duration: 220, easing: "ease-out" });
      a.onfinish = () => { if (state === "ok") { state = "idle"; quiet = sig(); paintBar(); } };
    }, 1100);
  }

  /* ---- copying ---- */
  async function copy() {
    if (!sel.length || state === "busy") return;
    const key = cur.key, ids = sel.slice(), s0 = sig();
    state = "busy"; paintBar();
    let r = null, body = null;
    try {
      r = await fetch("/api/copy-shapes", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ sheet: key, shapes: ids }) });
      body = await r.json().catch(() => null);
    } catch (_) {}
    if (cur.key !== key) { state = "idle"; return; }
    if (body && body.ok) {
      const n = (body.copied || []).length;
      state = "ok"; msg = `${n} shape${n === 1 ? "" : "s"} copied` + (body.note ? " · " + body.note : "");
    } else {
      state = "err"; msg = body && body.error ? (ERRS[body.error] || "Copy failed: " + body.error) + (body.note ? " · " + body.note : "")
        : r ? `Copy failed (HTTP ${r.status})` : "Copy failed: the server didn't answer";
    }
    quiet = "";
    if (sig() !== s0 && state === "ok") state = "idle";   // the selection changed while copying: show it instead
    paintBar(true);
  }

  /* ---- the right-click menu ---- */
  function openMenu(hit, e) {
    if (!cur.key || !D) return;
    const id = hit && hit.el ? topId(hit.el) : null, A = allIds(), all = A.length && A.every(x => sel.includes(x));
    const item = (act, label, key, off) => `<button type="button" role="menuitem" data-sel="${act}"${off ? " disabled" : ""}><span>${label}</span><span class="sm-k">${key}</span></button>`;
    const rows = [item("copy", sel.length > 1 ? `Copy ${sel.length} shapes` : "Copy", "Ctrl+C", !sel.length),
      item("all", all ? "Deselect all" : "Select all", "Ctrl+A", !A.length)];
    if (copyable(id)) rows.push(item("toggle", sel.includes(id) ? "Remove from selection" : "Add to selection", "Shift+click"));
    rows.push(item("clear", "Clear selection", "Esc", !sel.length));
    if (!menu) {
      menu = document.createElement("div"); menu.className = "sel-menu"; menu.setAttribute("role", "menu");
      menu.addEventListener("pointerdown", ev => ev.stopPropagation());
      menu.addEventListener("click", onBarClick);
      V.el.append(menu);
    }
    menu.dataset.id = id || "";
    menu.innerHTML = rows.join("");
    menu.hidden = false;
    const r = V.el.getBoundingClientRect(), mw = menu.offsetWidth, mh = menu.offsetHeight;
    menu.style.left = Math.max(4, Math.min(e.clientX - r.left, r.width - mw - 4)) + "px";
    menu.style.top = Math.max(4, Math.min(e.clientY - r.top, r.height - mh - 4)) + "px";
    const first = menu.querySelector("button:not([disabled])"); if (first) first.focus({ preventScroll: true });
  }
  function closeMenu() { if (menu && !menu.hidden) { menu.hidden = true; if (menu.contains(document.activeElement)) V.el.focus({ preventScroll: true }); } }
  function onBarClick(e) {
    const b = e.target.closest("[data-sel]"); if (!b || b.disabled) return;
    const id = menu && menu.dataset.id;
    closeMenu();
    ({ copy, clear, all: allOrNone, toggle: () => toggle(id), dismiss: () => { state = "idle"; quiet = sig(); paintBar(); } })[b.dataset.sel]();
  }

  /* ---- hooks ---- */
  function attach(view, ctx) {
    V = view; C = ctx;
    bar = document.createElement("div");
    bar.className = "sel-bar"; bar.hidden = true; bar.setAttribute("role", "status");
    bar.addEventListener("pointerdown", e => e.stopPropagation());   // keep the stage's pan from capturing bar clicks
    bar.addEventListener("dblclick", e => e.stopPropagation());
    bar.addEventListener("click", onBarClick);
    (V.dock || V.el).prepend(bar);   // above the mate bar when both show
    const prev = V.opts.onShapeClick;
    V.opts.onShapeClick = (hit, e) => { onClick(hit, e); if (prev) prev(hit, e); };
    V.opts.onMarquee = onMarquee;
    V.opts.onMenu = openMenu;
    document.addEventListener("pointerdown", e => { if (menu && !menu.hidden && !menu.contains(e.target)) closeMenu(); }, true);
    V.el.addEventListener("wheel", closeMenu, { passive: true });
    // registered before the app's own keys, so Esc clears a selection before it goes up a level
    document.addEventListener("keydown", e => {
      if (!V.el.isConnected || !cur.key) return;
      if (menu && !menu.hidden) {
        if (e.key === "Escape") { e.preventDefault(); e.stopImmediatePropagation(); closeMenu(); return; }
        if (e.key === "ArrowDown" || e.key === "ArrowUp") {
          e.preventDefault(); e.stopImmediatePropagation();
          const B = [...menu.querySelectorAll("button:not([disabled])")], i = B.indexOf(document.activeElement);
          if (B.length) B[(i + (e.key === "ArrowDown" ? 1 : B.length - 1)) % B.length].focus();
          return;
        }
      }
      if (/^(INPUT|TEXTAREA|SELECT)$/.test(e.target.tagName) || e.target.isContentEditable) return;
      if (mod(e) && !e.shiftKey && (e.key === "a" || e.key === "A")) { if (!D) return; e.preventDefault(); allOrNone(); }
      else if (mod(e) && !e.shiftKey && (e.key === "c" || e.key === "C")) {
        if (String(getSelection()).trim() || !sel.length) return;   // selected text copies as text
        e.preventDefault(); copy();
      }
      else if (e.key === "Escape" && !mod(e) && !e.shiftKey && !e.altKey && sel.length && !document.fullscreenElement) {
        e.preventDefault(); e.stopImmediatePropagation(); clear();
      }
    });
  }
  async function sheet(id, key) {
    if (!V) return;
    const same = id === cur.id && key === cur.key;
    if (!same || V.svg !== cur.svg) { geo = {}; closeMenu(); }
    if (!same) { sel = []; state = "idle"; msg = ""; quiet = ""; }
    if (id !== cur.id) D = null;   // a re-render of the same job keeps its shapes file: no gap where clicks do nothing
    cur = { id, key, svg: V.svg };
    try { D = await C.shapes(id) || null; } catch (_) { D = null; }
    if (cur.key !== key) return;
    if (!same && C.onChange) C.onChange();
    sel = sel.filter(copyable);
    paint();
  }

  window.Select = { attach, sheet, has: id => sel.includes(String(id)), wasRemoved: () => removed };
})();
