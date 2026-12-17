/* The finder page (#26): Shapes, Parts and Field examples on the shell. Builds the frame, routes the hash to a tab, and hands the
 * shared search box to the tab showing. Each tab's code is its own file (shapes.js, parts.js, fx.js); catalog.js and tags.js are shared.
 * Routes  ""  #/Folder/Stencil  #shape/<name>  #guide  #st-<n>  -> Shapes;   #parts -> Parts;   #fx  #fx/<slug> -> Field examples
 *   App.tab            "shapes" | "parts" | "fx"
 *   App.q              the header search box; its text is shared with every tab (Shell.sq), and a tab switched to searches it
 *   App.setQ(v)        put v in the box and keep it as the shared text
 *   App.setTab(t)      show tab t (header, placeholder, panes)
 *   App.refresh()      redraw the Shapes view for the current search or hash
 *   App.setNav(on)     show / hide the left cell (the header panel button) */
(function () {
  "use strict";
  const { $, $$, esc } = Shell;
  const LABEL = { shapes: "Shapes", parts: "Parts", fx: "Field examples" };
  const PH = {
    shapes: ["Search shapes", "Search name, part number, stencil or tag (ZN253, immersion, RIB)"],
    parts: ["Search parts", "Search part number, maker or words (1900-5, AFB24, duct 12)"],
    fx: ["Search field examples", "Search shape, drawing label, tag or part number (MTE, outside air, HUH)"],
  };
  const App = { tab: "shapes", q: null, setTab, refresh, setNav, setQ };
  window.App = App;

  $("#app").innerHTML = Shell.header({
    tab: "Shapes", home: { href: "#", label: "Shapes home" },
    // the header's Guide link, as on Jobs: here it opens the Shapes tab's "Guide and sources" page
    nav: `<a class="tab gd-link" href="#guide" title="Guide and sources">Guide</a>`,
    // each tab's filter checkbox sits inside the search pill, at its right end (fx.js adds its own beside these)
    search: `<input id="q" type="search" aria-label="${PH.shapes[0]}" placeholder="${esc(PH.shapes[1])}" autocomplete="off">`
      + `<label class="toggle" id="sdToggle"><input type="checkbox" id="sdOnly" checked> SystemDraw only</label>`
      + `<label class="toggle" id="stdToggle" hidden title="Only parts on the company standard parts list"><input type="checkbox" id="stdOnly"> Standard only</label>`,
    tools: Shell.ib("toc", "nav", "Side panel", 'id="navBtn" aria-controls="nav" aria-pressed="true"'),
  }) + `<div class="body finder" id="finder">
      <aside class="cell side">
        <nav id="nav" class="scroll" aria-label="More Shapes menu"></nav></aside>
      <main id="main" class="cell scroll" tabindex="-1"></main>
    </div>
    <div class="body fx" id="fx" hidden></div>
    <div class="sr" aria-live="polite" id="live"></div>`;
  App.q = $("#q");
  function setQ(v) { App.q.value = v; Shell.sq(v); }

  function setTab(t) {
    App.tab = t;
    $$(".top .tab:not(.gd-link)").forEach(a => a.textContent === LABEL[t] ? a.setAttribute("aria-current", "page") : a.removeAttribute("aria-current"));
    App.q.setAttribute("aria-label", PH[t][0]); App.q.placeholder = PH[t][1];
    $("#sdToggle").hidden = t !== "shapes"; $("#stdToggle").hidden = t !== "parts" || !Catalog.std.list; $("#navBtn").hidden = t === "fx";
    document.title = `SubmittalSearch · ${LABEL[t]}`;
    $("#finder").hidden = t === "fx"; $("#fx").hidden = t !== "fx";
  }

  // the header's panel button shows / hides the left cell (Shapes' tree, Parts' makers): one state for both tabs
  function setNav(on) {
    $("#finder").classList.toggle("navoff", !on); $("#navBtn").setAttribute("aria-pressed", on);
    try { localStorage.setItem("sf-nav", on ? "1" : "0"); } catch (e) {}
  }

  function route() {
    const h = location.hash;
    $(".top .gd-link").toggleAttribute("aria-current", h === "#guide");
    if (h === "#parts") return Parts.show();
    if (h.startsWith("#parts/")) return Parts.show(decodeURIComponent(h.slice(7)));   // one part (the Jobs viewer's shape panel links here)
    if (h === "#fx" || h.startsWith("#fx/")) return Fx.show(h.slice(4));
    setTab("shapes"); Shapes.route(h);
    const v = App.q.value.trim(); if (!h && v.length >= 2) Shapes.search(v);   // text from another tab
  }
  function refresh() { const v = App.q.value.trim(); v.length >= 2 ? Shapes.search(v) : route(); }

  let tmr;
  App.q.addEventListener("input", e => {
    Shell.sq(e.target.value);
    clearTimeout(tmr); const v = e.target.value.trim();
    tmr = setTimeout(() => {
      if (App.tab === "fx") return Fx.query(v);
      if (App.tab === "parts") return Parts.query(v);
      if (v.length >= 2) { if (location.hash) { history.replaceState(null, "", location.pathname + location.search); $(".top .gd-link").removeAttribute("aria-current"); } Shapes.search(v); } else route();
    }, 160);
  });
  Tags.onSearch = t => { App.q.value = t; App.q.dispatchEvent(new Event("input")); App.q.focus(); };

  // the header's tab links point at this page: switch by hash, no reload; the current tab's link does nothing
  $(".top").addEventListener("click", e => {
    const a = e.target.closest("a.tab"); if (!a) return;
    const u = new URL(a.href); if (u.pathname !== location.pathname) return;   // Jobs
    e.preventDefault();
    if (a.textContent === LABEL[App.tab]) return;
    location.hash = u.hash || "";   // the text stays: the new tab searches it
  });

  try { setNav(localStorage.getItem("sf-nav") !== "0"); } catch (e) { setNav(true); }
  $("#navBtn").addEventListener("click", () => { const on = $("#finder").classList.contains("navoff"); Shell.morph(() => setNav(on)); });
  Shapes.init(); Parts.init(); Fx.init();
  Shell.init({ onTheme: Shapes.sendTheme, onShow: () => { App.q.value = Shell.sq(); route(); } });
  // another tab morphs in (Shell.morph); a move within a tab paints at once
  const tabOf = h => (h === "#parts" || h.startsWith("#parts/") ? "parts" : h === "#fx" || h.startsWith("#fx/") ? "fx" : "shapes");
  window.addEventListener("hashchange", () => {
    // another tab keeps the text and searches it; a move within Shapes (a stencil, home) leaves the search
    const other = tabOf(location.hash) !== App.tab;
    const go = () => { if (other) App.q.value = Shell.sq(); else if (tabOf(location.hash) === "shapes") setQ(""); route(); $("#main").focus({ preventScroll: true }); };
    if (other) Shell.morph(go); else go();
  });
  App.q.value = Shell.sq();
  route();
})();
