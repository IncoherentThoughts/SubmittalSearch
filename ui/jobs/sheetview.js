/* SheetView: one rendered sheet SVG in a pan / zoom stage, with an overlay for boxes.
 * Shared by the Jobs viewer, field examples, and next: jump to mate (#4) and search highlighting (#7).
 *
 *   const v = new SheetView(hostEl, {onShapeClick(hit, event)});
 *   await v.load(url)           fetch + show one sheet (only that sheet); resolves false if it failed or was superseded
 *   v.fit()  v.zoomTo([x,y,w,h], frac)  v.zoomBy(f)  v.fullscreen()
 *   v.boxes(list)               draw boxes in sheet units: {b:[x,y,w,h], cls, color, fill, pad, dash}
 *   v.veil(list, strength)      dim everything outside the given boxes under the page colour (search hits)
 *   v.shapeBox(id)              [x,y,w,h] of the shape whose data-s (or data-m) is id, in sheet units
 *   v.strokeShape(id, color)    recolour a shape's own linework (cables)
 *   v.view() / v.setView(s)     pan / zoom state, to come back to (mate Back)
 * Shape ids: the slimmed SVGs keep Visio ids as data-s (shape) / data-m (master).
 */
(function () {
  "use strict";
  const NS = "http://www.w3.org/2000/svg";
  const sid = g => g.getAttribute("data-s") || g.getAttribute("data-m");

  class SheetView {
    constructor(host, opts = {}) {
      this.opts = opts;
      this.el = document.createElement("div");
      this.el.className = "sv-stage";
      this.el.tabIndex = -1;
      this.el.innerHTML = '<div class="sv-pz"><div class="sv-sheet"></div></div><div class="sv-msg" hidden></div>';
      this.pz = this.el.firstChild;
      this.sheet = this.pz.firstChild;
      this.msg = this.el.lastChild;
      this.ov = document.createElementNS(NS, "svg");
      this.ov.setAttribute("class", "sv-ov");
      this.pz.append(this.ov);
      this.svg = null; this.url = null; this.vw = 0; this.vh = 0;
      this.s = 1; this.x = 0; this.y = 0; this.fitS = 1; this._seq = 0; this._layers = {};
      host.append(this.el);
      this._wire();
    }

    /* ---- loading ---- */
    async load(url) {
      if (url === this.url && this.svg) return true;
      const seq = ++this._seq;
      this.url = url; this.svg = null; this.vw = 0;
      this.sheet.innerHTML = ""; this.clear();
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
      svg.setAttribute("width", this.vw); svg.setAttribute("height", this.vh);
      this.ov.setAttribute("viewBox", vb.join(" "));
      this.ov.setAttribute("width", this.vw); this.ov.setAttribute("height", this.vh);
      this.svg = svg;
      this._msg("");
      this.fit();
      return true;
    }
    _msg(t) { this.msg.textContent = t; this.msg.hidden = !t; }

    /* ---- view ---- */
    _apply(anim) {
      const pz = this.pz;
      pz.style.transition = anim ? "transform .3s ease" : "";
      pz.style.transform = `translate(${this.x}px,${this.y}px) scale(${this.s})`;
      this.ov.style.setProperty("--zs", 1 / this.s);   // overlay CSS: calc(var(--zs) * Npx) = N screen pixels
      // promote while moving (smooth), drop afterwards so the drawing re-rasterises crisp at the new scale
      pz.style.willChange = "transform";
      clearTimeout(this._wc);
      this._wc = setTimeout(() => { pz.style.willChange = ""; }, anim ? 400 : 160);
      if (this.opts.onView) this.opts.onView(this);
    }
    fit() {
      const r = this.el.getBoundingClientRect();
      if (!this.vw || !r.width || !r.height) return;
      const pad = 16;
      this.fitS = this.s = Math.min((r.width - 2 * pad) / this.vw, (r.height - 2 * pad) / this.vh);
      this.x = (r.width - this.vw * this.s) / 2; this.y = (r.height - this.vh * this.s) / 2;
      this._apply();
    }
    isFit() { return Math.abs(this.s - this.fitS) < 1e-6; }
    zoomAt(f, cx, cy) {
      const ns = Math.min(Math.max(this.s * f, this.fitS * 0.5), this.fitS * 24);
      f = ns / this.s; this.x = cx - (cx - this.x) * f; this.y = cy - (cy - this.y) * f; this.s = ns; this._apply();
    }
    zoomBy(f) { const r = this.el.getBoundingClientRect(); this.zoomAt(f, r.width / 2, r.height / 2); }
    zoomTo(b, frac = 0.35) {
      const r = this.el.getBoundingClientRect(); if (!this.vw) return;
      const [x, y, w, h] = b;
      const s = Math.min(Math.max(Math.min(r.width * frac / Math.max(w, 60), r.height * frac / Math.max(h, 40)), this.fitS), this.fitS * 8);
      this.s = s; this.x = r.width / 2 - (x - this.vb[0] + w / 2) * s; this.y = r.height / 2 - (y - this.vb[1] + h / 2) * s;
      this._apply(true);
    }
    view() { return { s: this.s, x: this.x, y: this.y }; }
    setView(v) { Object.assign(this, v); this._apply(); }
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
    shapeAt(e) {   // innermost shape group under a pointer event: {id, el}
      if (!this.svg) return null;
      let g = document.elementFromPoint(e.clientX, e.clientY);
      if (!g || !this.svg.contains(g)) return null;
      g = g.closest("[data-s],[data-m]");
      return g && this.svg.contains(g) ? { id: sid(g), el: g } : null;
    }
    strokeShape(id, color, opts = {}) {
      const g = this.findShape(id); if (!g) return;
      g.querySelectorAll("path,line,polyline,polygon,rect,ellipse,circle").forEach(el => {
        const cs = getComputedStyle(el);
        if (cs.stroke === "none" || cs.visibility === "hidden") return;
        el.style.stroke = color; el.style.strokeWidth = Math.max(parseFloat(cs.strokeWidth) || 0, 0.9) + "px";
        if (opts.dash) { el.style.strokeDasharray = "3 2"; el.style.strokeOpacity = ".55"; }
      });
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
    boxes(list, name = "boxes") {
      const g = this.layer(name); g.innerHTML = "";
      for (const x of list) {
        const p = x.pad ?? 3, [a, b, c, d] = x.b, r = document.createElementNS(NS, "rect");
        r.setAttribute("x", a - p); r.setAttribute("y", b - p); r.setAttribute("width", c + 2 * p); r.setAttribute("height", d + 2 * p);
        r.setAttribute("rx", 2); r.setAttribute("class", "sv-box " + (x.cls || ""));
        if (x.color) r.style.setProperty("--c", x.color);
        if (x.fill) r.classList.add("fill");
        if (x.dash) r.classList.add("dash");
        g.append(r);
      }
    }
    veil(list, strength = 0.5, name = "veil") {
      const g = this.layer(name); g.innerHTML = "";
      if (!list.length) return;
      const id = "sv-m-" + Math.random().toString(36).slice(2, 8), P = 3, big = 'x="-99999" y="-99999" width="299999" height="299999"';
      g.innerHTML = `<defs><mask id="${id}"><rect ${big} fill="#fff"/>${list.map(x => { const [a, b, c, d] = x.b;
        return `<rect x="${a - P}" y="${b - P}" width="${c + 2 * P}" height="${d + 2 * P}" rx="2" fill="#000"/>`; }).join("")}</mask></defs>
        <rect ${big} class="sv-veil" fill-opacity="${strength}" mask="url(#${id})"/>`;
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
      const sel = on => el.classList.toggle("sel", on);
      document.addEventListener("keydown", e => { if (e.key === "Shift") sel(true); });
      document.addEventListener("keyup", e => { if (e.key === "Shift") sel(false); });
      window.addEventListener("blur", () => sel(false));
      el.addEventListener("pointerenter", e => sel(e.shiftKey));
      el.addEventListener("dragstart", e => e.preventDefault());
      el.addEventListener("wheel", e => {
        e.preventDefault(); this._takeFocus();
        const r = el.getBoundingClientRect(), dy = e.deltaY * (e.deltaMode === 1 ? 33 : e.deltaMode === 2 ? 400 : 1);
        this.zoomAt(Math.exp(-dy * 0.0015), e.clientX - r.left, e.clientY - r.top);
      }, { passive: false });
      el.addEventListener("pointerdown", e => {
        if (e.button) return;
        if (e.shiftKey && e.pointerType === "mouse") {   // native text selection, starting here (not
          sel(true); if (e.detail <= 1) getSelection().removeAllRanges();   // extended from an old one)
          return;
        }
        e.preventDefault(); sel(false);   // no native selection / text drag; focus by hand instead
        el.focus({ preventScroll: true }); getSelection().removeAllRanges();
        el.setPointerCapture(e.pointerId); pts.set(e.pointerId, { x: e.clientX, y: e.clientY });
        if (pts.size === 1) d = { x: e.clientX, y: e.clientY, ox: this.x, oy: this.y, moved: false };
        else { d = null; pinch = this._pinch(pts); }
      });
      el.addEventListener("pointermove", e => {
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
      const up = e => {
        const was = end(e);
        if (was && !was.moved && e.type === "pointerup" && this.opts.onShapeClick) this.opts.onShapeClick(this.shapeAt(e), e);
      };
      el.addEventListener("pointerup", up); el.addEventListener("pointercancel", up);
      el.addEventListener("lostpointercapture", end);   // capture lost without an up: don't stay stuck in a drag
      el.addEventListener("dblclick", e => {
        if (e.shiftKey) return;   // Shift+double-click selects a word
        const r = el.getBoundingClientRect();
        if (this.isFit()) this.zoomAt(2.5, e.clientX - r.left, e.clientY - r.top); else this.fit();
      });
      new ResizeObserver(() => { if (this.isFit()) this.fit(); }).observe(el);
      document.addEventListener("fullscreenchange", () => setTimeout(() => this.fit(), 60));
    }
    _pinch(pts) {
      const [a, b] = [...pts.values()]; if (!b) return null;
      return { d: Math.hypot(a.x - b.x, a.y - b.y) || 1, x: (a.x + b.x) / 2, y: (a.y + b.y) / 2 };
    }
  }
  window.SheetView = SheetView;
})();
