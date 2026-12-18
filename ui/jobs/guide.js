/* Guide (#8, DESIGN.md › UI › Guide): a terse reference in the right-hand Bento cell: search syntax with one example
 * each, highlight colours, keyboard shortcuts. Built from what the app does: query language in engine/README.md and
 * engine/search.py; keys in app.js, search.js, mates.js and select.js (tests/test_guide.py fails if a bound key is missing here,
 * or if a key shown here is bound nowhere).
 *
 * Opens from the ? button by the search box, the header's Guide link (both data-act="guide") and the ? key (not while
 * typing). Esc or ? closes it.
 *
 * Hooks app.js calls (one line each):
 *   Guide.init({render})   app context
 *   Guide.cell()           the guide cell for the aside while open, else null (the aside keeps its usual cells)
 *   Guide.toggle()         open / close and re-render
 *   Guide.isOpen()         for aria-pressed on the openers
 *   Guide.key(e)           keydown outside inputs: true = handled (? toggles, Esc closes)
 */
(function () {
  "use strict";
  let A = null, open = false;

  const k = s => `<kbd>${s}</kbd>`;
  const row = (ex, txt) => `<div class="gd-row"><code>${ex}</code><span>${txt}</span></div>`;
  const key = (keys, txt) => `<div class="gd-row gd-key"><span class="gd-ks">${keys}</span><span>${txt}</span></div>`;
  const sw = (c, txt, cls = "") => `<div class="gd-row gd-col"><span class="gd-sw${cls}" style="--c:${c}"></span><span>${txt}</span></div>`;
  const sec = (lab, body) => `<section class="gd-sec"><h3 class="lab">${lab}</h3>${body}</section>`;

  function html() {
    return `<div class="cell gd scroll grow" id="guide" role="region" aria-label="Guide">
      <div class="ch gd-ch"><span class="lab" style="flex:1">Guide</span><button class="ico" type="button" data-act="guide" aria-label="Close the guide (Esc)" title="Close the guide (Esc)"><svg viewBox="0 0 16 16" fill="none" stroke="currentColor" stroke-width="1.6" aria-hidden="true"><path d="m4 4 8 8M12 4l-8 8"/></svg></button></div>
      <div class="gd-body">
      <p class="gd-p">The header box searches the catalog. On the job list it filters jobs as you type and ${k("Enter")} searches the text on every sheet; in a job, ${k("Enter")} there leaves the drawing for that search on all jobs (on a field example: all field examples). Its text goes with you to the other tabs, which search it too. Case doesn't matter.</p>
      <p class="gd-p">To search inside a job or field example, ${k("Ctrl+F")} opens the hits panel at the top of the right column: its own box, under the hit count, searches the scope picked beside it. It also opens when you open a job from an All-jobs result.</p>
      ${sec("Search", `
        ${row("zone sens", "all words inside one shape, any order; each word also as a prefix (2+ letters)")}
        ${row("contoller", "words of 5+ letters also match with one typo; ranked exact, prefix, then typo")}
        ${row("HPC", "a plain word finds tag heads: HPC-1, HPC-2A")}
        ${row("HPC-1", "a tag stops at its boundary: HPC-1, HPC-1/2, not HPC-10")}
        ${row("&quot;heat pump&quot;", "exact phrase, in order; no prefix, no typo; synonyms still apply")}
        ${row("=&quot;S/S&quot;", "literal text as typed, anywhere in a shape; no synonyms")}
        ${row("&quot;HPC&quot; + &quot;RIB&quot;", "every part somewhere in the same job, section or sheet")}
        ${row("&quot;HPC&quot; - &quot;VFD&quot;", "drop those that also contain VFD")}
        <p class="gd-p gd-note">No OR, no regex. Approved synonyms expand searches; <code>="…"</code> turns them off.
        Typing <code>+</code>, <code>-</code>, a quote or <code>=</code> puts the box straight into search mode.</p>`)}
      ${sec("Together in", `<p class="gd-p">With two or more parts, the menu under the box picks where they must meet: one <b>job</b> (default), one <b>section</b> or one <b>sheet</b>.</p>`)}
      ${sec("Scope", `<p class="gd-p">The header box searches all jobs. In the hits panel, the scope menu picks <b>Sheet</b>, <b>Section</b>, <b>Job</b> (default) or <b>All jobs</b>; Sheet and Section need an open sheet.</p>`)}
      ${sec("SOO", `<p class="gd-p">Sequence-of-operation text (SOO sheets, and SOO blocks on controller or VFD sheets) is left out of searches. The <b>SOO</b> button by the box searches it too; a result that left SOO hits out offers <b>+N in SOO text</b>.</p>`)}
      ${sec("Colours", `
        <div class="gd-row gd-col gd-pr"><span class="gd-parts">${[0, 1, 2, 3, 4].map(i => `<span class="gd-sw" style="--c:var(--p${i})"></span>`).join("")}</span><span>Parts 1–5: each <code>+</code> part's chip and hit boxes, in order; a plain search is Part 1</span></div>
        ${sw("var(--p0)", "typo hit: lighter, thinner box; hollow dot in the results", " typo")}
        ${sw("var(--p0)", "current hit: heavier box, and the view zooms to it", " cur")}
        ${sw("var(--page)", "everything else on the sheet dims under a veil while hits are shown", " veil")}
        <div class="gd-row gd-col"><span class="gd-chip">VFD</span><span>a <code>-</code> part: struck-through chip</span></div>
        ${sw("var(--accent)", "accent: hit counts, the current sheet and tab, field example boxes")}
        ${sw("var(--mate)", "mate: the selected cable, its mate bar and the mate flash")}`)}
      ${sec("Search keys", `
        ${key(`${k("/")}`, "go to the header box, on every tab (not while typing in a field)")}
        ${key(`${k("Ctrl+F")}`, "in a job: open the hits panel and its box; on the job list: the header box")}
        ${key(`${k("Enter")}`, "search; again on the same text: next hit")}
        ${key(`${k("Shift+Enter")}`, "previous hit")}
        ${key(`${k("n")} ${k("N")}`, "next / previous hit, outside the box (Enter / Shift+Enter there too)")}
        ${key(`${k("Esc")}`, "in the list's box: clear it; in the panel's box: close the panel (its hits hide until it opens again)")}`)}
      ${sec("Sheet keys", `
        ${key(`${k("←")} ${k("→")}`, "previous / next sheet, across sections")}
        ${key(`${k("PgUp")} ${k("PgDn")}`, "previous / next sheet too, as in Visio's full screen")}
        ${key(`${k("+")} ${k("−")}`, "zoom in / out (<kbd>=</kbd> also zooms in)")}
        ${key(`${k("0")}`, "fit the sheet")}
        ${key(`${k("F")}`, "fullscreen")}
        ${key(`${k("G")}`, "grid lines on / off, on every sheet (as SystemDraw's grid in Visio)")}
        ${key(`${k("Z")}`, "wheel zooms / wheel scrolls (as in Visio), on every sheet")}
        ${key(`${k("T")}`, "show / hide the sheets panel")}
        ${key(`${k("Esc")}`, "up: sheet → contents → all jobs (a field example: back to Field examples); on all jobs, clear the search")}
        <p class="gd-p gd-note">The wheel zooms and Shift+wheel scrolls sideways. With wheel zoom off (Z), as in Visio: the wheel scrolls up / down and Ctrl+wheel zooms. Drag to pan, double-click to zoom in or fit. Hold Shift to select text: Shift+drag, or Shift+double-click a word.</p>`)}
      ${sec("Cable mates", `
        <p class="gd-p">Click a cable end to see where its mate is.</p>
        ${key(`${k("M")}`, "go to the mate")}
        ${key(`${k("Alt+←")}`, "back to the cable")}`)}
      ${sec("Copy to Visio", `
        <p class="gd-p">Select shapes on a sheet, copy, then Ctrl+V in Visio. Click a shape to select it, click off to clear, Shift+click to add or remove one; right-drag to box-select. Cables, cable zones and lists are never copied. Right-click for these as a menu.</p>
        ${key(`${k("Ctrl+A")}`, "select every copyable shape; again: none")}
        ${key(`${k("Ctrl+C")}`, "copy the selection to the clipboard")}
        ${key(`${k("Esc")}`, "clear the selection (then up, as above)")}
        ${key(`${k("↑")} ${k("↓")}`, "move through the right-click menu")}`)}
      ${sec("Synonyms", `<p class="gd-p">Approved acronym meanings expand searches both ways (<code>HPC</code> also finds “heat pump chiller”); a hit found that way shows the meaning it matched.</p>
        <button class="rv-b gd-rv" type="button" data-act="review">Review synonyms</button>
        ${key(`${k("A")}`, "approve the meaning shown")}
        ${key(`${k("T")}`, "type what it means instead; Enter saves")}
        ${key(`${k("D")}`, "I don't know: out of search, comes back last")}
        ${key(`${k("S")} ${k("←")}`, "skip / back")}`)}
      ${sec("This guide", `${key(`${k("?")}`, "open / close")}${key(`${k("Esc")}`, "close")}`)}
      </div></div>`;
  }

  function toggle() { open = !open; if (A) A.render(); }
  function keyHandler(e) {
    if (e.key === "?") { e.preventDefault(); toggle(); return true; }
    if (open && e.key === "Escape" && !document.fullscreenElement) { e.preventDefault(); toggle(); return true; }
    return false;
  }

  window.Guide = { init(ctx) { A = ctx; }, cell: () => (open ? html() : null), toggle, isOpen: () => open, key: keyHandler };
})();
