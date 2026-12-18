/* SubmittalSearch shell (#25), taken from the Jobs tab: the header, theme, logo, icons, helpers and click-to-copy every tab shares.
 * Load it in <head> (not deferred): it sets the theme class before first paint.
 *   Shell.header({ section, tab, home, nav, search, tools })  the header HTML: logo (a link to home), section switch, tabs (+ nav),
 *                     search box, tools + theme toggle
 *     section "Submittals" (default) or "Estimating": the switch shows it, the tabs are its Shell.SECTIONS tabs
 *     tab     label of the current tab in that section's tabs
 *     home    { href, label } for the logo link (default "#", "Home")
 *     nav     HTML after the tabs (e.g. a Guide button)
 *     search  HTML of the search box after its icon (the <input> and anything around it)
 *     tools   HTML before the theme toggle
 *   Shell.init({ onTheme, onShow })  paint the logo; onTheme() runs after the theme changes (re-render the page);
 *                     onShow() runs when this page, prerendered, is shown (route the hash it was opened at)
 * Jobs (/jobs/) and the finder (/) are two pages: each prerenders the other, so a tab switch between them shows a page
 * that is already drawn, then crossfades like the tabs within a page. Browsers without prerendering load it as before.
 * Estimating pages prerender the finder (/), where the switch back to Submittals goes.
 *   Shell.$, $$, esc, store, isDark, svgI(icon), ib(icon, act, label, extra), I (icons), TABS, SECTIONS, cp(text, shown)
 *   Shell.getJSON(url)  fetch JSON (the API answers no-store; files revalidate); rejects with "<url>: HTTP <status>" when the answer isn't 2xx
 *   Shell.foldHd(k, label, open, extra)  the header row of a right-column cell that folds (Jobs details, Estimates
 *                     cards): label, a chevron, then extra buttons. data-act="fold" data-k=k: the page toggles it and
 *                     the cell's .folded class (shell.css › viewer frame)
 *   Shell.SECTIONS    [[label, href, tabs]]: Submittals (TABS) and Estimating. The switch is plain links (a page load each way)
 *                     and remembers nothing: Submittals opens at /, Estimating at its first tab (DESIGN.md › Estimating › Sections)
 *   Shell.fxSlug(m)   a field example's shape type as the finder's #fx/<slug>
 *   Shell.sq(v)       the header search text every tab shares (sessionStorage, so it rides along to the other page):
 *                     Shell.sq() reads it, Shell.sq(v) keeps v. A tab shown with text in it runs its own search for it.
 *   Shell.morph(fn)   run fn (a DOM change) as a view transition: named cells slide and resize, the rest crossfades.
 *                     fn runs later (next frame) where the browser has view transitions, so read nothing back from the DOM
 *                     right after; a morph started inside another just runs fn. Durations and names: shell.css › motion.
 * Click-to-copy: any [data-copy] element copies its value on click / Enter / Space; no toast, the text ticks briefly (.cp.ok).
 * Keys: "/" focuses the header's search box (the <input type="search"> in Shell.header's search), on every tab; pages
 * don't bind it themselves. */
(function () {
  "use strict";
  try { const t = localStorage.getItem("sf-theme"); if (t ? t === "dark" : matchMedia("(prefers-color-scheme: dark)").matches) document.documentElement.classList.add("dark"); } catch (e) {}

  const $ = (s, r = document) => r.querySelector(s), $$ = (s, r = document) => [...r.querySelectorAll(s)];
  const esc = s => String(s ?? "").replace(/[&<>"']/g, c => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
  const store = (k, v) => { try { if (v === undefined) return JSON.parse(localStorage.getItem(k) || "null"); localStorage.setItem(k, JSON.stringify(v)); } catch (_) { return null; } };
  const sq = v => { try { if (v === undefined) return sessionStorage.getItem("sf-q") || ""; sessionStorage.setItem("sf-q", v); } catch (_) { return ""; } };
  const isDark = () => document.documentElement.classList.contains("dark");

  const I = {
    prev: '<path d="M10 3 5 8l5 5"/>', next: '<path d="m6 3 5 5-5 5"/>', back: '<path d="M7 4 3 8l4 4M3 8h10"/>',
    grid: '<rect x="2.5" y="2.5" width="4.5" height="4.5" rx=".8"/><rect x="9" y="2.5" width="4.5" height="4.5" rx=".8"/><rect x="2.5" y="9" width="4.5" height="4.5" rx=".8"/><rect x="9" y="9" width="4.5" height="4.5" rx=".8"/>',
    list: '<path d="M2 4h12M2 8h12M2 12h12"/>', toc: '<rect x="2" y="2.5" width="12" height="11" rx="1.5"/><path d="M6 2.5v11"/>',
    fit: '<rect x="1.5" y="3" width="13" height="10" rx="1"/><path d="M4 8h8M6 6 4 8l2 2M10 6l2 2-2 2"/>', full: '<path d="M6 2H2v4M14 6V2h-4M10 14h4v-4M2 10v4h4"/>',
    lines: '<rect x="2" y="2" width="12" height="12" rx="1"/><path d="M6 2v12M10 2v12M2 6h12M2 10h12" stroke-width="1"/>',
    wheel: '<rect x="1.5" y="3" width="6.5" height="10" rx="3.25"/><path d="M4.75 5.3v1.8M12.5 1.8v12.4M10.6 3.7l1.9-1.9 1.9 1.9M10.6 12.3l1.9 1.9 1.9-1.9"/>',
    plus: '<path d="M8 3v10M3 8h10"/>', minus: '<path d="M3 8h10"/>', x: '<path d="m4 4 8 8M12 4l-8 8"/>',
    roll: '<path d="M13 8a5 5 0 1 1-1.5-3.5M13 2v3h-3"/>', search: '<circle cx="7" cy="7" r="4.5"/><path d="m10.5 10.5 3 3"/>',
    sun: '<circle cx="8" cy="8" r="3"/><path d="M8 1.5v1.5M8 13v1.5M1.5 8H3M13 8h1.5M3.4 3.4l1 1M11.6 11.6l1 1M3.4 12.6l1-1M11.6 4.4l1-1"/>',
    moon: '<path d="M13.5 9.5A5.5 5.5 0 0 1 6.5 2.5a5.5 5.5 0 1 0 7 7z"/>',
    fold: '<path d="M4 6l4-3 4 3M4 10l4 3 4-3"/>', unfold: '<path d="M4 3l4 3 4-3M4 13l4-3 4 3"/>',
    info: '<circle cx="8" cy="8" r="6"/><path d="M8 7.2v4M8 4.6v.3"/>',
  };
  const svgI = k => `<svg viewBox="0 0 16 16" fill="none" stroke="currentColor" stroke-width="1.6" aria-hidden="true">${I[k]}</svg>`;
  const ib = (k, act, label, extra = "") => `<button class="ico" type="button" data-act="${act}" aria-label="${label}" title="${label}" ${extra}>${svgI(k)}</button>`;
  const getJSON = async u => { const r = await fetch(u); if (!r.ok) throw new Error(`${u}: HTTP ${r.status}`); return r.json(); };
  const foldHd = (k, lab, open, extra = "") => `<div class="fhd" data-act="fold" data-k="${k}" role="button" tabindex="0" aria-expanded="${open}" title="${open ? "Fold" : "Unfold"}"><span class="lab">${lab}</span><span class="fch">${svgI("next")}</span>${extra}</div>`;
  const cp = (text, shown) => text ? `<span class="cp" tabindex="0" role="button" data-copy="${esc(text)}" title="Click to copy">${esc(shown ?? text)}</span>` : "";

  /* ---------------- logo: the app mark (orange figure in a stone cog), dark pair swapped in on the dark theme ----------------
     Inline, from the copy kept in localStorage, so a page's first frame already has it (the tab-to-tab crossfade holds the
     header still); paintLogo() fetches it afresh once per page and repaints if it changed. */
  let LOGO_RAW = (() => { try { return localStorage.getItem("sf-mark") || ""; } catch (_) { return ""; } })(), fetched = false;
  function logoSVG() {
    if (!LOGO_RAW) return "";
    const t = isDark() ? LOGO_RAW.replace(/#ad5130/gi, "#b85a36").replace(/#aaa4a0/gi, "#5e564f") : LOGO_RAW;
    return t.replace(/<svg\b[^>]*?(?=>)/i, s => s.replace(/\s(role|aria-label)="[^"]*"/g, "") + ' aria-hidden="true" focusable="false"');
  }
  async function paintLogo() {
    if (!fetched) {
      fetched = true;
      const t = await fetch("/brand/mark.svg").then(r => (r.ok ? r.text() : ""), () => "");
      if (t !== LOGO_RAW) { LOGO_RAW = t; try { t ? localStorage.setItem("sf-mark", t) : localStorage.removeItem("sf-mark"); } catch (_) {} }
    }
    const h = logoSVG();
    $$(".logo").forEach(el => { if (el.innerHTML !== h) el.innerHTML = h; });
  }

  /* ---------------- header ---------------- */
  // a field example's shape type as it appears in the finder's #fx/<slug> (fx.js links, Jobs returns there)
  const fxSlug = m => "t-" + String(m).toLowerCase().replace(/[^a-z0-9]+/g, "-").replace(/^-|-$/g, "");
  const TABS = [["Jobs", "/jobs/"], ["Shapes", "/"], ["Parts", "/#parts"], ["Field examples", "/#fx"]];
  const SECTIONS = [["Submittals", "/", TABS], ["Estimating", "/estimating/estimates/", [["Estimates", "/estimating/estimates/"]]]];
  function header({ section = "Submittals", tab, home = {}, nav = "", search = "", tools = "" } = {}) {
    const tabs = (SECTIONS.find(([l]) => l === section) || SECTIONS[0])[2];
    // the switch's links are not .tab: the finder routes its own .tab clicks by hash, and these always load the other section
    const sw = `<div class="sect" role="group" aria-label="Section">${SECTIONS.map(([l, h]) =>
      `<a class="sw" href="${h}"${l === section ? ' aria-current="true"' : ""}>${l}</a>`).join("")}</div>`;
    return `<header class="top">
      <div class="cell brand"><a href="${home.href || "#"}" aria-label="${home.label || "Home"}"><span class="logo">${logoSVG()}</span></a></div>
      <nav class="cell">${sw}<div class="tabs">${tabs.map(([l, h]) => `<a class="tab" href="${h}"${l === tab ? ' aria-current="page"' : ""}>${l}</a>`).join("")}${nav}</div></nav>
      <div class="cell"><div class="sbox"><span class="muted" style="display:grid">${svgI("search")}</span>
        ${search}</div></div>
      <div class="cell">${tools}${ib(isDark() ? "sun" : "moon", "theme", isDark() ? "Light mode" : "Dark mode")}</div></header>`;
  }

  /* ---------------- copy (no toast: the text itself ticks briefly) ---------------- */
  function copy(el) {
    const t = el.dataset.copy;
    const ok = () => { el.classList.add("ok"); setTimeout(() => el.classList.remove("ok"), 900); };
    const ta = document.createElement("textarea"); ta.value = t; ta.style.cssText = "position:fixed;top:0;opacity:0";
    document.body.append(ta); ta.select(); let done = false;
    try { done = document.execCommand("copy"); } catch (_) {}
    ta.remove();
    if (done) ok(); else if (navigator.clipboard) navigator.clipboard.writeText(t).then(ok, () => {});
  }

  /* ---------------- motion: view transitions ---------------- */
  let inMorph = false;
  function morph(fn) {
    if (inMorph || !document.startViewTransition || document.hidden) { fn(); return; }
    const t = document.startViewTransition(() => { inMorph = true; try { fn(); } finally { inMorph = false; } });
    t.ready.catch(() => {});   // a newer morph skips this one: not an error
  }
  // the page-to-page crossfade (shell.css @view-transition): a reload or an aborted one is not an error either
  addEventListener("pagereveal", e => { if (e.viewTransition) e.viewTransition.ready.catch(() => {}); });

  /* ---------------- the other page, prerendered ---------------- */
  const prefDark = () => { const t = localStorage.getItem("sf-theme"); return t ? t === "dark" : matchMedia("(prefers-color-scheme: dark)").matches; };
  if (window.HTMLScriptElement && HTMLScriptElement.supports && HTMLScriptElement.supports("speculationrules")) {
    const s = document.createElement("script"); s.type = "speculationrules";
    s.textContent = JSON.stringify({ prerender: [{ urls: [/^\/(jobs|estimating)\//.test(location.pathname) ? "/" : "/jobs/"], eagerness: "immediate" }] });
    document.head.append(s);
  }
  let onShow = () => {};
  document.addEventListener("prerenderingchange", () => {   // shown at last: catch up with what changed since it was drawn
    try { if (prefDark() !== isDark()) { document.documentElement.classList.toggle("dark"); paintLogo(); onTheme(); } } catch (_) {}
    onShow();
  });

  /* ---------------- theme + copy events ---------------- */
  let onTheme = () => {};
  function setDark(dk) { morph(() => { document.documentElement.classList.toggle("dark", dk); paintLogo(); onTheme(); }); }
  document.addEventListener("click", e => {
    const t = e.target.closest("[data-copy],[data-act=theme]"); if (!t) return;
    if (t.dataset.copy != null) { copy(t); return; }
    const dk = !isDark();
    try { localStorage.setItem("sf-theme", dk ? "dark" : "light"); } catch (_) {}
    setDark(dk);
  });
  document.addEventListener("keydown", e => {
    if (e.target.matches && e.target.matches("[data-copy]") && (e.key === "Enter" || e.key === " ")) { e.preventDefault(); e.target.click(); }
  });
  // "/" focuses the open tab's header search box, on every tab of both sections (DESIGN.md › Estimating › Keys);
  // not while typing in a field, nor with Ctrl, Alt or Meta held. The page's own handlers leave "/" to this one.
  const typing = t => t && (t.isContentEditable || (t.matches && t.matches("input,textarea,select")));
  document.addEventListener("keydown", e => {
    if (e.key !== "/" || e.ctrlKey || e.altKey || e.metaKey || e.defaultPrevented || typing(e.target)) return;
    const q = $(".top .sbox input[type=search]");
    if (q) { e.preventDefault(); q.focus(); }
  });
  matchMedia("(prefers-color-scheme: dark)").addEventListener("change", ev => {
    if (localStorage.getItem("sf-theme")) return;
    setDark(ev.matches);
  });

  function init(o = {}) {
    if (o.onTheme) onTheme = o.onTheme;
    if (o.onShow) onShow = o.onShow;
    return paintLogo();
  }

  window.Shell = { $, $$, esc, store, sq, isDark, I, svgI, ib, cp, getJSON, foldHd, TABS, SECTIONS, header, init, logoSVG, paintLogo, copy, fxSlug, morph };
})();
