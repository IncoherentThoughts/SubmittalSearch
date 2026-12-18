/* Fetch-style landing panel pieces (DESIGN.md › UI › Jobs home panel), shared by the Jobs home (/jobs/home.js) and the
 * Estimates home (/estimating/estimates/landing.js): no cell, drawn straight on the page colour over the dot grid,
 * all monospace. Each page brings its own numbers; this module draws them the same way (styles: fetch.css).
 *   Fetch.word()                       a promise of the company wordmark (/brand/logo.svg), recoloured by fetch.css
 *   Fetch.logos(word)                  the app mark above the wordmark
 *   Fetch.title(user, host)            the `user@host` title line with its blinking cursor
 *   Fetch.lines(rows)                  stat lines: rows of [label, value HTML, detail HTML]
 *   Fetch.swatches()                   the strip of six Rust & slate swatches
 *   Fetch.rows(name, items, ramp)      one bar per item ([label, n]), the last strongest
 *   Fetch.stack(name, parts)           one stacked bar with a legend: parts [{k, v, c}]
 *   Fetch.panel(word, info, bars)      the whole panel's inside: logos and the info block, then the bars under a rule
 *   Fetch.RUST(), ACCENT, MATE, NEUTRAL, n(x)   the palettes and the number format
 */
window.Fetch = (() => {
  const { esc } = Shell;
  const n = x => (x || 0).toLocaleString();

  // muted palettes, a step off the app's: Rust & slate [light, dark]; ramps are a role colour mixed toward the page
  const RUST_SET = [["#9a5b3e", "#b48b5e", "#52707c", "#7f8b8d", "#735c50", "#a98a63"],
                    ["#b77455", "#c7a176", "#7392a0", "#9eaaac", "#957b6e", "#c2a37c"]];
  const ramp = (role, ks) => ks.map(k => `color-mix(in srgb,var(--${role}) ${k}%,var(--page))`);
  const ACCENT = ramp("accent", [100, 78, 60, 46, 34, 24]), MATE = ramp("mate", [100, 72, 50, 34, 24, 16]);
  const NEUTRAL = "var(--line2)";
  const RUST = () => RUST_SET[Shell.isDark() ? 1 : 0];

  let wordP = null;
  function word() {
    if (!wordP) wordP = fetch("/brand/logo.svg").then(r => (r.ok ? r.text() : ""), () => "").then(w =>
      // the wordmark's two fills become classes (CSS colours them); no title or label of its own: the panel has one
      w.replace(/fill="#3F80D0"/gi, 'class="hm-wa"').replace(/fill="#44B15B"/gi, 'class="hm-wb"')
        .replace(/<title>[\s\S]*?<\/title>/gi, "")
        .replace(/<svg\b[^>]*?(?=>)/i, t => t.replace(/\s(role|aria-label|class|width|height)="[^"]*"/g, "") + ' class="hm-word" aria-hidden="true" focusable="false"'));
    return wordP;
  }
  // the header carries the same mark: its ids are renamed so the two copies don't share them
  const mark = () => Shell.logoSVG().replace(/\bsf-mark-/g, "hm-mark-").replace(/<svg\b/i, '<svg class="hm-mark"');
  const logos = w => `<div class="hm-logos">${mark()}${w || ""}</div>`;

  const title = (user, host) => `<div class="hm-title"><span class="hm-name"><b>${esc(user)}</b><i>@</i>${esc(host)}</span><i class="hm-cur" aria-hidden="true"></i></div>`;
  const lines = rows => `<dl class="hm-kv">${rows.map(([k, v, d]) => `<dt>${k}</dt><dd><span class="v">${v}</span>${d ? ` <span class="d">${d}</span>` : ""}</dd>`).join("")}</dl>`;
  const swatches = () => `<div class="hm-sw" aria-hidden="true">${RUST().map(c => `<i style="background:${c}"></i>`).join("")}</div>`;

  function rows(name, items, colours = ACCENT) {
    if (!items.length) return "";
    const max = Math.max(1, ...items.map(y => y[1]));
    return `<section class="hm-sec"><h4>${name}</h4>${items.map(([y, c], i) =>   // newest strongest
      `<div class="hm-row"><span>${esc(y)}</span><span class="track"><i style="width:${(c / max * 100).toFixed(1)}%;background:${colours[Math.min(items.length - 1 - i, colours.length - 1)]}"></i></span><span class="c">${n(c)}</span></div>`).join("")}</section>`;
  }
  function stack(name, parts) {
    const total = parts.reduce((a, p) => a + p.v, 0); if (!total) return "";
    return `<section class="hm-sec"><h4>${name} <span class="tot">${n(total)}</span></h4>
      <div class="hm-stack">${parts.filter(p => p.v).map(p => `<i style="flex:${p.v};background:${p.c}" title="${esc(p.k)} ${n(p.v)}"></i>`).join("")}</div>
      <ul class="hm-leg">${parts.map(p => `<li><i style="background:${p.c}"></i>${esc(p.k)}<span>${n(p.v)} <em>${Math.round(p.v / total * 100)}%</em></span></li>`).join("")}</ul></section>`;
  }
  const panel = (w, info, bars) => `<div class="hm-top">${logos(w)}<div class="hm-info">${info}</div></div><div class="hm-bars">${bars}</div>`;

  return { word, logos, title, lines, swatches, rows, stack, panel, RUST, ACCENT, MATE, NEUTRAL, n };
})();
