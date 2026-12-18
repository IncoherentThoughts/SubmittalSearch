/* Jobs home panel (DESIGN.md › UI › Jobs home panel): a fetch-style stats panel in place of the big first job card.
 * Shown by app.js on the grid with no filter and the Newest sort. Three cards wide, two rows tall, on the page colour.
 * Data: /api/home-stats (submittals/homeapi.py), fetched once (again after a refresh). The panel's pieces (logos, title,
 * stat lines, swatches, bars) are the shell's Fetch module (/shell/fetch.js), shared with the Estimates home. Latest
 * opens the newest job; the synonyms count opens the review (data-act="review", handled by app.js).
 */
window.Home = (() => {
  const { esc } = Shell;
  const { n } = Fetch;
  let ST = null, WORD = "", pending = null;

  function load() {
    if (pending) return pending;
    pending = Promise.all([
      fetch("/api/home-stats").then(r => (r.ok ? r.json() : null), () => null),
      Fetch.word(),
    ]).then(([s, w]) => {
      ST = s; WORD = w;
      const el = document.getElementById("home"); if (el) el.innerHTML = inner();
    });
    return pending;
  }

  function lines() {
    const s = ST, L = s.latest;
    return Fetch.lines([
      ["Jobs", n(s.jobs), s.in_progress ? `${n(s.in_progress)} in progress` : ""],
      ["Sheets", n(s.sheets), `${n(s.drawings)} drawings`],
      ["Span", s.span ? `${esc(s.span[0])} → ${esc(s.span[1])}` : "", ""],
      ["Latest", L ? `<a href="#${esc(L.id)}">${esc(L.name)}</a>` : "", L ? esc(L.number) : ""],
      ["Shapes", n(s.stencil_shapes), "in stencils"],
      ["Search", n(s.searchable), "shapes on sheets"],
      ["Tags", n(s.tags), s.syn_pending ? `<button type="button" data-act="review">${n(s.syn_pending)} synonyms to review</button>` : ""],
      ["Refreshed", esc(s.refreshed), ""],
    ]);
  }
  const years = () => Fetch.rows("Jobs per year", ST.per_year);
  const mates = () => { const m = ST.mates, M = Fetch.MATE; return Fetch.stack("Cable mates", [{ k: "Same sheet", v: m.same, c: M[0] }, { k: "Other sheet", v: m.other, c: M[1] }, { k: "Unknown", v: m.unknown, c: Fetch.NEUTRAL }]); };
  const kinds = () => { const C = Fetch.RUST(); return Fetch.stack("Sheets by kind", ST.kinds.map(([k, v], i) => ({ k, v, c: k === "Other" ? Fetch.NEUTRAL : C[i % C.length] }))); };

  function inner() {
    if (!ST) return "";
    return Fetch.panel(WORD, Fetch.title("submittal", "search") + lines() + Fetch.swatches(), years() + mates() + kinds());
  }
  function cell() { load(); return `<section class="home" id="home" aria-label="Library">${inner()}</section>`; }
  // after a refresh: fetch the numbers again (app.js re-renders)
  function reload() { pending = null; return load(); }
  return { cell, reload };
})();
