/* The finder page (#26): Shapes, Parts and Field examples on the shell. Builds the frame, routes the hash to a tab, and hands the
 * shared search box to the tab showing. Each tab's code is its own file (shapes.js, parts.js, fx.js); catalog.js and tags.js are shared.
 * Routes  ""  #/Folder/Stencil  #guide  #st-<n>  -> Shapes;   #parts -> Parts;   #fx  #fx/<slug> -> Field examples
 *   App.tab            "shapes" | "parts" | "fx"
 *   App.q              the header search box
 *   App.setTab(t)      show tab t (header, placeholder, panes)
 *   App.refresh()      redraw the Shapes view for the current search or hash */
(function () {
  "use strict";
  const { $, $$, esc } = Shell;
  const LABEL = { shapes: "Shapes", parts: "Parts", fx: "Field examples" };
  const PH = {
    shapes: ["Search shapes", "Search name, part number, stencil or tag (ZN253, immersion, RIB)"],
    parts: ["Search parts", "Search part number, maker or words (1900-5, AFB24, duct 12)"],
    fx: ["Search field examples", "Search shape, drawing label, tag or part number (MTE, outside air, HUH)"],
  };
  const App = { tab: "shapes", q: null, setTab, refresh };
  window.App = App;

  $("#app").innerHTML = Shell.header({
    tab: "Shapes", home: { href: "#", label: "Shapes home" },
    search: `<input id="q" type="search" aria-label="${PH.shapes[0]}" placeholder="${esc(PH.shapes[1])}" autocomplete="off">`,
    tools: `<label class="toggle" id="sdToggle"><input type="checkbox" id="sdOnly" checked> SystemDraw only</label>`,
  }) + `<div class="body finder" id="finder">
      <aside class="cell side"><div class="sidehead"><button class="copy" id="menuBtn" type="button" aria-controls="nav" aria-expanded="true">Hide menu</button></div>
        <nav id="nav" class="scroll" aria-label="More Shapes menu"></nav></aside>
      <main id="main" class="cell scroll" tabindex="-1"></main>
    </div>
    <div class="body fx" id="fx" hidden></div>
    <div class="sr" aria-live="polite" id="live"></div>`;
  App.q = $("#q");

  function setTab(t) {
    App.tab = t;
    $$(".top .tab").forEach(a => a.textContent === LABEL[t] ? a.setAttribute("aria-current", "page") : a.removeAttribute("aria-current"));
    App.q.setAttribute("aria-label", PH[t][0]); App.q.placeholder = PH[t][1];
    $("#sdToggle").hidden = t !== "shapes";
    $("#finder").hidden = t === "fx"; $("#fx").hidden = t !== "fx";
  }

  function route() {
    const h = location.hash;
    if (h === "#parts") return Parts.show();
    if (h === "#fx" || h.startsWith("#fx/")) return Fx.show(h.slice(4));
    setTab("shapes"); Shapes.route(h);
  }
  function refresh() { const v = App.q.value.trim(); v.length >= 2 ? Shapes.search(v) : route(); }

  let tmr;
  App.q.addEventListener("input", e => {
    clearTimeout(tmr); const v = e.target.value.trim();
    tmr = setTimeout(() => {
      if (App.tab === "fx") return Fx.query(v);
      if (App.tab === "parts") return Parts.query(v);
      if (v.length >= 2) { if (location.hash) history.replaceState(null, "", location.pathname + location.search); Shapes.search(v); } else route();
    }, 160);
  });
  Tags.onSearch = t => { App.q.value = t; App.q.dispatchEvent(new Event("input")); App.q.focus(); };

  // the header's tab links point at this page: switch by hash, no reload; the current tab's link does nothing
  $(".top").addEventListener("click", e => {
    const a = e.target.closest("a.tab"); if (!a) return;
    const u = new URL(a.href); if (u.pathname !== location.pathname) return;   // Jobs
    e.preventDefault();
    if (a.textContent === LABEL[App.tab]) return;
    App.q.value = ""; location.hash = u.hash || "";
  });

  Shapes.init(); Parts.init(); Fx.init();
  Shell.init({ onTheme: Shapes.sendTheme });
  window.addEventListener("hashchange", () => { App.q.value = ""; route(); $("#main").focus({ preventScroll: true }); });
  route();
})();
