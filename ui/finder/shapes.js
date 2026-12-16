/* Shapes tab (#26): the More Shapes menu as a tree (#nav), stencils of shape cards, search, the guide and the landing scene (#main).
 *   Shapes.init()       wire the tree, the SystemDraw-only toggle and the menu button (once, after the page is built)
 *   Shapes.route(hash)  "#guide", "#/Folder/Stencil", old "#st-<n>", or "" for home
 *   Shapes.search(q)    show the shapes matching q
 *   Shapes.card(s, ks, hl, here, nolink)  a shape card (Parts shows them in a part's details)
 *   Shapes.hilite(text, terms)            escape text, marking the terms */
(function () {
  "use strict";
  const { $, $$, esc, isDark } = Shell;
  const C = Catalog, { DATA, key, isSD } = C;
  const CHEV = `<svg class="chev" viewBox="0 0 12 12" aria-hidden="true"><path d="M4.5 2.5 8 6l-3.5 3.5" fill="none" stroke="currentColor" stroke-width="1.6" stroke-linecap="square"/></svg>`;
  const NOCHEV = `<span class="chev"></span>`;

  // stable deep links: #/Folder/Sub/Stencil (survive rebuilds, unlike numeric ids)
  const hashOf = k => "#/" + k.split(" › ").map(encodeURIComponent).join("/");
  const go = k => { location.hash = k === "guide" ? "#guide" : k === "home" ? "" : hashOf(k); };
  const sdOnly = () => $("#sdOnly").checked;
  const main = () => $("#main");

  const open = new Set(["SystemDraw", "Controllers and Devices", "Controllers and Devices › Devices"]);
  try { JSON.parse(localStorage.getItem("sf-open") || "[]").forEach(k => open.add(k)); } catch (e) {}
  function saveOpen() { try { localStorage.setItem("sf-open", JSON.stringify([...open])); } catch (e) {} }
  let current = null;

  function renderNav() {
    const sd = sdOnly();
    const out = [`<button class="node navlink${current === "guide" ? " on" : ""}" data-go="guide"${current === "guide" ? ' aria-current="page"' : ""}>${NOCHEV}<span class="n">Guide and sources</span></button><h2>More Shapes</h2>`];
    (function walk(list) {
      for (const n of list) {
        if (sd && !isSD(n.p)) continue;
        const c = C.cnt(n), own = isSD(n.p);
        if (n.f) {
          const ex = open.has(n.k);
          out.push(`<button class="node${own ? "" : " builtin"}" data-k="${esc(n.k)}" data-f="1" aria-expanded="${ex}">${CHEV}<span class="n">${esc(n.p.at(-1))}</span>${c ? `<span class="c">${c}</span>` : ""}</button>`);
          if (ex) { out.push(`<div class="kids">`); walk(n.kids); out.push(`</div>`); }
        } else {
          out.push(`<button class="node${own ? "" : " builtin"}${current === n.k ? " on" : ""}" data-k="${esc(n.k)}"${current === n.k ? ' aria-current="page"' : ""}>${NOCHEV}<span class="n">${esc(n.p.at(-1))}</span>${c ? `<span class="c">${c}</span>` : ""}</button>`);
        }
      }
    })(C.root.kids);
    $("#nav").innerHTML = out.join("");
  }

  function setNav(on) {
    $("#nav").classList.toggle("closed", !on); $("#finder").classList.toggle("navoff", !on);
    $("#menuBtn").setAttribute("aria-expanded", on); $("#menuBtn").textContent = on ? "‹ Hide menu" : "Menu ›";
    try { localStorage.setItem("sf-nav", on ? "1" : "0"); } catch (e) {}
  }

  function crumb(p) {
    const parts = ["More Shapes", ...p];
    return `<div class="crumb" aria-label="Location in Visio">${parts.map((x, i) => i === parts.length - 1 ? `<b>${esc(x)}</b>` : `<span>${esc(x)}</span><span class="sep">›</span>`).join("")}
    <button class="copy cp" type="button" data-copy="${esc(parts.join(" > "))}">Copy path</button></div>`;
  }
  function hilite(t, terms) { let s = esc(t); for (const w of terms) { if (!w) continue; s = s.replace(new RegExp("(" + w.replace(/[.*+?^${}()|[\]\\]/g, "\\$&") + ")", "ig"), "<mark>$1</mark>"); } return s; }
  function fmtDate(t) { return t ? new Date(t * 1000).toLocaleDateString(undefined, { year: "numeric", month: "short", day: "numeric" }) : ""; }
  function partLink(pn) { return C.partFor(pn) ? `<div class="partlink"><button class="lnk" type="button" data-part="${esc(pn)}">Part details</button></div>` : ""; }

  // a shape card: click it to show / hide where the shape lives in More Shapes
  // ks = stencil keys holding this shape; here = the stencil being viewed (no "open stencil" link for it)
  function card(s, ks, hl, here, nolink) {
    const [name, im, pn, ds, mf] = s; const src = C.img(im); const h = t => hl ? hilite(t, hl) : esc(t);
    const rows = ks.map(k => {
      const parts = ["More Shapes", ...k.split(" › "), name];
      return `<div class="row"><div class="p">${parts.map(esc).join(` <span class="sep">›</span> `)}</div>
      <div><button class="copy cp" type="button" data-copy="${esc(parts.join(" > "))}">Copy path</button>${k !== here ? ` <button class="lnk" data-go="${esc(k)}">Open stencil</button>` : ""}</div></div>`;
    }).join("");
    return `<div class="card"><button class="hit" type="button" aria-expanded="false"><div class="pic">${src ? `<img loading="lazy" src="${src}" alt="">` : `<span class="none">no preview (line shape)</span>`}</div>
    <div class="cbody"><div class="sn">${h(name)}</div>${pn ? `<div class="pn">${h(pn)}</div>` : ""}${ds ? `<div class="ds">${h(ds)}</div>` : ""}${mf ? `<div class="ds">${h(mf)}</div>` : ""}
    <div class="more">${CHEV}<span>${ks.length > 1 ? `Path (${ks.length} places)` : "Path"}</span></div></div></button>
    ${Tags.row(Tags.shapeKey(name))}${nolink ? "" : partLink(pn)}<div class="path" hidden>${rows}</div></div>`;
  }

  function showStencil(k) {
    current = k; const st = DATA.st[k]; const p = k.split(" › ");
    for (let i = 1; i < p.length; i++) open.add(key(p.slice(0, i)));   // expand the tree to it
    renderNav();
    $(".node.on")?.scrollIntoView({ block: "nearest" });
    if (!st || !st.src) {
      main().innerHTML = crumb(p) + `<h1>${esc(p.at(-1))}</h1><p class="lead">${p[0] === "My Shapes" ? "Your own stencil (Documents\\My Shapes). It had no shapes in it when this catalog was built." : isSD(p) ? "Not cataloged yet: its shapes arrive in the next update." : "Built-in Visio stencil: in the menu, not cataloged shape by shape."}</p>`;
      return;
    }
    const dup = st.dup.length ? `<div class="note">Same shapes also at: ${st.dup.map(d => `<button class="lnk" data-go="${esc(d)}">${esc(d)}</button>`).join(" · ")}</div>` : "";
    main().innerHTML = crumb(p) + `<h1>${esc(p.at(-1))}</h1>
     <div class="meta"><span class="mpill ${C.SITE.ownSource && st.src === C.SITE.ownSource ? "own" : ""}">${esc(DATA.src[st.src])}</span><span>${st.s.length} shapes</span>${st.date ? `<span>file dated ${fmtDate(st.date)}</span>` : ""}<span class="file">${esc(st.file)}</span></div>
     ${dup}<div class="grid">${st.s.map(s => card(s, [k], null, k)).join("")}</div>`;
    main().scrollTop = 0;
  }

  function search(q) {
    const terms = q.toLowerCase().split(/\s+/).filter(Boolean), sd = sdOnly();
    const hits = C.INDEX.filter(r => terms.every(w => r.t.includes(w) || Tags.text(Tags.shapeKey(r.s[0])).includes(w)) && (!sd || isSD(r.k.split(" › "))));
    // collapse identical shapes found in several stencil copies
    const groups = new Map();
    for (const h of hits) { const g = h.s[0] + "|" + h.s[1]; if (!groups.has(g)) groups.set(g, { s: h.s, ks: [] }); groups.get(g).ks.push(h.k); }
    const list = [...groups.values()], shown = list.slice(0, 240);
    current = null; renderNav();
    main().innerHTML = `<h1>${list.length ? `${list.length.toLocaleString()} shape${list.length === 1 ? "" : "s"} match “${esc(q)}”` : `No shapes match “${esc(q)}”`}</h1>
     ${list.length ? "" : `<p class="lead">Try a part number fragment (ZN2, 24V), a maker, or fewer words.${sd ? ` Or turn off <b>SystemDraw only</b>.` : ""}</p>`}
     <div class="meta">${list.length ? `<span>${hits.length.toLocaleString()} placements across stencil copies</span>` : ""}${list.length > shown.length ? `<span>showing first ${shown.length}; add a word to narrow it</span>` : ""}</div>
     <div class="grid">${shown.map(g => card(g.s, g.ks, terms)).join("")}</div>`;
    main().scrollTop = 0;
  }

  // the landing scene lives in the data folder; tell it which theme is showing
  function sendTheme() { $$(".mugscene").forEach(f => f.contentWindow?.postMessage({ sfTheme: isDark() ? "dark" : "light" }, "*")); }
  function home() {
    current = null; renderNav();
    main().innerHTML = `<div class="hero"><h1 class="sr">Shapes</h1>
      <iframe class="mugscene" src="/aurora-scene.html" title="${esc(C.SITE.sceneTitle)}"></iframe></div>`;
    $(".mugscene").addEventListener("load", sendTheme);
  }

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
  function guide() {
    current = "guide"; renderNav();
    const q = QUICK.filter(([, k]) => DATA.st[k] && DATA.st[k].src);
    main().innerHTML = `<h1>Guide and sources</h1>
    ${C.PENDING ? `<div class="note"><b>Partial catalog.</b> ${C.PENDING} SystemDraw stencils (${esc(C.SITE.pendingSource)}) are still being extracted; they show in the tree with no count.</div>` : ""}<p class="lead">The tree is Visio's own More Shapes menu, read from the install on Nov 13, 2026. Pick a stencil, or search all ${C.TOTAL.toLocaleString()} shapes in ${C.NST} stencils. Click a shape for its path.</p>
    <h2>Common stencils</h2><ul class="quick">${q.map(([t, k]) => `<li><button class="qk" data-go="${esc(k)}"><b>${esc(t)}</b><span>${esc(k)}</span></button></li>`).join("")}</ul>
    <h2>Where the SystemDraw shapes come from</h2>
    <div class="tw"><table class="st"><thead><tr><th scope="col">In More Shapes</th><th scope="col">Comes from</th><th scope="col">Notes</th></tr></thead>
    <tr><td>Cable · Controllers and Devices · Misc · Reports · Riser</td><td>Installed SystemDraw (C:\\ProgramData\\SystemDraw\\Stencils\\SystemDraw)</td><td>Replaced when SystemDraw is reinstalled or updated. <b>Controllers and Devices › Controllers</b> is empty on this install.</td></tr>
    ${C.SITE.stencilRows}
    <tr><td>My Shapes › Favorites</td><td>Documents\\My Shapes</td><td>Your own stencil.</td></tr></table></div>`;
    main().scrollTop = 0;
  }

  function route(h) {
    let k = null;
    if (h === "#guide") return guide();
    if (h.startsWith("#/")) { try { k = h.slice(2).split("/").map(decodeURIComponent).join(" › "); } catch (e) {} }
    else { const m = h.match(/^#st-(\d+)$/); if (m) k = C.stIds[+m[1]]; }   // old numeric links
    if (k && (DATA.st[k] || C.byKey[k])) showStencil(k); else home();
  }

  function init() {
    $("#nav").addEventListener("click", e => {
      if (App.tab !== "shapes") return;
      const b = e.target.closest(".node"); if (!b || !b.dataset.k) return; const k = b.dataset.k;
      if (b.dataset.f) { open.has(k) ? open.delete(k) : open.add(k); saveOpen(); renderNav(); return; }
      go(k);
    });
    try { if (localStorage.getItem("sf-sd") === "0") $("#sdOnly").checked = false; } catch (e) {}
    $("#sdOnly").addEventListener("change", () => { renderNav(); try { localStorage.setItem("sf-sd", sdOnly() ? "1" : "0"); } catch (e) {} });
    try { setNav(localStorage.getItem("sf-nav") !== "0"); } catch (e) { setNav(true); }
    $("#menuBtn").addEventListener("click", () => setNav($("#nav").classList.contains("closed")));
    document.addEventListener("click", e => {
      const g = e.target.closest("[data-go]"); if (g) { go(g.dataset.go); return; }
      const b = e.target.closest(".hit"); if (!b) return;
      const on = b.getAttribute("aria-expanded") !== "true"; b.setAttribute("aria-expanded", on);
      b.parentElement.querySelector(".path").hidden = !on; b.parentElement.classList.toggle("open", on);
    });
  }

  window.Shapes = { init, route, search, card, hilite, sendTheme, CHEV, NOCHEV };
})();
