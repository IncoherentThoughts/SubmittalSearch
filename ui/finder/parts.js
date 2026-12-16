/* Parts tab (#26): makers in #nav, the parts list and a part's details in #main.
 *   Parts.init()       wire the nav, the list and the "Part details" links on shape cards
 *   Parts.show()       open the tab (route "#parts")
 *   Parts.query(q)     search box changed while on this tab */
(function () {
  "use strict";
  const { $, $$, esc } = Shell;
  const C = Catalog, P = C.parts, { pnorm } = C;
  let q0 = "", mfr = "", custom = false, sel = null, hits = [];
  const on = () => App.tab === "parts";
  const pdate = iso => { if (!iso) return ""; const d = new Date(iso); return isNaN(d) ? iso : d.toLocaleDateString(undefined, { year: "numeric", month: "short", day: "numeric" }); };

  function show() {
    App.setTab("parts"); App.q.value = q0;
    if (!P.list && !P.err) {
      $("#nav").innerHTML = `<h2>Parts</h2>`; $("#main").innerHTML = `<h1>Parts</h1><p class="lead">Loading the parts catalog…</p>`;
      return;   // init's partsReady hook shows it once loaded
    }
    renderNav(); render();
  }
  function query(v) { q0 = v; render(); }

  function renderNav() {
    if (!P.list) { $("#nav").innerHTML = `<h2>Parts</h2>`; return; }
    const by = new Map(); let cu = 0;
    for (const p of P.list) { by.set(p.Manufacturer, (by.get(p.Manufacturer) || 0) + 1); if (p.Source === "Custom") cu++; }
    const nd = (label, n, sel, attr) => `<button class="node${sel ? " on" : ""}" type="button" ${attr}${sel ? ' aria-current="true"' : ""}>${Shapes.NOCHEV}<span class="n">${esc(label)}</span><span class="c">${n.toLocaleString()}</span></button>`;
    $("#nav").innerHTML = `<h2>Parts</h2>` + nd("All parts", P.list.length, !mfr && !custom, 'data-pm=""') + nd("Custom parts", cu, custom, 'data-pcustom="1"')
      + `<h2>Makers</h2>` + [...by].sort((a, b) => a[0].localeCompare(b[0])).map(([m, n]) => nd(m, n, mfr === m && !custom, `data-pm="${esc(m)}"`)).join("");
  }

  function render() {
    const main = $("#main");
    if (P.err) { main.innerHTML = `<h1>Parts</h1><div class="note">The parts catalog didn't load (${esc(P.err)}). Check config.local.json, run the parts tool's check, then reload.</div>`; return; }
    if (!P.list) return;
    const q = q0.trim(), qn = pnorm(q), words = q.toLowerCase().split(/\s+/).filter(Boolean), out = [];
    for (const p of P.list) {
      if (mfr && p.Manufacturer !== mfr || custom && p.Source !== "Custom") continue;
      let s; if (!q) s = 1; else if (qn && p._n === qn) s = 100; else if (qn && p._n.startsWith(qn)) s = 80; else if (qn && p._n.includes(qn)) s = 60;
      else if (qn && pnorm(p.ID).includes(qn)) s = 50; else if (words.every(w => p._t.includes(w) || Tags.text(Tags.partKey(p)).includes(w))) s = 30; else continue;
      out.push([s, p]);
    }
    out.sort((a, b) => b[0] - a[0] || a[1].PartNumber.length - b[1].PartNumber.length || a[1].PartNumber.localeCompare(b[1].PartNumber));
    hits = out.map(x => x[1]); const shown = hits.slice(0, 150), hl = q ? words : null;
    const h = t => hl ? Shapes.hilite(t, hl) : esc(t);
    if (sel && !hits.includes(sel)) sel = null;
    if (!sel && q && hits.length) sel = hits[0];
    const M = P.meta, w = M.warnings || [], behind = w.some(x => /after the export/.test(x)), scope = custom ? "Custom parts" : mfr || "";
    const title = q ? (hits.length ? `${hits.length.toLocaleString()} part${hits.length === 1 ? "" : "s"} match “${esc(q)}”` : `No parts match “${esc(q)}”`) : (scope ? esc(scope) : "Parts catalog");
    main.innerHTML = `<h1>${title}</h1>
     <div class="meta"><span class="mpill${behind ? " behind" : ""}">${behind ? "Behind the parts DB" : "Current"}</span>${q && scope ? `<span>in ${esc(scope)}</span>` : ""}<span>${(M.count || P.list.length).toLocaleString()} parts</span><span>export saved ${esc(pdate(M.sourceModified))}</span><span class="file">${esc(M.sourceName || "")}</span></div>
     ${behind ? `<div class="note"><b>Behind the parts DB.</b> The DB changed after this export, so parts added or changed since ${esc(pdate(M.sourceModified))} are missing or stale. Re-export parts from SystemDraw.</div>` : ""}
     <div class="psplit"><div>${shown.length ? `<div class="plist" role="listbox" aria-label="Parts">${shown.map((p, i) => `<button class="prow" type="button" role="option" data-pi="${i}" aria-selected="${p === sel}">
       <span class="pn">${h(p.PartNumber)}${p.Source === "Custom" ? '<span class="tag">CUSTOM</span>' : ""}</span><span class="sn" style="font-weight:400">${h(p.Manufacturer)}</span>
       <span class="ds">${h(p.Description)}${p.Category ? ` · ${esc(p.Category)}` : ""}${Tags.mini(Tags.partKey(p))}</span></button>`).join("")}</div>`
       : `<p class="lead">Try part of the number (AFB24 instead of AFB24-SR-S), a maker, or fewer words. Parts added after this export aren't here yet.</p>`}
       ${hits.length > shown.length ? `<p class="lead">Showing the first ${shown.length}. Search, or pick a maker, to narrow it.</p>` : ""}</div>
     <aside class="pdetail" aria-live="polite">${sel ? detail(sel) : `<p class="lead" style="margin:0">Pick a part to see what Assign Part writes and which shapes use it.</p>`}</aside></div>`;
  }

  function detail(p) {
    const dup = (P.byNum.get(p._n) || []).length;
    const cmd = `python -I xmlassign.py "<drawing>.vsdx" "*" <TAG> --part "${p.PartNumber.replace(/"/g, '\\"')}" --mfr "${p.Manufacturer}"`;
    const f = [["PartID", p.ID], ["PartNumber", p.PartNumber], ["Manufacturer", p.Manufacturer], ["Description", p.Description], ["SubmittalSheet", p.Cutsheet],
      ["InstallationDetails", p.InstallationDetails], ["Category", p.Category], ["IsCustomPart", p.Source === "Custom" ? "True" : "False"]];
    const shapes = C.shapesFor(p);
    return `<h2>${esc(p.PartNumber)}</h2>${Tags.row(Tags.partKey(p), true)}
     <div class="ds" style="margin-top:-6px">${esc(p.Manufacturer)}${p.Vendor && p.Vendor !== p.Manufacturer ? ` · bought from ${esc(p.Vendor)}` : ""}</div>
     <div>${esc(p.Description)}</div>
     <div class="pbtns"><button class="copy cp" type="button" data-copy="${esc(p.PartNumber)}">Copy part number</button><button class="copy cp" type="button" data-copy="${esc(p.ID)}">Copy PartID</button></div>
     ${dup > 1 ? `<div class="note" style="margin:0"><b>${dup} records share this part number.</b> Name the maker or PartID when assigning.</div>` : ""}
     <h3>Shapes that use this part</h3>
     ${shapes.length ? `<div class="grid">${shapes.slice(0, 12).map(x => Shapes.card(x.s, x.ks, null, null, true)).join("")}</div>${shapes.length > 12 ? `<p class="lead" style="margin:0">${shapes.length - 12} more; search the Shapes tab for ${esc(p.PartNumber)}.</p>` : ""}` : `<p class="lead" style="margin:0">No stencil shape carries this part number. Assign it to a generic shape of the right type.</p>`}
     <h3>What Assign Part writes on the shape</h3>
     <table class="st pf">${f.map(([k, v]) => `<tr><td>${k}</td><td class="v">${v ? `<span class="cv">${esc(v)}</span>` : '<span class="muted">(blank)</span>'}</td></tr>`).join("")}</table>
     <h3>Assign without the dialog</h3>
     <pre class="cmd">${esc(cmd)}</pre>
     <div class="pbtns"><button class="copy cp" type="button" data-copy="${esc(cmd)}">Copy command</button></div>
     <p class="lead" style="margin:0;font-size:12.5px">Put the device tag (PS-1) in place of &lt;TAG&gt;; for many shapes, list them in a CSV and use <code>--batch</code>. Then open and save the drawing once (an instrument list regen does it) so SystemDraw copies the part into ProjectInfo.db, which lists and BOMs read.</p>`;
  }

  function init() {
    $("#nav").addEventListener("click", e => {
      const b = e.target.closest("[data-pm],[data-pcustom]"); if (!b || !on()) return;
      custom = !!b.dataset.pcustom; mfr = custom ? "" : b.dataset.pm; renderNav(); render(); $("#main").scrollTop = 0;
    });
    $("#main").addEventListener("click", e => {
      const r = e.target.closest(".prow"); if (!r || !on()) return;
      sel = hits[+r.dataset.pi];
      $$(".prow").forEach(x => x.setAttribute("aria-selected", x === r)); $(".pdetail").innerHTML = detail(sel);
      if (matchMedia("(max-width:900px)").matches) $(".pdetail").scrollIntoView({ block: "start" });
    });
    // "Part details" on a shape card (Shapes tab, or a part's own shapes)
    document.addEventListener("click", e => {
      const pl = e.target.closest("[data-part]"); if (!pl) return;
      const m = C.partFor(pl.dataset.part); if (!m) return;
      sel = m[0]; q0 = sel.PartNumber; mfr = ""; custom = false;
      if (on()) { App.q.value = q0; renderNav(); render(); } else if (location.hash === "#parts") show(); else location.hash = "parts";
      $("#main").scrollTop = 0;
    });
    // once the catalog is in, redraw shape cards already on screen so they get their part links
    C.partsReady.then(() => { if (App.tab === "shapes") App.refresh(); else if (on()) show(); });
  }

  window.Parts = { init, show, query };
})();
