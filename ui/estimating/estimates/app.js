/* The Estimates tab, the Estimating section's one tab (DESIGN.md › Estimating › Sections): on the shell, with the section
 * switch set to Estimating. An empty page for now: the home list, upload and the estimate viewer come later.
 * Opening it asks /api/estimating/status, which makes <data_dir>/estimating/ on first use. */
(function () {
  "use strict";
  const { $ } = Shell;
  const PH = "Filter estimates";

  $("#app").innerHTML = Shell.header({
    section: "Estimating", tab: "Estimates", home: { href: "/estimating/estimates/", label: "Estimates home" },
    search: `<input id="q" type="search" autocomplete="off" spellcheck="false" aria-label="${PH}" placeholder="${PH}">`,
  }) + `<div class="body est">
      <main id="main" class="cell empty" tabindex="-1"><p class="lab">Estimates</p><p class="muted">No estimates yet.</p></main>
    </div>`;

  // "/" focuses the search box, as on every tab of both sections
  document.addEventListener("keydown", e => {
    if (e.key !== "/" || e.ctrlKey || e.metaKey || e.altKey || (e.target.matches && e.target.matches("input,textarea,select"))) return;
    e.preventDefault(); $("#q").focus();
  });

  fetch("/api/estimating/status").catch(() => {});
  // the theme button shows the theme it switches to
  const themeBtn = () => { const b = $("[data-act=theme]"), dk = Shell.isDark(); if (b) b.outerHTML = Shell.ib(dk ? "sun" : "moon", "theme", dk ? "Light mode" : "Dark mode"); };
  Shell.init({ onTheme: themeBtn });
})();
