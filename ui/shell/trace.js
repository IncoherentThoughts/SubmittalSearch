/* A field example's wiring trace (#40), shared by the Field examples tab and the example's sheet in Jobs.
 *   Trace.html(paths, opt)  HTML of every path as a vertical chain: device → hops → controller. Each hop's description
 *                           (cable, wire or the note that links two sheets) sits on the rail between the two nodes.
 *     paths   [{pt, io, steps:[node, hop, node, …]}] from /fx/data.json or /api/jobs/fx
 *     opt.page   the sheet being shown: a node on another sheet says which
 *     opt.href   page => link for that sheet, or "" (a node on another sheet of the example becomes a link to it)
 * Node: {k: dev|node|ctrl, t, s, n, page, inf}; hop: {k: cable|wire|link, s, inf}. inf = from the cable's own tags. */
(function () {
  "use strict";
  const esc = Shell.esc;
  const INF = "inferred from the cable's tags, not a drawn connection";

  function node(s, opt) {
    const other = s.page && opt.page && s.page !== opt.page, h = other && opt.href ? opt.href(s.page) : "";
    const pg = other ? (h ? `<a class="tr-pg" href="${esc(h)}" title="Go to this sheet">${esc(s.page)} →</a>` : `<span class="tr-pg">on ${esc(s.page)}</span>`) : "";
    return `<li class="tr-n ${esc(s.k || "node")}${s.inf ? " inf" : ""}"${s.inf ? ` title="${esc(INF)}"` : ""}>
      <b>${esc(s.t || "?")}${s.n > 1 ? ` <i>×${s.n}</i>` : ""}</b>${s.s ? `<small>${esc(s.s)}</small>` : ""}${pg}</li>`;
  }
  function hop(s) {
    const what = s.k === "link" ? "" : s.k === "cable" ? "Cable" : "Wire";
    const txt = s.k === "link" ? (s.s || "Linked by a note") : s.s;
    return `<li class="tr-h ${esc(s.k || "wire")}${s.inf ? " inf" : ""}"${s.inf ? ` title="${esc(INF)}"` : ""}>
      ${what ? `<em>${what}</em>` : ""}${txt ? `<span>${esc(txt)}</span>` : ""}</li>`;
  }
  function html(paths, opt = {}) {
    if (!paths || !paths.length) return `<p class="tr-none">Not wired to a controller here (often mechanical or power).</p>`;
    return `<div class="trace">${paths.map(p => {
      const st = p.steps || [], li = [];
      st.forEach((s, i) => li.push(i % 2 ? hop(s) : node(s, opt)));
      return `<div class="tr-p">${p.pt || paths.length > 1 ? `<p class="tr-pt"><b>${esc(p.pt || "Point")}</b>${p.io ? `<code>${esc(p.io)}</code>` : ""}</p>` : ""}<ol>${li.join("")}</ol></div>`;
    }).join("")}</div>`;
  }

  window.Trace = { html };
})();
