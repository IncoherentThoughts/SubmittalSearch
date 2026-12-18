/* Shapes tab (#27, Jobs look): More Shapes tree in the left cell (#nav), cards in the centre (#main), the picked shape's details
 * in a right panel (#shSide, added here). Opens on the common stencils list; no landing scene (DESIGN.md › UI › Look).
 *   Shapes.init()       wire the tree, the panel and the SystemDraw-only toggle (once, after the page is built)
 *   Shapes.route(hash)  "#guide", "#/Folder/Stencil", "#shape/<name>" (that shape picked: Jobs' Shape panel links here),
 *                       old "#st-<n>", or "" for home
 *   Shapes.search(q)    show the shapes matching q
 *   Shapes.card(s, ks, hl, here, nolink)  a shape card. On the Shapes tab a click shows it in the right panel; elsewhere (Parts
 *                                         shows them in a part's details) the click opens the same details inside the card
 *   Shapes.details(s, ks, here, nolink)   the details HTML: path(s) with click-to-copy, open-stencil links, tags, part link
 * The picked shape's panel also lists its placements in past jobs (/api/jobs/placed): a thumbnail cropped to the shape per
 * sheet; a click opens that sheet in Jobs with every placement boxed (/jobs/#<job>/<section>/<sheet>/shape/<name>).
 *   Shapes.hilite(text, terms)            escape text, marking the terms */
(function () {
  "use strict";
  const { $, $$, esc, isDark, cp, ib } = Shell;
  const C = Catalog, { DATA, key, isSD } = C;
  const CHEV = `<svg class="chev" viewBox="0 0 12 12" aria-hidden="true"><path d="M4.5 2.5 8 6l-3.5 3.5" fill="none" stroke="currentColor" stroke-width="1.6" stroke-linecap="square"/></svg>`;
  const NOCHEV = `<span class="chev"></span>`;

  // stable deep links: #/Folder/Sub/Stencil (survive rebuilds, unlike numeric ids)
  const hashOf = k => "#/" + k.split(" › ").map(encodeURIComponent).join("/");
  const go = k => {
    const h = k === "guide" ? "#guide" : k === "home" ? "" : hashOf(k);
    if (location.hash === h) { App.setQ(""); route(h); } else location.hash = h;   // same hash (e.g. home during a search): no hashchange
  };
  const sdOnly = () => $("#sdOnly").checked;
  const main = () => $("#main");
  const plural = (n, w) => `${n.toLocaleString()} ${w}${n === 1 ? "" : "s"}`;

  const open = new Set(["SystemDraw", "Controllers and Devices", "Controllers and Devices › Devices"]);
  try { JSON.parse(localStorage.getItem("sf-open") || "[]").forEach(k => open.add(k)); } catch (e) {}
  function saveOpen() { try { localStorage.setItem("sf-open", JSON.stringify([...open])); } catch (e) {} }
  let current = null;            // stencil key, "guide", or null (home / search)
  let ctx = "";                  // the right panel's context cell for the view showing
  let REG = [], pick = null;     // cards on screen [{s, ks, here}]; the picked shape's id (name|img)
  const sid = s => s[0] + "|" + s[1];

  /* ---------------- tree (left cell) ---------------- */
  function renderNav() {
    const sd = sdOnly(), node = (k, label, on) => `<button class="node pin${on ? " on" : ""}" type="button" data-go="${k}"${on ? ' aria-current="page"' : ""}>${NOCHEV}<span class="n">${label}</span></button>`;
    const out = [`<div class="ch"><b>More Shapes</b><span style="flex:1"></span><span class="muted mono" style="font-size:11.5px">${C.TOTAL.toLocaleString()}</span></div><div class="tree">`,
      node("home", "Common stencils", current === null && !App.q.value.trim()), node("guide", "Guide and sources", current === "guide"), `<div class="treesep"></div>`];
    (function walk(list) {
      for (const n of list) {
        if (sd && !isSD(n.p)) continue;
        const c = C.cnt(n), own = isSD(n.p);
        if (n.f) {
          const ex = open.has(n.k);
          out.push(`<button class="node${own ? "" : " builtin"}" type="button" data-k="${esc(n.k)}" data-f="1" aria-expanded="${ex}">${CHEV}<span class="n">${esc(n.p.at(-1))}</span>${c ? `<span class="c">${c}</span>` : ""}</button>`);
          if (ex) { out.push(`<div class="kids">`); walk(n.kids); out.push(`</div>`); }
        } else {
          out.push(`<button class="node${own ? "" : " builtin"}${current === n.k ? " on" : ""}" type="button" data-k="${esc(n.k)}"${current === n.k ? ' aria-current="page"' : ""}>${NOCHEV}<span class="n">${esc(n.p.at(-1))}</span>${c ? `<span class="c">${c}</span>` : ""}</button>`);
        }
      }
    })(C.root.kids);
    $("#nav").innerHTML = out.join("") + "</div>";
  }

  /* ---------------- cards (centre) and details (right) ---------------- */
  function hilite(t, terms) { let s = esc(t); for (const w of terms) { if (!w) continue; s = s.replace(new RegExp("(" + w.replace(/[.*+?^${}()|[\]\\]/g, "\\$&") + ")", "ig"), "<mark>$1</mark>"); } return s; }
  function fmtDate(t) { return t ? new Date(t * 1000).toLocaleDateString(undefined, { year: "numeric", month: "short", day: "numeric" }) : ""; }
  const pathOf = (k, name) => ["More Shapes", ...k.split(" › "), ...(name ? [name] : [])];
  const pathCp = parts => cp(parts.join(" > "), parts.join(" › "));
  const minis = name => `<span class="umini" data-mk="${esc(Tags.shapeKey(name))}">${Tags.mini(Tags.shapeKey(name))}</span>`;

  // ks = stencil keys holding this shape; here = the stencil being viewed (no "open stencil" link for it)
  function card(s, ks, hl, here, nolink) {
    const [name, im, pn, ds, mf] = s; const src = C.img(im); const h = t => hl ? hilite(t, hl) : esc(t);
    const i = REG.push({ s, ks, here, nolink }) - 1;
    return `<div class="jcard card${pick === sid(s) && App.tab === "shapes" ? " on" : ""}"><button class="hit" type="button" data-ci="${i}" aria-pressed="${pick === sid(s) && App.tab === "shapes"}">
      <div class="pic">${src ? `<img loading="lazy" src="${src}" alt="">` : `<span class="none">no preview (line shape)</span>`}</div>
      <div class="cbody"><div class="sn">${h(name)}</div>${pn ? `<div class="pn">${h(pn)}</div>` : ""}${ds ? `<div class="ds">${h(ds)}</div>` : ""}${mf ? `<div class="ds">${h(mf)}</div>` : ""}${minis(name)}</div></button>
      <div class="path" hidden></div></div>`;
  }

  function details(s, ks, here, nolink) {
    const [name, , pn, ds, mf] = s, row = (k, v) => (v ? `<dt>${k}</dt><dd>${v}</dd>` : "");
    const paths = ks.map((k, i) => `<span class="sep"></span>${row(ks.length > 1 ? `Path ${i + 1}` : "Path", pathCp(pathOf(k, name)))}${k !== here ? `<dt></dt><dd><button class="lnk" type="button" data-go="${esc(k)}">Open stencil</button></dd>` : ""}`).join("");
    const part = !nolink && C.partFor(pn) ? `<button class="lnk" type="button" data-part="${esc(pn)}">Part details</button>` : "";
    return `<dl class="kv">${row("Part no.", pn ? cp(pn) : "")}${row("Desc.", esc(ds || ""))}${row("Maker", esc(mf || ""))}${paths}</dl>
      ${part ? `<p class="plink">${part}</p>` : ""}<div class="lab" style="margin:14px 0 6px">Tags</div>${Tags.row(Tags.shapeKey(name), true)}`;
  }

  function side() {
    const x = pick && REG.find(r => sid(r.s) === pick && !r.nolink);
    const det = x ? `<div class="cell hd pad shdet"><div style="display:flex;align-items:center;gap:6px"><span class="lab" style="flex:1">Shape</span>${ib("x", "shunpick", "Close")}</div>
        <h2 class="dname">${esc(x.s[0])}</h2>${details(x.s, x.ks, x.here)}</div>${placedCell(x.s[0])}`
      : REG.length ? `<div class="cell pad"><p class="muted" style="margin:0;font-size:13px">Pick a shape for its path, tags and part.</p></div>` : "";
    $("#shSide").innerHTML = x ? det + ctx : ctx + det;   // the picked shape on top, like the Jobs details cell
  }

  /* ---------------- placements in past jobs (right panel) ---------------- */
  const PLACED = {};             // master name -> /api/jobs/placed result (or its promise; null: failed)
  const PL_FIRST = 8;            // sheets shown before "Show all"
  let plAll = "";                // the name whose full list is open
  function placed(name) {
    if (!(name in PLACED)) PLACED[name] = fetch("/api/jobs/placed?m=" + encodeURIComponent(name)).then(r => r.ok ? r.json() : null, () => null)
      .then(d => { PLACED[name] = d; const c = $("#shPlaced"); if (c && c.dataset.m === name) c.outerHTML = placedCell(name); return d; });
    return PLACED[name];
  }
  // the thumbnail: the sheet's SVG with its view cropped round the first placement (SVG view fragment), 17:11 like Jobs' thumbs
  function crop(r) {
    const W = (+r.w || 17) * 72, H = (+r.h || 11) * 72, b = r.box;
    if (!b) return [0, 0, W, H];
    const pad = Math.max(36, 0.45 * Math.max(b[2], b[3]));
    let w = b[2] + 2 * pad, h = b[3] + 2 * pad;
    if (w / h < 17 / 11) w = h * 17 / 11; else h = w * 11 / 17;
    if (w > W) { w = W; h = W * 11 / 17; } if (h > H) { h = H; w = H * 17 / 11; }
    const cx = b[0] + b[2] / 2, cy = b[1] + b[3] / 2;
    const x = Math.min(Math.max(cx - w / 2, 0), W - w), y = Math.min(Math.max(cy - h / 2, 0), H - h);
    return [x, y, w, h].map(v => Math.round(v * 10) / 10);
  }
  const jobsHref = (r, name) => `/jobs/#${r.job_id}/${encodeURIComponent(r.tok)}/${r.key}/shape/${encodeURIComponent(name)}`;
  function placedCell(name) {
    const d = placed(name), wrap = body => `<div class="cell pad shplaced" id="shPlaced" data-m="${esc(name)}"><div class="ch"><b>In past jobs</b><span class="muted">${d && !(d instanceof Promise) && d.sheets.length ? d.sheets.length : ""}</span></div>${body}</div>`;
    if (d instanceof Promise) return wrap(`<p class="plnote">Loading…</p>`);
    if (!d) return wrap(`<p class="plnote">Could not load the placements.</p>`);
    if (!d.sheets.length) return wrap(`<p class="plnote">Not placed on any sheet in the job library.</p>`);
    const all = plAll === name, L = all ? d.sheets : d.sheets.slice(0, PL_FIRST);
    return wrap(`<p class="plnote">${plural(d.n, "placement")} on ${plural(d.sheets.length, "sheet")} in ${plural(d.jobs, "job")}, newest first. A sheet opens in Jobs with each one boxed.</p>
      <div class="exs">${L.map(r => `<a class="ex" href="${jobsHref(r, d.m)}" title="Open this sheet in Jobs, ${esc(d.m)} boxed">
        <span class="zm"><img loading="lazy" decoding="async" src="/jobs-data/${r.job_id}/${r.svg}#svgView(viewBox(${crop(r).join(",")}))" alt=""></span>
        <span class="em"><b>${esc(r.label)}</b><span>${esc(r.job)}${r.ids.length > 1 ? ` · ×${r.ids.length}` : ""}</span></span></a>`).join("")}</div>
      ${d.sheets.length > PL_FIRST ? `<button class="lnk plmore" type="button" data-act="plall">${all ? "Show fewer" : `Show all ${d.sheets.length} sheets`}</button>` : ""}`);
  }
  function select(i) {
    const x = REG[i]; if (!x) return;
    pick = pick === sid(x.s) ? null : sid(x.s);
    $$("#main .card").forEach(c => { const b = c.querySelector(".hit"), on = !!pick && sid(REG[+b.dataset.ci].s) === pick; c.classList.toggle("on", on); b.setAttribute("aria-pressed", on); });
    side();
  }
  function syncTab() { const on = App.tab === "shapes"; $("#finder").classList.toggle("shp", on); }
  // a fresh view: forget the old cards, keep the pick only if that shape is still showing
  function paint(head, body, context) {
    syncTab();
    ctx = context; main().innerHTML = `<div class="ch">${head}</div><div class="shbody">${body}</div>`;
    if (pick && !REG.some(r => sid(r.s) === pick)) pick = null;
    side(); main().scrollTop = 0;
  }
  const band = (lab, stat, sub, more = "") => `<div class="cell band pad"><div class="lab">${lab}</div><div class="stat">${stat}</div><div style="font-size:13px;opacity:.9">${sub}</div>${more}</div>`;
  const partial = () => C.PENDING ? `<p class="shnote">Partial catalog: ${C.PENDING} SystemDraw stencils (${esc(C.SITE.pendingSource)}) still being extracted; no count in the tree.</p>` : "";
  const catBand = () => band("Catalog", C.TOTAL.toLocaleString(), `shapes in ${C.NST} stencils`, partial());

  /* ---------------- views ---------------- */
  function showStencil(k) {
    current = k; REG = []; const st = DATA.st[k]; const p = k.split(" › ");
    for (let i = 1; i < p.length; i++) open.add(key(p.slice(0, i)));   // expand the tree to it
    renderNav();
    $(".node.on")?.scrollIntoView({ block: "nearest" });
    const head = `<h1 class="ell">${esc(p.at(-1))}</h1>`;
    if (!st || !st.src) {
      const why = p[0] === "My Shapes" ? "Your own stencil (Documents\\My Shapes); empty when the catalog was built." : isSD(p) ? "Not cataloged yet: its shapes arrive in the next update." : "Built-in Visio stencil: in the menu, not cataloged shape by shape.";
      paint(head, `<p class="empty">${why}</p>`, band("Stencil", "–", "shapes", `<dl class="kv" style="margin-top:12px"><dt>Path</dt><dd>${pathCp(pathOf(k))}</dd></dl>`));
      return;
    }
    const own = C.SITE.ownSource && st.src === C.SITE.ownSource;
    const ctxCell = band("Stencil", st.s.length.toLocaleString(), "shapes", `<dl class="kv" style="margin-top:12px">
      <dt>Path</dt><dd>${pathCp(pathOf(k))}</dd><dt>Source</dt><dd>${esc(DATA.src[st.src])}${own ? " (ours)" : ""}</dd>
      ${st.date ? `<dt>Dated</dt><dd>${fmtDate(st.date)}</dd>` : ""}<dt>File</dt><dd class="mono" style="font-size:12px">${esc(st.file)}</dd>
      ${st.dup.length ? `<dt>Also at</dt><dd>${st.dup.map(d => `<button class="lnk" type="button" data-go="${esc(d)}">${esc(d)}</button>`).join("<br>")}</dd>` : ""}</dl>`);
    paint(head + `<span style="flex:1"></span><span class="muted" style="font-size:12.5px;white-space:nowrap">${plural(st.s.length, "shape")}</span>`,
      `<div class="grid">${st.s.map(s => card(s, [k], null, k)).join("")}</div>`, ctxCell);
  }

  // one shape by its exact name (a sheet's master name, from Jobs' Shape panel): its cards, the first one picked.
  // Every stencil counts here, SystemDraw only or not; no exact name falls back to a search for it.
  function showShape(name) {
    const n = name.trim().toLowerCase();
    const groups = new Map();
    for (const r of C.INDEX) {
      if (r.s[0].trim().toLowerCase() !== n) continue;
      const g = sid(r.s); if (!groups.has(g)) groups.set(g, { s: r.s, ks: [] }); groups.get(g).ks.push(r.k);
    }
    const list = [...groups.values()];
    if (!list.length) { App.setQ(name.trim()); search(name.trim()); return; }
    current = null; REG = []; pick = sid(list[0].s); renderNav();
    paint(`<h1 class="ell">${esc(list[0].s[0])}</h1>`, `<div class="grid">${list.map(g => card(g.s, g.ks)).join("")}</div>`,
      band("Shape", list.length.toLocaleString(), list.length === 1 ? "card in the catalog" : "cards with this name (different pictures)"));
  }

  function search(q) {
    const terms = q.toLowerCase().split(/\s+/).filter(Boolean), sd = sdOnly();
    const hits = C.INDEX.filter(r => terms.every(w => r.t.includes(w) || Tags.text(Tags.shapeKey(r.s[0])).includes(w)) && (!sd || isSD(r.k.split(" › "))));
    // collapse identical shapes found in several stencil copies
    const groups = new Map();
    for (const h of hits) { const g = sid(h.s); if (!groups.has(g)) groups.set(g, { s: h.s, ks: [] }); groups.get(g).ks.push(h.k); }
    const list = [...groups.values()], shown = list.slice(0, 240);
    current = null; REG = []; renderNav();
    const head = `<h1 class="ell">${list.length ? `${plural(list.length, "shape")} match “${esc(q)}”` : `No shapes match “${esc(q)}”`}</h1>`;
    const body = list.length ? `<div class="grid">${shown.map(g => card(g.s, g.ks, terms)).join("")}</div>`
      : `<p class="empty">Try a part number fragment (ZN2, 24V), a maker, or fewer words.${sd ? " Or turn off <b>SystemDraw only</b>." : ""}</p>`;
    paint(head, body, band("Matches", list.length.toLocaleString(), list.length ? `in ${hits.length.toLocaleString()} stencil cop${hits.length === 1 ? "y" : "ies"}` : "shapes",
      list.length > shown.length ? `<p class="shnote">First ${shown.length} shown; add a word to narrow it.</p>` : ""));
  }

  // the landing scene is gone (DESIGN.md: Shapes opens without it); app.js still calls this after a theme change
  function sendTheme() { $$(".mugscene").forEach(f => f.contentWindow?.postMessage({ sfTheme: isDark() ? "dark" : "light" }, "*")); }

  const QUICK = [
    ["Controllers (ALC)", "SystemDraw › Controllers and Networking › SD ALC ZN Controllers"],
    ["OptiFlex controllers", "SystemDraw › Controllers and Networking › SD ALC Optiflex Controllers"],
    ["Valves", "Controllers and Devices › Devices › Valves › SD Valves"],
    ["Damper actuators (Belimo)", "Controllers and Devices › Devices › Dampers and Actuators › SD Belimo Actuators and Accessories"],
    ["Temp sensors (ALC)", "Controllers and Devices › Devices › Temperature Sensors, Transmitters, Thermostats › SD Temp Sensors - ALC"],
    ["Rnet / ZS sensors", "Controllers and Devices › Devices › Temperature Sensors, Transmitters, Thermostats › SD Rnet Sensors"],
    ["Relays (RIB)", "Controllers and Devices › Devices › Relays and Electrical › SD Relays - RIB, Enclosed"],
    ["Terminal blocks", "Controllers and Devices › Devices › Relays and Electrical › SD Terminal Blocks"],
    ["Control transformers", "Controllers and Devices › Devices › Transformers and Power Supplies › SD Control Transformers"],
    ["Current switches", "Controllers and Devices › Devices › Current Switches and Transducers › SD Current Switch"],
    ["Air side equipment", "Controllers and Devices › Devices › Mechanical Equipment › SD Air Side"],
    ["Cable", "Cable › SD Cable"],
  ];
  function home() {
    current = null; REG = []; renderNav();
    const q = QUICK.filter(([, k]) => DATA.st[k] && DATA.st[k].src);
    paint(`<h1>Common stencils</h1>`, `<ul class="quick">${q.map(([t, k]) => `<li><button class="qk" type="button" data-go="${esc(k)}"><b>${esc(t)}</b><span>${esc(k)}</span><i>${DATA.st[k].s.length}</i></button></li>`).join("")}</ul>`, catBand());
  }

  function guide() {
    current = "guide"; REG = []; renderNav();
    paint(`<h1>Guide and sources</h1>`, `<p class="lead">The tree is Visio's own More Shapes menu, read from the install on Nov 13, 2026. Pick a stencil or search all shapes; click a shape for its path.</p>
    <h2>Where the SystemDraw shapes come from</h2>
    <div class="tw"><table class="st"><thead><tr><th scope="col">In More Shapes</th><th scope="col">Comes from</th><th scope="col">Notes</th></tr></thead>
    <tr><td>Cable · Controllers and Devices · Misc · Reports · Riser</td><td>Installed SystemDraw (C:\\ProgramData\\SystemDraw\\Stencils\\SystemDraw)</td><td>Replaced when SystemDraw is reinstalled or updated. <b>Controllers and Devices › Controllers</b> is empty on this install.</td></tr>
    ${C.SITE.stencilRows}
    <tr><td>My Shapes › Favorites</td><td>Documents\\My Shapes</td><td>Your own stencil.</td></tr></table></div>
    <h2>Keys</h2>
    <p><span class="kbd">/</span> goes to the header search box, on every tab (not while typing in a field).</p>`, catBand());
  }

  function route(h) {
    let k = null;
    if (h === "#guide") return guide();
    if (h.startsWith("#shape/")) { let n = ""; try { n = decodeURIComponent(h.slice(7)); } catch (e) {} if (n.trim()) return showShape(n); }
    if (h.startsWith("#/")) { try { k = h.slice(2).split("/").map(decodeURIComponent).join(" › "); } catch (e) {} }
    else { const m = h.match(/^#st-(\d+)$/); if (m) k = C.stIds[+m[1]]; }   // old numeric links
    if (k && (DATA.st[k] || C.byKey[k])) showStencil(k); else home();
  }

  /* ---------------- wiring ---------------- */
  function init() {
    // the right panel belongs to this tab: shown only while it is
    $("#main").insertAdjacentHTML("afterend", `<aside class="col shside" id="shSide" aria-label="Shape details" aria-live="polite"></aside>`);
    // app.js routes to this tab with its own setTab (so paint() syncs too); other tabs switch through App.setTab
    const setTab = App.setTab;
    App.setTab = t => { setTab(t); syncTab(); };
    syncTab();

    $("#nav").addEventListener("click", e => {
      if (App.tab !== "shapes") return;
      const b = e.target.closest(".node"); if (!b || !b.dataset.k) return; const k = b.dataset.k;
      if (b.dataset.f) { open.has(k) ? open.delete(k) : open.add(k); saveOpen(); renderNav(); return; }
      go(k);
    });
    try { if (localStorage.getItem("sf-sd") === "0") $("#sdOnly").checked = false; } catch (e) {}
    $("#sdOnly").addEventListener("change", () => { renderNav(); try { localStorage.setItem("sf-sd", sdOnly() ? "1" : "0"); } catch (e) {} });
    document.addEventListener("click", e => {
      const g = e.target.closest("[data-go]"); if (g) { go(g.dataset.go); return; }
      if (e.target.closest("[data-act=plall]")) { const c = $("#shPlaced"); if (c) { plAll = plAll === c.dataset.m ? "" : c.dataset.m; c.outerHTML = placedCell(c.dataset.m); } return; }
      if (e.target.closest("[data-act=shunpick]")) { pick = null; $$("#main .card.on").forEach(c => { c.classList.remove("on"); c.querySelector(".hit").setAttribute("aria-pressed", false); }); side(); return; }
      const b = e.target.closest(".hit[data-ci]"); if (!b) return;
      if (App.tab === "shapes" && b.closest("#main") && !b.closest(".pdetail")) { select(+b.dataset.ci); return; }
      // elsewhere (a part's shapes): the details open inside the card
      const x = REG[+b.dataset.ci], d = b.parentElement.querySelector(".path"), on = d.hidden;
      d.innerHTML = on && x ? details(x.s, x.ks, x.here, x.nolink) : ""; d.hidden = !on;
      b.setAttribute("aria-pressed", on); b.parentElement.classList.toggle("on", on);
    });
    // mini chips on cards follow tag edits
    Tags.onChange(() => $$(".umini[data-mk]").forEach(m => { m.innerHTML = Tags.mini(m.dataset.mk); }));
  }

  window.Shapes = { init, route, search, card, details, hilite, sendTheme, CHEV, NOCHEV };
})();
