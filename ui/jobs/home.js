/* Jobs home panel (DESIGN.md › UI › Jobs home panel): a fetch-style stats panel in place of the big first job card.
 * Shown by app.js on the grid with no filter and the Newest sort. Three cards wide, two rows tall, on the page colour.
 * Data: /api/home-stats (submittals/homeapi.py), fetched once (again after a refresh). Logos: the app mark (Shell) and the
 * company wordmark (/brand/logo.svg), recoloured to the palette. Latest opens the newest job; the synonyms count opens
 * the review (data-act="review", handled by app.js).
 */
window.Home = (() => {
  const { esc } = Shell;
  let ST = null, WORD = "", pending = null;
  const n = x => (x || 0).toLocaleString();

  // muted palettes, a step off the app's: Rust & slate [light, dark]; ramps are a role colour mixed toward the page
  const RUST = [["#9a5b3e", "#b48b5e", "#52707c", "#7f8b8d", "#735c50", "#a98a63"],
                ["#b77455", "#c7a176", "#7392a0", "#9eaaac", "#957b6e", "#c2a37c"]];
  const ramp = (role, ks) => ks.map(k => `color-mix(in srgb,var(--${role}) ${k}%,var(--page))`);
  const ACCENT = ramp("accent", [100, 78, 60, 46, 34, 24]), MATE = ramp("mate", [100, 72, 50, 34, 24, 16]);
  const NEUTRAL = "var(--line2)";
  const rust = () => RUST[Shell.isDark() ? 1 : 0];

  function load() {
    if (pending) return pending;
    pending = Promise.all([
      fetch("/api/home-stats").then(r => (r.ok ? r.json() : null), () => null),
      fetch("/brand/logo.svg").then(r => (r.ok ? r.text() : ""), () => ""),
    ]).then(([s, w]) => {
      ST = s;
      // the wordmark's two fills become classes (CSS colours them); no title or label of its own: the panel has one
      WORD = w.replace(/fill="#3F80D0"/gi, 'class="hm-wa"').replace(/fill="#44B15B"/gi, 'class="hm-wb"')
        .replace(/<title>[\s\S]*?<\/title>/gi, "")
        .replace(/<svg\b[^>]*?(?=>)/i, t => t.replace(/\s(role|aria-label|class|width|height)="[^"]*"/g, "") + ' class="hm-word" aria-hidden="true" focusable="false"');
      const el = document.getElementById("home"); if (el) el.innerHTML = inner();
    });
    return pending;
  }
  // the header carries the same mark: its ids are renamed so the two copies don't share them
  const mark = () => Shell.logoSVG().replace(/\bsf-mark-/g, "hm-mark-").replace(/<svg\b/i, '<svg class="hm-mark"');

  function lines() {
    const s = ST, L = s.latest;
    const rows = [
      ["Jobs", n(s.jobs), s.in_progress ? `${n(s.in_progress)} in progress` : ""],
      ["Sheets", n(s.sheets), `${n(s.drawings)} drawings`],
      ["Span", s.span ? `${esc(s.span[0])} → ${esc(s.span[1])}` : "", ""],
      ["Latest", L ? `<a href="#${esc(L.id)}">${esc(L.name)}</a>` : "", L ? esc(L.number) : ""],
      ["Shapes", n(s.stencil_shapes), "in stencils"],
      ["Search", n(s.searchable), "shapes on sheets"],
      ["Tags", n(s.tags), s.syn_pending ? `<button type="button" data-act="review">${n(s.syn_pending)} synonyms to review</button>` : ""],
      ["Refreshed", esc(s.refreshed), ""],
    ];
    return `<dl class="hm-kv">${rows.map(([k, v, d]) => `<dt>${k}</dt><dd><span class="v">${v}</span>${d ? ` <span class="d">${d}</span>` : ""}</dd>`).join("")}</dl>`;
  }
  const title = () => `<div class="hm-title"><span class="hm-name"><b>submittal</b><i>@</i>search</span><i class="hm-cur" aria-hidden="true"></i></div>`;
  const swatches = () => `<div class="hm-sw" aria-hidden="true">${rust().map(c => `<i style="background:${c}"></i>`).join("")}</div>`;

  function years() {
    const Y = ST.per_year; if (!Y.length) return "";
    const max = Math.max(...Y.map(y => y[1]));
    return `<section class="hm-sec"><h4>Jobs per year</h4>${Y.map(([y, c], i) =>   // newest strongest
      `<div class="hm-row"><span>${esc(y)}</span><span class="track"><i style="width:${(c / max * 100).toFixed(1)}%;background:${ACCENT[Math.min(Y.length - 1 - i, ACCENT.length - 1)]}"></i></span><span class="c">${n(c)}</span></div>`).join("")}</section>`;
  }
  function stack(name, parts) {
    const total = parts.reduce((a, p) => a + p.v, 0); if (!total) return "";
    return `<section class="hm-sec"><h4>${name} <span class="tot">${n(total)}</span></h4>
      <div class="hm-stack">${parts.filter(p => p.v).map(p => `<i style="flex:${p.v};background:${p.c}" title="${esc(p.k)} ${n(p.v)}"></i>`).join("")}</div>
      <ul class="hm-leg">${parts.map(p => `<li><i style="background:${p.c}"></i>${esc(p.k)}<span>${n(p.v)} <em>${Math.round(p.v / total * 100)}%</em></span></li>`).join("")}</ul></section>`;
  }
  const mates = () => { const m = ST.mates; return stack("Cable mates", [{ k: "Same sheet", v: m.same, c: MATE[0] }, { k: "Other sheet", v: m.other, c: MATE[1] }, { k: "Unknown", v: m.unknown, c: NEUTRAL }]); };
  const kinds = () => { const C = rust(); return stack("Sheets by kind", ST.kinds.map(([k, v], i) => ({ k, v, c: k === "Other" ? NEUTRAL : C[i % C.length] }))); };

  function inner() {
    if (!ST) return "";
    return `<div class="hm-top"><div class="hm-logos">${mark()}${WORD}</div><div class="hm-info">${title()}${lines()}${swatches()}</div></div>
      <div class="hm-bars">${years()}${mates()}${kinds()}</div>`;
  }
  function cell() { load(); return `<section class="home" id="home" aria-label="Library">${inner()}</section>`; }
  // after a refresh: fetch the numbers again (app.js re-renders)
  function reload() { pending = null; return load(); }
  return { cell, reload };
})();
