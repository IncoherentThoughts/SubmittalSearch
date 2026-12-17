/* Parts tab (#26, Jobs look #28): makers in #nav (left cell); #main holds the part list (centre cell) and the details panel (right).
 *   Parts.init()       wire the nav, the list and the "Part details" links on shape cards
 *   Parts.show()       open the tab (route "#parts")
 *   Parts.query(q)     search box changed while on this tab
 * Standard parts (Catalog.std): a mate-coloured tag and row edge in the list, their own cell in the details, and the header's
 * "Standard only" box, which also lists standard parts the SystemDraw export doesn't have. */
(function () {
  "use strict";
  const { $, $$, esc, cp } = Shell;
  const C = Catalog, P = C.parts, { pnorm } = C;
  const S = C.std;
  let q0 = "", mfr = "", custom = false, sel = null, hits = [], stdOnly = false;
  try { stdOnly = localStorage.getItem("sf-std") === "1"; } catch (e) {}
  const on = () => App.tab === "parts";
  const pdate = iso => { if (!iso) return ""; const d = new Date(iso); return isNaN(d) ? iso : d.toLocaleDateString(undefined, { year: "numeric", month: "short", day: "numeric" }); };
  const behind = () => (P.meta.warnings || []).some(x => /after the export/.test(x));
  // #main as two cells: the list and the details panel (parts.css styles #main:has(> .pv))
  const frame = (list, side) => `<div class="pv"><section class="cell plcell" aria-label="Parts">${list}</section><aside class="col pside" id="pside" aria-live="polite">${side}</aside></div>`;

  // pn: open on that part (route "#parts/<part number>"), searched for and picked; one not in the catalog is just searched for
  let want = null;
  function show(pn) {
    if (pn !== undefined) { want = pn; Shell.sq(pn); }
    if (want !== null && P.list) {
      const m = C.partFor(want);
      sel = m ? m[0] : null; mfr = ""; custom = false; want = null; if (m) Shell.sq(m[0].PartNumber);
    }
    q0 = Shell.sq(); App.setTab("parts"); App.q.value = q0;
    if (!P.list && !P.err) {
      $("#nav").innerHTML = `<h2>Parts</h2>`; $("#main").innerHTML = frame(`<p class="empty">Loading parts…</p>`, "");
      return;   // init's partsReady hook shows it once loaded
    }
    $("#stdToggle").hidden = !S.list; $("#stdOnly").checked = stdOnly;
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
    if (P.err) { main.innerHTML = frame(`<p class="empty">Parts catalog didn't load (${esc(P.err)}). Check config.local.json and the parts tool's check, then reload.</p>`, ""); return; }
    if (!P.list) return;
    const q = q0.trim(), qn = pnorm(q), words = q.toLowerCase().split(/\s+/).filter(Boolean), out = [];
    const std = stdOnly && !!S.list;
    for (const p of std ? P.list.concat(S.extra) : P.list) {
      if (std && !p._std) continue;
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
    const M = P.meta, late = behind(), scope = (custom ? "Custom parts" : mfr || "All parts") + (std ? " · standard" : "");
    const fresh = `<span class="pfresh${late ? " behind" : ""}" title="Parts export saved ${esc(pdate(M.sourceModified))}">${late ? "Behind the parts DB" : "Current"}</span>`;
    const list = `<div class="ch"><b class="ell">${esc(scope)}</b><span class="muted mono pcount">${q ? `${hits.length.toLocaleString()} match${hits.length === 1 ? "" : "es"}` : hits.length.toLocaleString()}</span><span style="flex:1"></span>${fresh}</div>
      <div class="scroll plist" id="plist">${late ? `<p class="pnote">Parts DB changed after this export (${esc(pdate(M.sourceModified))}): newer parts are missing or stale. Re-export parts from SystemDraw.</p>` : ""}
      ${shown.length ? `<div role="listbox" aria-label="Parts">${shown.map((p, i) => `<button class="prow${p._std ? " std" : ""}" type="button" role="option" data-pi="${i}" aria-selected="${p === sel}">
       <span class="pn">${h(p.PartNumber)}${p.Source === "Custom" ? '<span class="tag">CUSTOM</span>' : ""}${stdTag(p)}</span><span class="mk">${h(p.Manufacturer)}</span>
       <span class="ds">${h(p.Description)}${p.Category ? ` · ${esc(p.Category)}` : ""}${p._nosd ? "" : Tags.mini(Tags.partKey(p))}</span></button>`).join("")}</div>`
       : q ? `<p class="empty">No parts match “${esc(q)}”. Try part of the number (AFB24, not AFB24-SR-S), a maker or fewer words. Parts added after the export aren't here.</p>` : `<p class="empty">No parts here.</p>`}
      ${hits.length > shown.length ? `<p class="pmore">First ${shown.length} shown. Search or pick a maker to narrow.</p>` : ""}</div>`;
    main.innerHTML = frame(list, side());
  }

  // standard parts (company list): a mate-coloured tag, and their own cell in the details panel
  const stdTag = p => !p._std ? "" : `<span class="tag std" title="On the company standard parts list${p._nosd ? "; not in the SystemDraw parts export" : ""}">${p._std.Preferred ? "PREFERRED" : "STANDARD"}</span>${p._nosd ? '<span class="tag">NOT IN SD</span>' : ""}`;
  function stdCell(p) {
    const r = p._std, row = (k, v) => (v ? `<dt>${k}</dt><dd>${esc(v)}</dd>` : "");
    return `<div class="cell pad pstd"><div class="lab">${r.Preferred ? "Standard part · preferred" : "Standard part"}</div><dl class="kv">
      ${row("Section", [r.Category, r.Subcategory].filter(Boolean).join(" › "))}${row("Distributor", r.Distributor)}${row("Range", r.Range)}${row("Signal", r.Signal)}
      ${Object.keys(r).filter(k => /.Price$/.test(k)).map(k => row(k.slice(0, -5).toUpperCase() + " price", r[k])).join("")}${row("Notes", r.Notes)}
      ${r.Link && /^https?:/.test(r.Link) ? `<dt>Link</dt><dd><a href="${esc(r.Link)}" target="_blank" rel="noopener noreferrer">Product page</a></dd>` : ""}</dl></div>`;
  }
  function stdDetail(p) {
    return `<div class="cell hd pad"><div class="lab" style="margin-bottom:8px">Standard part</div><h2 class="pname">${esc(p.PartNumber)}</h2>
      <div class="pdesc">${esc(p.Description)}</div><dl class="kv">${p.Manufacturer ? `<dt>Maker</dt><dd>${esc(p.Manufacturer)}</dd>` : ""}<dt>Part no.</dt><dd>${cp(p.PartNumber)}</dd></dl></div>
      ${stdCell(p)}<div class="cell pad"><p class="muted psm">Not in the SystemDraw parts export, so it can't be assigned. Add it to the parts DB first, or use the nearest SystemDraw part.</p></div>`;
  }

  // the right panel: the catalog band until a part is picked, then the part's details
  function side() {
    if (sel) return detail(sel);
    const M = P.meta;
    if (stdOnly && S.list) {
      const on = P.list.filter(p => p._std).length;
      return `<div class="cell band pad pstdband"><div class="lab">Standard parts</div><div class="stat">${S.list.length.toLocaleString()}</div>
        <div style="font-size:13px;opacity:.9">${S.list.length - S.extra.length} in SystemDraw · ${S.extra.length} not</div>
        ${S.meta.site_last_updated ? `<div style="font-size:12px;opacity:.8;margin-top:4px">List updated ${esc(pdate(S.meta.site_last_updated))} · copied ${esc(pdate(S.meta.fetched))}</div>` : ""}</div>
      <div class="cell pad"><p class="muted" style="margin:0;font-size:13px">${on.toLocaleString()} catalog records carry a standard part number. Pick a part for its details.</p></div>`;
    }
    return `<div class="cell band pad"><div class="lab">Parts</div><div class="stat">${(M.count || P.list.length).toLocaleString()}</div>
      <div style="font-size:13px;opacity:.9">Export saved ${esc(pdate(M.sourceModified))}</div>${M.sourceName ? `<div class="mono ell" style="font-size:11.5px;opacity:.8;margin-top:4px" title="${esc(M.sourceName)}">${esc(M.sourceName)}</div>` : ""}</div>
      <div class="cell pad"><p class="muted" style="margin:0;font-size:13px">Pick a part to see what Assign Part writes and which shapes use it.</p></div>`;
  }

  // the stencil shapes this part is most often found attached to (glued, or through a cable) in past jobs: thumbnails to their Shapes page
  function attachedCell(p) {
    const a = C.attachedTo(p, 3);
    if (!a.length) return "";
    const pl = (n, w) => `${n} ${w}${n === 1 ? "" : "s"}`;
    return `<div class="cell pad pattach"><div class="lab">Often attached to</div><div class="atgrid">${a.map(x => {
      const src = C.img(x.s[1]);
      return `<a class="at" href="#shape/${encodeURIComponent(x.s[0])}" title="Open ${esc(x.s[0])} on the Shapes tab. Attached in ${pl(x.jobs, "job")}, ${pl(x.n, "sheet")}">
        <span class="pic">${src ? `<img loading="lazy" src="${src}" alt="">` : `<span class="none">no preview</span>`}</span>
        <span class="an">${esc(x.s[0])}</span><span class="aj">${pl(x.jobs, "job")}</span></a>`; }).join("")}</div></div>`;
  }

  function detail(p) {
    if (p._nosd) return stdDetail(p);
    const dup = (P.byNum.get(p._n) || []).length;
    const cmd = `python -I xmlassign.py "<drawing>.vsdx" "*" <TAG> --part "${p.PartNumber.replace(/"/g, '\\"')}" --mfr "${p.Manufacturer}"`;
    const f = [["PartID", p.ID], ["PartNumber", p.PartNumber], ["Manufacturer", p.Manufacturer], ["Description", p.Description], ["SubmittalSheet", p.Cutsheet],
      ["InstallationDetails", p.InstallationDetails], ["Category", p.Category], ["IsCustomPart", p.Source === "Custom" ? "True" : "False"]];
    const shapes = C.shapesFor(p);
    const row = (k, v) => (v ? `<dt>${k}</dt><dd>${v}</dd>` : "");
    return `<div class="cell hd pad"><div class="lab" style="margin-bottom:8px">Part${p.Source === "Custom" ? " · custom" : ""}</div>
      <h2 class="pname">${esc(p.PartNumber)}</h2>
      <div class="pdesc">${esc(p.Description)}</div>
      <dl class="kv">${row("Part no.", cp(p.PartNumber))}${row("PartID", cp(p.ID))}${row("Maker", esc(p.Manufacturer))}
      ${p.Vendor && p.Vendor !== p.Manufacturer ? row("Bought from", esc(p.Vendor)) : ""}${row("Category", esc(p.Category || ""))}</dl></div>
     ${p._std ? stdCell(p) : ""}${attachedCell(p)}
     <div class="cell scroll grow pad pdetail">
      ${Tags.row(Tags.partKey(p), true)}
      ${dup > 1 ? `<p class="pnote">${dup} records share this part number: name the maker or PartID when assigning.</p>` : ""}
      <div class="lab">Shapes that use it</div>
      ${shapes.length ? `<div class="grid">${shapes.slice(0, 12).map(x => Shapes.card(x.s, x.ks, null, null, true)).join("")}</div>${shapes.length > 12 ? `<p class="muted psm">${shapes.length - 12} more; search the Shapes tab for ${esc(p.PartNumber)}.</p>` : ""}` : `<p class="muted psm">No stencil shape carries this part number. Use a generic shape of the right type.</p>`}
      <div class="lab">Assign Part writes</div>
      <dl class="kv pf">${f.map(([k, v]) => `<dt>${k}</dt><dd>${v ? `<span class="mono">${esc(v)}</span>` : '<span class="muted">(blank)</span>'}</dd>`).join("")}</dl>
      <div class="lab">Assign without the dialog</div>
      <pre class="cmd">${esc(cmd)}</pre>
      <div><button class="copy cp" type="button" data-copy="${esc(cmd)}">Copy command</button></div>
      <p class="muted psm">&lt;TAG&gt; is the device tag (PS-1); for many shapes use a CSV with <code>--batch</code>. Then open and save the drawing once (an instrument list regen does) so SystemDraw copies the part into ProjectInfo.db for lists and BOMs.</p></div>`;
  }

  function init() {
    $("#stdOnly").addEventListener("change", e => {
      stdOnly = e.target.checked; try { localStorage.setItem("sf-std", stdOnly ? "1" : "0"); } catch (x) {}
      if (on()) render();
    });
    $("#nav").addEventListener("click", e => {
      const b = e.target.closest("[data-pm],[data-pcustom]"); if (!b || !on()) return;
      custom = !!b.dataset.pcustom; mfr = custom ? "" : b.dataset.pm; renderNav(); render();
    });
    $("#main").addEventListener("click", e => {
      const r = e.target.closest(".prow"); if (!r || !on()) return;
      sel = hits[+r.dataset.pi];
      $$(".prow").forEach(x => x.setAttribute("aria-selected", x === r)); $("#pside").innerHTML = detail(sel);
      if (matchMedia("(max-width:900px)").matches) $("#pside").scrollIntoView({ block: "start" });
    });
    // "Part details" on a shape card (Shapes tab, or a part's own shapes)
    document.addEventListener("click", e => {
      const pl = e.target.closest("[data-part]"); if (!pl) return;
      const m = C.partFor(pl.dataset.part); if (!m) return;
      sel = m[0]; q0 = sel.PartNumber; mfr = ""; custom = false; Shell.sq(q0);
      if (on()) { App.q.value = q0; renderNav(); render(); } else if (location.hash === "#parts") show(); else location.hash = "parts";
      $("#main").scrollTop = 0;
    });
    // once the catalog is in, redraw shape cards already on screen so they get their part links
    C.partsReady.then(() => { if (App.tab === "shapes") App.refresh(); else if (on()) show(); });
  }

  window.Parts = { init, show, query };
})();
