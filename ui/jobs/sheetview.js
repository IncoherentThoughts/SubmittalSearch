/* SheetView: one rendered sheet SVG in a pan / zoom stage, with an overlay for boxes.
 * Shared by the Jobs viewer, field examples, and next: jump to mate (#4) and search highlighting (#7).
 *
 *   const v = new SheetView(hostEl, {onShapeClick(hit, event)});
 *   await v.load(url)           fetch + show one sheet (only that sheet); resolves false if it failed or was superseded
 *   v.fit(anim)  v.zoomTo([x,y,w,h], frac)  v.zoomBy(f)  v.fullscreen()
 *                               zoomTo, zoomBy and fit(true) ease to the new view (--t-zoom); wheel, drag and pinch follow at once
 *                               wheel zooms, Shift+wheel scrolls sideways, Ctrl+wheel zooms; a left drag pans
 *                               (wheel zoom off: the wheel scrolls up / down, as in Visio)
 *   v.boxes(list, name, keep)   outline boxes around sheet-unit boxes: {b:[x,y,w,h], cls, color, pad, dash}
 *                               keep: the same boxes already drawn stay as they are (a re-render doesn't pulse them again)
 *   v.veil(list, strength)      dim everything outside the given boxes under the page colour (search hits)
 *   v.shapeBox(id)              [x,y,w,h] of the shape whose data-s (or data-m) is id, in sheet units
 * Highlights never restyle the drawing itself: they are outlines on the overlay, drawn in screen pixels (padding,
 * corner, stroke and dash stay the same size at any zoom; --zs = 1 / scale), so they stay fine when zoomed in.
 *   v.view() / v.setView(s, anim)  pan / zoom state, to come back to (mate Back eases there)
 *   v.dock                      bottom-left bar dock inside the stage (mate bar, selection bar), stacked upwards
 *   v.toSheet(clientX, clientY) a pointer position in sheet units
 * Grid lines: SystemDraw's on-screen grid, drawn under the sheet on a canvas (see _grid). One setting for every view:
 *   SheetView.grid() / SheetView.setGrid(on)   on by default; kept in localStorage, so it holds on every sheet and tab
 * Wheel zoom: SheetView.wheelZoom() / SheetView.setWheelZoom(on), the same way (on by default)
 * Pointer: a left click calls opts.onShapeClick(hit, e) (Shift+click without moving too: e.shiftKey); a right drag
 * draws a box and calls opts.onMarquee([x,y,w,h] in sheet units, e); a right click without moving calls
 * opts.onMenu(hit, e). The browser's own context menu never shows on the stage.
 * Shape ids: the slimmed SVGs keep Visio ids as data-s (shape) / data-m (master).
 */
(function () {
  "use strict";
  const NS = "http://www.w3.org/2000/svg";
  const sid = g => g.getAttribute("data-s") || g.getAttribute("data-m");
  const GRID_KEY = "sj-vgrid", GRID_MIN = 12;   // grid setting (localStorage); smallest grid gap, screen pixels
  const readGrid = () => { try { return JSON.parse(localStorage.getItem(GRID_KEY)) !== false; } catch (_) { return true; } };
  let GRID = readGrid();
  const VIEWS = new Set();
  const showGrid = on => {
    GRID = on;
    for (const v of VIEWS) v._grid();
    for (const b of document.querySelectorAll('[data-act="vgrid"]')) b.setAttribute("aria-pressed", String(on));
  };
  /* Wheel zoom: on (the default), the plain wheel zooms at the pointer and Shift+wheel scrolls sideways; off, the wheel
   * scrolls as in Visio. Ctrl+wheel zooms either way (a touchpad pinch arrives as Ctrl+wheel). One setting, like the grid. */
  const WZ_KEY = "sj-wheelzoom";
  const readWZ = () => { try { return JSON.parse(localStorage.getItem(WZ_KEY)) !== false; } catch (_) { return true; } };
  let WZ = readWZ();
  const showWZ = on => {
    WZ = on;
    for (const b of document.querySelectorAll('[data-act="wzoom"]')) b.setAttribute("aria-pressed", String(on));
  };
  window.addEventListener("storage", e => {   // turned on / off in another tab
    if (e.key === GRID_KEY) showGrid(readGrid());
    else if (e.key === WZ_KEY) showWZ(readWZ());
  });

  class SheetView {
    constructor(host, opts = {}) {
      this.opts = opts;
      this.el = document.createElement("div");
      this.el.className = "sv-stage";
      this.el.tabIndex = -1;
      this.el.innerHTML = '<canvas class="sv-grid" hidden></canvas><div class="sv-pz"><div class="sv-sheet"></div></div><div class="sv-msg" hidden></div><div class="sv-marq" hidden></div><div class="sv-dock"></div>';
      this.cv = this.el.children[0];
      this.pz = this.el.children[1];
      this.sheet = this.pz.firstChild;
      this.msg = this.el.children[2];
      this.marq = this.el.children[3];
      this.dock = this.el.children[4];
      this.ov = document.createElementNS(NS, "svg");
      this.ov.setAttribute("class", "sv-ov");
      this.pz.append(this.ov);
      this.svg = null; this.url = null; this.vw = 0; this.vh = 0;
      this.s = 1; this.x = 0; this.y = 0; this.fitS = 1; this._seq = 0; this._layers = {};
      host.append(this.el);
      VIEWS.add(this);
      this._wire();
    }

    /* ---- loading ---- */
    async load(url) {
      if (url === this.url && this.svg) return true;
      const seq = ++this._seq;
      this.url = url; this.svg = null; this.vw = 0;
      this.sheet.innerHTML = ""; this.clear(); this._grid();
      this._msg("Loading…");
      let txt = "";
      try { const r = await fetch(url); if (r.ok) txt = await r.text(); } catch (_) {}
      if (seq !== this._seq) return false;
      if (!txt) { this._msg("Could not load this sheet."); return false; }
      this.sheet.innerHTML = txt;
      const svg = this.sheet.querySelector("svg");
      if (!svg) { this._msg("Could not read this sheet."); return false; }
      const vb = (svg.getAttribute("viewBox") || "0 0 1224 792").split(/[\s,]+/).map(Number);
      this.vb = vb; this.vw = vb[2]; this.vh = vb[3];
      const wi = /^([\d.]+)in$/.exec(svg.getAttribute("width") || "");
      this.upi = wi && +wi[1] ? vb[2] / +wi[1] : 72;   // sheet units an inch, for the grid (Visio exports width="17in")
      svg.setAttribute("width", this.vw); svg.setAttribute("height", this.vh);
      this.ov.setAttribute("viewBox", vb.join(" "));
      this.ov.setAttribute("width", this.vw); this.ov.setAttribute("height", this.vh);
      this.svg = svg;
      this._msg("");
      this.fit();
      // a new sheet fades in rather than popping (opacity only, so reduced motion keeps it)
      this.sheet.animate([{ opacity: 0 }, { opacity: 1 }], { duration: 160, easing: "cubic-bezier(.16,1,.3,1)" });
      return true;
    }
    _msg(t) { this.msg.textContent = t; this.msg.hidden = !t; }

    /* ---- view ---- */
    _apply(anim) {
      const pz = this.pz;
      pz.style.transition = anim ? "transform var(--t-zoom,240ms) var(--ease,ease-out)" : "";   // shell.css › motion
      pz.style.transform = `translate(${this.x}px,${this.y}px) scale(${this.s})`;
      this.ov.style.setProperty("--zs", 1 / this.s);   // overlay CSS: calc(var(--zs) * Npx) = N screen pixels
      // promote while moving (smooth), drop afterwards so the drawing re-rasterises crisp at the new scale
      pz.style.willChange = "transform";
      clearTimeout(this._wc);
      this._wc = setTimeout(() => { pz.style.willChange = ""; }, anim ? 400 : 160);
      this._grid();
      if (anim) this._gridFollow();
      if (this.opts.onView) this.opts.onView(this);
    }

    /* ---- grid lines, as SystemDraw shows them in Visio ----
     * SystemDraw pages keep Visio's variable grid (Ruler & Grid: XGridDensity / YGridDensity 8 = Fine, minimum spacing
     * 0, origin at the page's lower-left corner, drawing scale 1:1 in inches). A variable grid changes its spacing with
     * zoom so the lines stay about the same distance apart on screen: here the spacing is the smallest power-of-two
     * step of an inch (… 1/8, 1/4, 1/2, 1, 2 …) at least GRID_MIN screen pixels apart, with every 4th line a stronger
     * major line, counted from the lower-left corner. Lines are 1 device pixel at any zoom, on the white page under the
     * drawing (its own background turns transparent while the grid shows); never printed into the sheet itself. */
    _grid(m) {
      const c = this.cv, on = GRID && !!this.svg && this.vw > 0;
      this.el.classList.toggle("grid", on);
      c.hidden = !on;
      if (!on) return;
      const W = this.el.clientWidth, H = this.el.clientHeight, dpr = window.devicePixelRatio || 1;
      const cw = Math.max(1, Math.round(W * dpr)), ch = Math.max(1, Math.round(H * dpr));
      if (c.width !== cw || c.height !== ch) { c.width = cw; c.height = ch; }
      const [s, x, y] = m || [this.s, this.x, this.y];
      const ctx = c.getContext("2d");
      ctx.setTransform(1, 0, 0, 1, 0, 0); ctx.clearRect(0, 0, cw, ch);
      // the page, in device pixels
      const L = x * dpr, T = y * dpr, R = (x + this.vw * s) * dpr, B = (y + this.vh * s) * dpr;
      ctx.fillStyle = "#fff"; ctx.fillRect(L, T, R - L, B - T);
      const ppi = this.upi * s * dpr;   // device pixels an inch
      const step = 2 ** Math.ceil(Math.log2(GRID_MIN * dpr / ppi)), d = step * ppi;   // inches, device pixels
      if (!(d > 0) || !isFinite(d)) return;
      const x0 = Math.max(L, 0), x1 = Math.min(R, cw), y0 = Math.max(T, 0), y1 = Math.min(B, ch);
      if (x1 <= x0 || y1 <= y0) return;
      const minor = new Path2D(), major = new Path2D(), px = v => Math.round(v) + 0.5;
      for (let i = Math.max(0, Math.ceil((x0 - L) / d)), n = Math.floor((x1 - L) / d + 1e-6); i <= n; i++) {
        const v = px(L + i * d); (i % 4 ? minor : major).moveTo(v, y0); (i % 4 ? minor : major).lineTo(v, y1);
      }
      for (let j = Math.max(0, Math.ceil((B - y1) / d)), n = Math.floor((B - y0) / d + 1e-6); j <= n; j++) {   // up from the bottom edge
        const v = px(B - j * d); (j % 4 ? minor : major).moveTo(x0, v); (j % 4 ? minor : major).lineTo(x1, v);
      }
      ctx.lineWidth = 1;
      ctx.strokeStyle = "rgba(0,0,0,.075)"; ctx.stroke(minor);
      ctx.strokeStyle = "rgba(0,0,0,.16)"; ctx.stroke(major);
    }
    _gridFollow() {   // an eased zoom: follow the sheet's transform as it moves, so the grid never lags behind
      cancelAnimationFrame(this._gf);
      const end = performance.now() + 450, tick = () => {
        if (!GRID || !this.svg) return;
        const t = getComputedStyle(this.pz).transform, m = t && t !== "none" ? new DOMMatrix(t) : null;
        this._grid(m ? [m.a, m.e, m.f] : null);
        if (performance.now() < end) this._gf = requestAnimationFrame(tick); else this._grid();
      };
      this._gf = requestAnimationFrame(tick);
    }
    fit(anim) {
      const r = this.el.getBoundingClientRect();
      if (!this.vw || !r.width || !r.height) return;
      const pad = 16;
      this.fitS = this.s = Math.min((r.width - 2 * pad) / this.vw, (r.height - 2 * pad) / this.vh);
      this.x = (r.width - this.vw * this.s) / 2; this.y = (r.height - this.vh * this.s) / 2;
      this._apply(anim);
    }
    isFit() { return Math.abs(this.s - this.fitS) < 1e-6; }
    zoomAt(f, cx, cy, anim) {
      const ns = Math.min(Math.max(this.s * f, this.fitS * 0.5), this.fitS * 24);
      f = ns / this.s; this.x = cx - (cx - this.x) * f; this.y = cy - (cy - this.y) * f; this.s = ns; this._apply(anim);
    }
    zoomBy(f) { const r = this.el.getBoundingClientRect(); this.zoomAt(f, r.width / 2, r.height / 2, true); }
    zoomTo(b, frac = 0.35) {
      const r = this.el.getBoundingClientRect(); if (!this.vw) return;
      const [x, y, w, h] = b;
      const s = Math.min(Math.max(Math.min(r.width * frac / Math.max(w, 60), r.height * frac / Math.max(h, 40)), this.fitS), this.fitS * 8);
      this.s = s; this.x = r.width / 2 - (x - this.vb[0] + w / 2) * s; this.y = r.height / 2 - (y - this.vb[1] + h / 2) * s;
      this._apply(true);
    }
    view() { return { s: this.s, x: this.x, y: this.y }; }
    setView(v, anim) { Object.assign(this, v); this._apply(anim); }
    fullscreen() {
      if (document.fullscreenElement) document.exitFullscreen();
      else if (this.el.requestFullscreen) this.el.requestFullscreen().then(() => setTimeout(() => this.fit(), 60), () => {});
    }

    /* ---- shapes ---- */
    findShape(id) { return this.svg && this.svg.querySelector(`[data-s="${CSS.escape(String(id))}"]`); }
    bboxOf(el) {   // element box in sheet (viewBox) units, through any transforms
      let b; try { b = el.getBBox(); } catch (_) { return null; }
      const m = this.svg.getScreenCTM().inverse().multiply(el.getScreenCTM());
      const P = [[b.x, b.y], [b.x + b.width, b.y], [b.x, b.y + b.height], [b.x + b.width, b.y + b.height]]
        .map(([x, y]) => new DOMPoint(x, y).matrixTransform(m));
      const xs = P.map(p => p.x), ys = P.map(p => p.y);
      return [Math.min(...xs), Math.min(...ys), Math.max(...xs) - Math.min(...xs), Math.max(...ys) - Math.min(...ys)];
    }
    shapeBox(id) { const g = this.findShape(id); return g ? this.bboxOf(g) : null; }
    toSheet(cx, cy) {
      const r = this.el.getBoundingClientRect(), vb = this.vb || [0, 0];
      return [(cx - r.left - this.x) / this.s + vb[0], (cy - r.top - this.y) / this.s + vb[1]];
    }
    shapeAt(e) {   // innermost shape group under a pointer event: {id, el}
      if (!this.svg) return null;
      let g = document.elementFromPoint(e.clientX, e.clientY);
      if (!g || !this.svg.contains(g)) return null;
      g = g.closest("[data-s],[data-m]");
      return g && this.svg.contains(g) ? { id: sid(g), el: g } : null;
    }

    /* ---- overlay: named layers so search, mates and examples can draw independently ---- */
    layer(name) {
      let g = this._layers[name];
      if (!g) { g = document.createElementNS(NS, "g"); g.setAttribute("class", "sv-l-" + name); this.ov.append(g); this._layers[name] = g; }
      return g;
    }
    clear(name) {
      if (name) { const g = this._layers[name]; if (g) g.innerHTML = ""; return; }
      this.ov.innerHTML = ""; this._layers = {};
    }
    boxes(list, name = "boxes", keep = false) {
      const g = this.layer(name), sig = JSON.stringify(list);
      if (keep && g.firstChild && g.dataset.sig === sig) return;
      g.innerHTML = ""; g.dataset.sig = sig;
      for (const x of list) {
        const r = document.createElementNS(NS, "rect");
        this._frame(r, x.b, x.pad ?? 3);
        r.setAttribute("class", "sv-box " + (x.cls || ""));
        if (x.color) r.style.setProperty("--c", x.color);
        if (x.dash) r.classList.add("dash");
        g.append(r);
      }
    }
    _frame(r, [a, b, c, d], p) {   // sheet-unit box grown by p screen pixels, corner 2 screen pixels
      for (const [k, v] of [["x", a], ["y", b], ["width", c], ["height", d]]) r.setAttribute(k, v);   // fallback: unpadded
      const z = n => `var(--zs,1) * ${n}px`;
      r.style.cssText = `x:calc(${a}px - ${z(p)});y:calc(${b}px - ${z(p)});width:calc(${c}px + ${z(2 * p)});height:calc(${d}px + ${z(2 * p)});rx:calc(${z(2)})`;
    }
    veil(list, strength = 0.5, name = "veil") {
      const g = this.layer(name); g.innerHTML = "";
      if (!list.length) return;
      const id = "sv-m-" + Math.random().toString(36).slice(2, 8), big = 'x="-99999" y="-99999" width="299999" height="299999"';
      g.innerHTML = `<defs><mask id="${id}"><rect ${big} fill="#fff"/></mask></defs><rect ${big} class="sv-veil" fill-opacity="${strength}" mask="url(#${id})"/>`;
      const m = g.querySelector("mask");
      for (const x of list) { const r = document.createElementNS(NS, "rect"); this._frame(r, x.b, x.pad ?? 3); r.setAttribute("fill", "#000"); m.append(r); }
      this.ov.prepend(g);
    }

    /* ---- input ---- */
    /* Text: a drag always pans and never selects (the stage is user-select:none and pointerdown is
     * cancelled, so the browser starts no native selection or text drag). Hold Shift to select text:
     * .sel turns selection back on, Shift+drag selects, Shift+double-click selects a word. */
    /* Cursor: Windows "hide pointer while typing" hides the mouse pointer on each key press while a text
     * box has focus, and only a real mouse move shows it again; wheel events don't. After Enter / n in the
     * search box, wheel-zooming the sheet left the pointer hidden. Wheel and press on the sheet now move
     * focus to the stage, so later keys (n, +, arrows) no longer go to a text box and no longer hide it. */
    _takeFocus() {
      const a = document.activeElement;
      if (a && a !== this.el && (a.isContentEditable || /^(INPUT|TEXTAREA|SELECT)$/.test(a.tagName))) this.el.focus({ preventScroll: true });
    }
    _wire() {
      const el = this.el; let d = null; const pts = new Map(); let pinch = null;
      let rd = null;   // a right-button press: a drag draws a selection box, a click opens the menu
      let sh = null;   // a Shift press: without movement it is a Shift+click on a shape, not a text selection
      el.addEventListener("contextmenu", e => e.preventDefault());
      const sel = on => el.classList.toggle("sel", on);
      document.addEventListener("keydown", e => { if (e.key === "Shift") sel(true); });
      document.addEventListener("keyup", e => { if (e.key === "Shift") sel(false); });
      window.addEventListener("blur", () => sel(false));
      el.addEventListener("pointerenter", e => sel(e.shiftKey));
      el.addEventListener("dragstart", e => e.preventDefault());
      /* Wheel: with wheel zoom on (SheetView.wheelZoom), the wheel zooms at the pointer and Shift+wheel scrolls
       * sideways; off, as in Visio, the wheel scrolls up / down and Shift+wheel sideways. Ctrl+wheel zooms at the
       * pointer either way (a touchpad pinch arrives as Ctrl+wheel too) and never zooms the browser page here. */
      el.addEventListener("wheel", e => {
        e.preventDefault(); this._takeFocus();
        const u = e.deltaMode === 1 ? 33 : e.deltaMode === 2 ? 400 : 1, dx = e.deltaX * u, dy = e.deltaY * u;
        if (e.ctrlKey || e.metaKey || (WZ && !e.shiftKey && Math.abs(dy) >= Math.abs(dx))) {
          const r = el.getBoundingClientRect();
          this.zoomAt(Math.exp(-(dy || dx) * 0.0015), e.clientX - r.left, e.clientY - r.top);
          return;
        }
        if (e.shiftKey && !dx) { this.x -= dy; } else { this.x -= dx; this.y -= dy; }   // Shift+wheel: some browsers send it as deltaY
        this._apply();
      }, { passive: false });
      el.addEventListener("pointerdown", e => {
        if (e.button === 2 && e.pointerType === "mouse" && !pts.size) {
          if (e.target.closest(".sv-dock,.sel-menu")) return;
          e.preventDefault(); el.focus({ preventScroll: true });
          try { el.setPointerCapture(e.pointerId); } catch (_) {} rd = { id: e.pointerId, x: e.clientX, y: e.clientY, moved: false };
          return;
        }
        if (e.button) return;
        if (e.shiftKey && e.pointerType === "mouse") {   // native text selection, starting here (not
          sel(true); if (e.detail <= 1) getSelection().removeAllRanges();   // extended from an old one)
          sh = { x: e.clientX, y: e.clientY };
          return;
        }
        e.preventDefault(); sel(false);   // no native selection / text drag; focus by hand instead
        el.focus({ preventScroll: true }); getSelection().removeAllRanges();
        el.setPointerCapture(e.pointerId); pts.set(e.pointerId, { x: e.clientX, y: e.clientY });
        if (pts.size === 1) d = { x: e.clientX, y: e.clientY, ox: this.x, oy: this.y, moved: false };
        else { d = null; pinch = this._pinch(pts); }
      });
      el.addEventListener("pointermove", e => {
        if (rd && e.pointerId === rd.id) {
          if (!(e.buttons & 2)) { rdEnd(e); return; }
          if (!rd.moved && Math.abs(e.clientX - rd.x) + Math.abs(e.clientY - rd.y) > 4) { rd.moved = true; this.marq.hidden = false; }
          if (rd.moved) {
            const r = el.getBoundingClientRect(), x0 = Math.min(rd.x, e.clientX), y0 = Math.min(rd.y, e.clientY);
            Object.assign(this.marq.style, { left: x0 - r.left + "px", top: y0 - r.top + "px",
              width: Math.abs(e.clientX - rd.x) + "px", height: Math.abs(e.clientY - rd.y) + "px" });
          }
          return;
        }
        if (!e.buttons) sel(e.shiftKey);   // keep .sel in step with Shift (keyup may have gone elsewhere)
        if (!pts.has(e.pointerId)) return;
        if (e.pointerType === "mouse" && !(e.buttons & 1)) { end(e); return; }   // button released where we never heard it
        pts.set(e.pointerId, { x: e.clientX, y: e.clientY });
        if (pts.size > 1) {
          const q = this._pinch(pts), r = el.getBoundingClientRect();
          if (pinch && q) { this.x += q.x - pinch.x; this.y += q.y - pinch.y; this.zoomAt(q.d / pinch.d, q.x - r.left, q.y - r.top); }
          pinch = q; return;
        }
        if (!d) return;
        const dx = e.clientX - d.x, dy = e.clientY - d.y;
        if (!d.moved && Math.abs(dx) + Math.abs(dy) > 4) { d.moved = true; el.classList.add("drag"); }
        if (d.moved) { this.x = d.ox + dx; this.y = d.oy + dy; this._apply(); }
      });
      const end = e => {
        if (!pts.delete(e.pointerId)) return null;
        pinch = pts.size > 1 ? this._pinch(pts) : null;
        const was = d; d = null; el.classList.remove("drag");
        if (el.hasPointerCapture(e.pointerId)) el.releasePointerCapture(e.pointerId);
        return was;
      };
      const rdEnd = (e, up) => {
        const was = rd; rd = null; this.marq.hidden = true;
        if (el.hasPointerCapture(e.pointerId)) el.releasePointerCapture(e.pointerId);
        if (!was || !up) return;
        if (was.moved) {
          const [ax, ay] = this.toSheet(was.x, was.y), [bx, by] = this.toSheet(e.clientX, e.clientY);
          if (this.opts.onMarquee) this.opts.onMarquee([Math.min(ax, bx), Math.min(ay, by), Math.abs(bx - ax), Math.abs(by - ay)], e);
        } else if (this.opts.onMenu) this.opts.onMenu(this.shapeAt(e), e);
      };
      const up = e => {
        if (rd && e.pointerId === rd.id) { rdEnd(e, e.type === "pointerup"); return; }
        if (sh) {   // Shift+click: no movement and no text selected
          const was = sh; sh = null;
          if (e.type === "pointerup" && e.shiftKey && Math.abs(e.clientX - was.x) + Math.abs(e.clientY - was.y) <= 4 &&
              !String(getSelection()).trim() && this.opts.onShapeClick) this.opts.onShapeClick(this.shapeAt(e), e);
          return;
        }
        const was = end(e);
        if (was && !was.moved && e.type === "pointerup" && this.opts.onShapeClick) this.opts.onShapeClick(this.shapeAt(e), e);
      };
      el.addEventListener("pointerup", up); el.addEventListener("pointercancel", up);
      el.addEventListener("lostpointercapture", e => { if (rd && e.pointerId === rd.id) rdEnd(e); else end(e); });   // capture lost without an up: don't stay stuck in a drag
      el.addEventListener("dblclick", e => {
        if (e.shiftKey) return;   // Shift+double-click selects a word
        const r = el.getBoundingClientRect();
        if (this.isFit()) this.zoomAt(2.5, e.clientX - r.left, e.clientY - r.top, true); else this.fit(true);
      });
      new ResizeObserver(() => { if (this.isFit()) this.fit(); else this._grid(); }).observe(el);
      document.addEventListener("fullscreenchange", () => setTimeout(() => this.fit(), 60));
    }
    _pinch(pts) {
      const [a, b] = [...pts.values()]; if (!b) return null;
      return { d: Math.hypot(a.x - b.x, a.y - b.y) || 1, x: (a.x + b.x) / 2, y: (a.y + b.y) / 2 };
    }
  }
  SheetView.grid = () => GRID;
  SheetView.setGrid = on => { on = !!on; try { localStorage.setItem(GRID_KEY, JSON.stringify(on)); } catch (_) {} showGrid(on); };
  SheetView.wheelZoom = () => WZ;
  SheetView.setWheelZoom = on => { on = !!on; try { localStorage.setItem(WZ_KEY, JSON.stringify(on)); } catch (_) {} showWZ(on); };
  window.SheetView = SheetView;
})();
