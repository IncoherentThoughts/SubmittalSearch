/* Guide frame (#8, DESIGN.md › UI › Guide), shared by every tab that has a Guide: a terse reference in the right-hand
 * Bento cell. Each tab writes only its content (ui/jobs/guide.js, ui/estimating/estimates/guide.js); this file is the
 * cell, its close button, opening and closing, and its keys. Load it after shell.js and before the tab's guide.js.
 *
 *   window.Guide = Shell.guide(h => `…content…`)   h = { k, row, key, sw, sec } builds the content:
 *     k("Esc")              a key as a faint square (<kbd>)
 *     row(example, text)    a search example and what it does
 *     key(keys, text)       one or more k()s and what they do
 *     sw(colour, text, cls) a colour swatch and what it marks
 *     sec(label, body)      a titled section
 *   The returned Guide has the hooks a tab's app.js calls (one line each):
 *     Guide.init({render})   app context
 *     Guide.cell()           the guide cell for the aside while open, else null (the aside keeps its usual cells)
 *     Guide.toggle()         open / close and re-render
 *     Guide.isOpen()         for aria-pressed on the openers (data-act="guide": the ? button by the search box and the
 *                            header's Guide link)
 *     Guide.key(e)           keydown outside inputs: true = handled (? toggles, Esc closes)
 * tests/test_guide.py checks, per tab, that every key its scripts bind is on its Guide and every key shown is bound. */
(function () {
  "use strict";
  const k = s => `<kbd>${s}</kbd>`;
  const row = (ex, txt) => `<div class="gd-row"><code>${ex}</code><span>${txt}</span></div>`;
  const key = (keys, txt) => `<div class="gd-row gd-key"><span class="gd-ks">${keys}</span><span>${txt}</span></div>`;
  const sw = (c, txt, cls = "") => `<div class="gd-row gd-col"><span class="gd-sw${cls}" style="--c:${c}"></span><span>${txt}</span></div>`;
  const sec = (lab, body) => `<section class="gd-sec"><h3 class="lab">${lab}</h3>${body}</section>`;
  const H = { k, row, key, sw, sec };

  function guide(content) {
    let A = null, open = false;
    const html = () => `<div class="cell gd scroll grow" id="guide" role="region" aria-label="Guide">
      <div class="ch gd-ch"><span class="lab" style="flex:1">Guide</span>${Shell.ib("x", "guide", "Close the guide (Esc)")}</div>
      <div class="gd-body">${content(H)}</div></div>`;
    function toggle() { open = !open; if (A) A.render(); }
    function keyHandler(e) {
      if (e.key === "?") { e.preventDefault(); toggle(); return true; }
      if (open && e.key === "Escape" && !document.fullscreenElement) { e.preventDefault(); toggle(); return true; }
      return false;
    }
    return { init(ctx) { A = ctx; }, cell: () => (open ? html() : null), toggle, isOpen: () => open, key: keyHandler };
  }

  Shell.guide = guide;
})();
