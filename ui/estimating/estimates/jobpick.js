/* The job picker (DESIGN.md › Estimating › Getting estimates in, job picker 2026-12-18): a text box with a dropdown of
 * library jobs right under it, the box's width and left edge. It is the Job field of an info card and of a drop row.
 *   JobPick.init({ jobs, text, none })  jobs() the library list [{id, number, name, first_issued}], fetched once by
 *                                       app.js; text(job) the box's text for a job; none the "No job yet" text
 *   JobPick.field(attrs, job)           the box's HTML (attrs: its data-f / data-rf attribute)
 * Any box with class "jp" is a picker. Typing narrows the list (every word in the job number or name, any case; the
 * matched text marked), ↑ ↓ move, Enter or a click picks, Tab completes to the highlighted job, Esc puts the box back.
 * An empty box picks No job yet. A pick sets the box's text and fires its change event: app.js saves it from there. */
window.JobPick = (function () {
  "use strict";
  const { esc } = Shell;
  let O = { jobs: () => [], text: j => j.name, none: "No job yet" };
  const MAX = 80;
  const P = { el: null, list: null, items: [], on: -1, orig: "", fresh: false };   // the open picker: its box, list, rows, highlighted

  const field = (attrs, job) => `<input class="fld jp" ${attrs} value="${esc(job ? O.text(job) : O.none)}" placeholder="${esc(O.none)}" autocomplete="off" spellcheck="false" role="combobox" aria-autocomplete="list" aria-expanded="false" aria-controls="jp-list">`;

  // every word of the query in the number or name; the job number's own matches first, newest first within each
  function matches(q) {
    const words = q.toLowerCase().split(/\s+/).filter(Boolean);
    const all = O.jobs().map(j => ({ j, h: `${j.number} ${j.name}`.toLowerCase() }));
    const hit = all.filter(x => words.every(w => x.h.includes(w)));
    const rank = x => (words.length && x.j.number.toLowerCase().startsWith(words[0]) ? 0 : words.length && x.j.name.toLowerCase().startsWith(words[0]) ? 1 : 2);
    return hit.sort((a, b) => rank(a) - rank(b) || (a.j.first_issued < b.j.first_issued ? 1 : a.j.first_issued > b.j.first_issued ? -1 : 0)).map(x => x.j);
  }
  // the text with each query word's occurrences in <mark>
  function mark(text, words) {
    const lo = text.toLowerCase(), on = new Array(text.length).fill(false);
    for (const w of words) for (let i = lo.indexOf(w); i >= 0 && w; i = lo.indexOf(w, i + 1)) on.fill(true, i, i + w.length);
    let out = "", i = 0;
    while (i < text.length) {
      let k = i; while (k < text.length && on[k] === on[i]) k++;
      out += on[i] ? `<mark>${esc(text.slice(i, k))}</mark>` : esc(text.slice(i, k));
      i = k;
    }
    return out;
  }

  // the query: the box's text, or nothing while it still shows the value it opened with (every job, the current marked)
  const query = () => (P.el.value === P.orig ? "" : P.el.value.trim());
  function fill() {
    if (!P.el) return;
    const q = query(), words = q.toLowerCase().split(/\s+/).filter(Boolean), L = matches(q);
    P.items = q ? L.slice(0, MAX) : [null, ...L.slice(0, MAX)];   // null: No job yet, offered while not filtering
    if (P.on >= P.items.length) P.on = P.items.length - 1;
    if (q && P.on < 0 && P.items.length) P.on = 0;
    const cur = P.orig;
    P.list.innerHTML = P.items.length
      ? P.items.map((j, i) => `<div class="jp-o${i === P.on ? " on" : ""}${(j ? O.text(j) : O.none) === cur ? " cur" : ""}" role="option" id="jp-o${i}" data-i="${i}" aria-selected="${i === P.on}">${j
          ? `<span class="jp-n">${j.number ? mark(j.number, words) : ""}</span><span class="jp-m">${mark(j.name, words)}</span>`
          : `<span class="jp-n"></span><span class="jp-m nj">${esc(O.none)}</span>`}</div>`).join("") + (L.length > MAX ? `<p class="jp-more">${L.length - MAX} more: keep typing</p>` : "")
      : `<p class="jp-none">No matching jobs</p>`;
    P.el.setAttribute("aria-activedescendant", P.on >= 0 ? "jp-o" + P.on : "");
    const o = P.list.querySelector(".jp-o.on"); if (o) o.scrollIntoView({ block: "nearest" });
  }
  // the list sits on the page, fixed under the box (the right column scrolls and would clip it)
  function place() {
    if (!P.el) return;
    if (!P.el.isConnected) return close();
    const r = P.el.getBoundingClientRect(), below = innerHeight - r.bottom - 12, above = r.top - 12;
    const up = below < 180 && above > below;
    Object.assign(P.list.style, { left: r.left + "px", width: r.width + "px", maxHeight: Math.min(320, up ? above : below) + "px",
      top: up ? "" : r.bottom + 3 + "px", bottom: up ? innerHeight - r.top + 3 + "px" : "" });
  }
  function open(el) {
    if (P.el === el) return;
    close();
    P.el = el; P.orig = el.defaultValue; P.on = -1;   // the saved value (the box as drawn)
    P.list = document.createElement("div");
    P.list.className = "jp-list"; P.list.id = "jp-list"; P.list.setAttribute("role", "listbox");
    document.body.appendChild(P.list);
    el.setAttribute("aria-expanded", "true");
    fill(); place();
  }
  function close() {
    if (!P.el) return;
    P.el.setAttribute("aria-expanded", "false"); P.el.removeAttribute("aria-activedescendant");
    P.list.remove();
    P.el = P.list = null; P.items = []; P.on = -1;
  }
  // set the box's text and let app.js save it (its change handler); an unchanged pick only closes
  function pick(i) {
    const el = P.el; if (!el || i < 0 || i >= P.items.length) return;
    const j = P.items[i], v = j ? O.text(j) : O.none, was = P.orig;
    close();
    el.value = v;
    if (v !== was) el.dispatchEvent(new Event("change", { bubbles: true }));
  }

  document.addEventListener("focusin", e => { if (e.target.matches && e.target.matches("input.jp")) { open(e.target); e.target.select(); P.fresh = true; } });
  // leaving the box with text that names no job puts it back as it was (no save, no message)
  const known = v => { v = v.trim(); return !v || v === O.none || O.jobs().some(j => O.text(j) === v || (j.number && j.number === v)); };
  document.addEventListener("change", e => {
    const el = e.target;
    if (!(el.matches && el.matches("input.jp")) || known(el.value)) return;
    e.stopPropagation();
    el.value = el.defaultValue;
  }, true);
  document.addEventListener("focusout", e => { if (e.target === P.el) close(); });
  document.addEventListener("input", e => {
    if (!P.el && e.target.matches && e.target.matches("input.jp")) open(e.target);   // typing reopens a list closed by Esc
    if (e.target === P.el) { P.on = -1; P.fresh = false; fill(); }
  });
  // a click on the box reopens a list closed by Esc; a click on a job picks it (mousedown: the box keeps the focus)
  document.addEventListener("mousedown", e => {
    const o = e.target.closest && e.target.closest(".jp-o");
    if (o && P.el) { e.preventDefault(); return pick(+o.dataset.i); }
    if (e.target.closest && e.target.closest(".jp-list")) e.preventDefault();
  });
  document.addEventListener("click", e => {
    if (!(e.target.matches && e.target.matches("input.jp"))) return;
    if (!P.el) open(e.target);
    else if (P.fresh) e.target.select();   // the click that focused it would otherwise drop the selection
    P.fresh = false;
  });
  // keys run before app.js's (capture): Enter here picks rather than saving the typed text, Esc closes rather than clearing
  document.addEventListener("keydown", e => {
    const el = e.target;
    if (!(el.matches && el.matches("input.jp"))) return;
    const stop = () => { e.preventDefault(); e.stopPropagation(); };
    if (!P.el) {
      if (e.key === "ArrowDown" || e.key === "ArrowUp") { stop(); open(el); }
      return;
    }
    const n = P.items.length;
    if (e.key === "ArrowDown") { stop(); P.on = n ? (P.on + 1) % n : -1; fill(); }
    else if (e.key === "ArrowUp") { stop(); P.on = n ? (P.on <= 0 ? n - 1 : P.on - 1) : -1; fill(); }
    else if (e.key === "Enter") {
      stop();
      if (P.on >= 0) return pick(P.on);
      if (!el.value.trim()) { const k = P.items.indexOf(null); if (k >= 0) return pick(k); close(); el.value = O.none; return void el.dispatchEvent(new Event("change", { bubbles: true })); }
      if (n === 1 || (n && query())) return pick(0);
    }
    else if (e.key === "Tab") { if (query() && n) { stop(); pick(P.on >= 0 ? P.on : 0); } else close(); }
    else if (e.key === "Escape") { stop(); el.value = el.defaultValue; close(); el.select(); }
  }, true);
  addEventListener("resize", place);
  addEventListener("scroll", place, true);

  return { init(o) { O = { ...O, ...o }; }, field, close };
})();
