/* Estimates home landing panel: the Jobs home panel's fetch-style look (the shell's Fetch module, /shell/fetch.js and
 * fetch.css) with estimate numbers, on the page colour over the dot grid. Data: /api/estimating/stats
 * (estimating/stats.py), fetched when the home list loads (app.js calls reload() after every load, so edits, marks and
 * deletes show). Latest opens the newest job's estimate.
 * Placement (Landing.where): REVIEW SWITCH, to be removed once the user picks one: ?landing=a|b|c|d in the page URL.
 *   a  the right column, in the count cell's place while no job is selected and nothing is being added
 *   b  a band pinned above the list in the centre: logos, lines and bars side by side; the list scrolls under it
 *   c  as on the Jobs grid: the panel stands first in the centre and scrolls away with the list under it
 *   d  a slim left column, the right column's width: logos, lines and bars stacked, a size smaller
 * app.js shows it only while the box is empty, nothing is being added and there are estimates.
 */
window.Landing = (() => {
  const { esc } = Shell;
  const { n } = Fetch;
  const DEFAULT = "c";
  const where = (/[?&]landing=([abcd])\b/i.exec(location.search) || [])[1]?.toLowerCase() || DEFAULT;
  let ST = null, WORD = "", pending = null, onReady = () => {};

  function load() {
    if (pending) return pending;
    pending = Promise.all([
      fetch("/api/estimating/stats").then(r => (r.ok ? r.json() : null), () => null),
      Fetch.word(),
    ]).then(([s, w]) => { ST = s; WORD = w; onReady(); });
    return pending;
  }
  const plural = (c, one, many) => `${n(c)} ${c === 1 ? one : many}`;
  const MON = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];

  function lines() {
    const s = ST, L = s.latest, D = s.docs;
    const docs = D.base + D.revision + D.change;
    const more = [D.revision && plural(D.revision, "revision", "revisions"), D.change && plural(D.change, "change order", "change orders")].filter(Boolean).join(", ");
    const pct = s.rows ? Math.round((100 * s.checked) / s.rows) : 0;
    return Fetch.lines([
      ["Jobs", n(s.jobs), s.no_job ? `${n(s.no_job)} with no job yet` : ""],
      ["Documents", n(docs), more],
      ["Points", n(s.points), `in ${plural(s.blocks, "equipment block", "equipment blocks")}`],
      ["Progress", `${pct}%`, `${n(s.checked)} of ${n(s.rows)} rows checked`],
      ["Completed", n(s.completed), s.started ? `${n(s.started)} in progress` : ""],
      ["Latest", L ? `<a href="#${esc(L.id)}">${esc(L.name)}</a>` : "", L ? esc(L.number) : ""],
      ["Added", n(s.month), `this month${s.last ? `, last ${esc(s.last)}` : ""}`],
      ["Estimators", n(s.estimators), ""],
    ]);
  }
  const points = () => { const C = Fetch.RUST(); return Fetch.stack("Points by type", ST.io.map(([k, v], i) => ({ k, v, c: C[i % C.length] }))); };
  const progress = () => { const M = Fetch.MATE; return Fetch.stack("Jobs by progress", [{ k: "Completed", v: ST.completed, c: M[0] }, { k: "In progress", v: ST.started, c: M[2] }, { k: "Not started", v: ST.not_started, c: Fetch.NEUTRAL }]); };
  const months = () => Fetch.rows("Added per month", ST.per_month.map(([m, c]) => [MON[+m.slice(5) - 1], c]));

  function html() {
    load();
    if (!ST) return "";
    return `<section class="lnd lnd-${where}" aria-label="Estimates at a glance">${Fetch.panel(WORD, Fetch.title("submittal", "estimating") + lines() + Fetch.swatches(), points() + progress() + months())}</section>`;
  }
  function reload() { pending = null; return load(); }
  return { html, reload, where, ready(f) { onReady = f; } };
})();
