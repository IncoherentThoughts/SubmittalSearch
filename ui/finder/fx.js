/* Field examples tab (#26): the past-jobs index (/fx/data.json, built by tools\sd-history) as a grid of shape types and a detail panel.
 * Was a page of its own in an iframe; now a tab on the finder page sharing its search box, theme and tags.
 *   Fx.init()          build the tab's frame in #fx
 *   Fx.show(slug)      open the tab (route "#fx" or "#fx/<slug>"), opening that type's panel
 *   Fx.query(q)        search box changed while on this tab
 * Opening a type sets #fx/<slug> (replaceState); an example's sheet opens in Jobs at /jobs/#fx/<type>/<n>. */
(function () {
  "use strict";
  const { $, esc } = Shell;
  let D = null, cur = null, exI = 0, q0 = "", loading = null, want = "";
  const on = () => App.tab === "fx";
  const tk = m => Tags.shapeKey(m);
  const asset = u => /^(data:|\/|https?:)/.test(u) ? u : "/fx/" + u;   // data.json paths are relative to /fx/

  const chips = m => { const h = Tags.mini(tk(m)); return h ? `<span class="utags">${h}</span>` : ""; };
  function slug(m) { return "t-" + m.toLowerCase().replace(/[^a-z0-9]+/g, "-").replace(/^-|-$/g, ""); }
  function hay0(t) { return (t.m + " " + t.cat + " " + t.tags.join(" ") + " " + t.parts.map(p => p[0] + " " + p[4] + " " + p[5]).join(" ")).toLowerCase(); }
  // aliases (labels + point names from past jobs), with drawing abbreviations spelled out so "outside air" finds "OA Damper"
  const ABBR = { oa: "outside air", ra: "return air", sa: "supply air", ea: "exhaust air", da: "discharge air", ma: "mixed air", sf: "supply fan", rf: "return fan", ef: "exhaust fan", temp: "temperature" };
  function alKey(a) { a = a.toLowerCase(); return a + " " + a.split(/[\s\/]+/).map(w => ABBR[w] || "").join(" "); }
  // a type matches when every word is in its own text, or in that text plus ONE alias (words never span two aliases)
  function hit(t, q) {
    if (t._h0 == null) { t._h0 = hay0(t); t._ak = (t.al || []).map(alKey); }
    const h = t._h0 + " " + Tags.text(tk(t.m));
    return q.every(w => h.includes(w)) || t._ak.some(k => q.every(w => h.includes(w) || k.includes(w)));
  }

  function render() {
    if (!D) return;
    const grid = $("#fxgrid");
    const q = q0.trim().toLowerCase().split(/\s+/).filter(Boolean), only = $("#exonly").checked;
    const L = D.types.filter(t => (!only || t.ex.length) && hit(t, q));
    $("#fxcnt").textContent = `${L.length} shown`;
    // matched only through an alias: show the first alias that completes the match
    const viaAl = t => {
      const h = t._h0 + " " + Tags.text(tk(t.m)); if (!q.length || q.every(w => h.includes(w))) return "";
      const i = t._ak.findIndex(k => q.every(w => h.includes(w) || k.includes(w))); return i < 0 ? "" : t.al[i];
    };
    grid.innerHTML = L.length ? L.map(t => {
      const th = t.ex.find(e => e.th), va = viaAl(t);
      return `<button type="button" class="card" role="listitem" data-m="${esc(t.m)}" aria-pressed="${!!cur && cur.m === t.m}">
        <div class="im">${th ? `<img src="${esc(asset(th.th))}" alt="" loading="lazy">` : "<i>no drawing in pilot</i>"}</div>
        <div class="tx"><b>${esc(t.m)}</b>${chips(t.m)}<small>${t.nj} job${t.nj > 1 ? "s" : ""} · last ${esc(t.last)}${t.tags.length ? " · " + esc(t.tags.join(", ")) : ""}</small>${va ? `<small class="al">Labelled “${esc(va)}”</small>` : ""}</div></button>`;
    }).join("")
      : `<p class="empty">Nothing matches. Try a tag prefix (MTE) or part of a part number.</p>`;
  }

  function short(p) { const a = p.split("\\"); return "…\\" + a.slice(-2).join("\\"); }
  function openType(m, fromHash) {
    cur = D.types.find(t => t.m === m); exI = 0; if (!cur) return;
    if (!fromHash) history.replaceState(null, "", "#fx/" + slug(m));
    $("#fxgrid").querySelectorAll(".card").forEach(c => c.setAttribute("aria-pressed", String(c.dataset.m === m)));
    const t = cur, tr = t.traced || {}, tot = t.n;
    const usual = t.no_part >= tot / 2 ? "Usually no part assigned." : "";
    const panel = $("#fxpanel");
    panel.innerHTML = `<div class="ph"><h2>${esc(t.m)}</h2><button type="button" class="x" id="pclose">Close</button></div>
    <div class="pb">
      ${Tags.row(tk(t.m), true)}
      <p class="lead">Placed ${tot} time${tot > 1 ? "s" : ""} in ${t.nj} job${t.nj > 1 ? "s" : ""}, last ${esc(t.last)}${t.tags.length ? `. Usually tagged <b>${esc(t.tags[0])}</b>${t.tags.length > 1 ? " (also " + esc(t.tags.slice(1).join(", ")) + ")" : ""}` : ""}. ${(tr.glue || 0) + (tr.inferred || 0) + (tr.linked || 0)} of ${tot} wired back to a controller.</p>
      ${(t.al || []).length ? `<div class="where" title="Nearby text labels and controller point names on past jobs">Also labelled: ${esc(t.al.join(", "))}</div>` : ""}
      ${t.where ? `<div class="where">${esc(t.where)}</div>` : ""}
      <h3>Examples</h3>
      ${t.ex.length ? `<div class="exs">${t.ex.map((e, i) => `<div class="ex${i === 0 ? " sel" : ""}" data-i="${i}">
        <button type="button" class="zm" data-i="${i}" aria-label="Open the full sheet">${e.th ? `<img src="${esc(asset(e.th))}" alt="">` : ""}</button>
        <div class="meta"><b>${esc(e.tag || "untagged")} · ${esc(e.page)}</b>${esc(e.job)} · ${esc(e.date)} · ${esc(e.by)}<br>
        <span class="path" tabindex="0" data-copy="${esc(e.path)}" title="Click to copy the full path">${esc(short(e.path))}</span></div></div>`).join("")}</div>`
        : `<p class="note">No pilot drawing yet: see the job list below.</p>`}
      <div id="fxtr"></div>
      <h3>Typical parts</h3>
      ${t.parts.length ? `<div class="tw"><table><thead><tr><th>Part</th><th>Description</th><th class="n">Jobs</th><th class="n">Last</th></tr></thead><tbody>
        ${t.parts.map(p => `<tr><td><code>${esc(p[0])}</code><br><span class="mfr">${esc(p[5])}</span>${p[6] ? "" : ' <span class="gone" title="Not in the current parts export">not in catalog</span>'}</td><td>${esc(p[4])}</td><td class="n">${p[1]}</td><td class="n">${esc(p[3])}</td></tr>`).join("")}
        </tbody></table></div>` : ""}
      <p class="note">${usual || (t.no_part ? `${t.no_part} of ${tot} placements had no part assigned.` : "")} Parts checked against ${esc(D.parts_source)}.</p>
      <h3>Every job</h3>
      <details class="all"><summary>${t.cites.length} job${t.cites.length > 1 ? "s" : ""}, newest first</summary>
        ${t.cites.map(c => `<div class="cite"><b>${esc(c.job)}</b> <span>${esc(c.date)} · ${esc(c.by)}</span><ul>${c.sheets.map(s => `<li>${esc(s.file.replace(".vsdx", ""))} › ${esc(s.page)}${s.n > 1 ? ` (${s.n})` : ""}</li>`).join("")}</ul></div>`).join("")}
      </details>
    </div>`;
    panel.hidden = false; $("#fxmain").classList.add("open"); panel.scrollTop = 0; showTrace();
    $("#pclose").addEventListener("click", closePanel);
  }
  function closePanel() {
    $("#fxpanel").hidden = true; $("#fxmain").classList.remove("open"); cur = null;
    if (on()) history.replaceState(null, "", "#fx");
    $("#fxgrid").querySelectorAll(".card").forEach(c => c.setAttribute("aria-pressed", "false"));
  }
  function showTrace() {
    const e = cur.ex[exI], box = $("#fxtr"); if (!e) { box.innerHTML = ""; return; }
    const ps = e.paths || (e.steps && e.steps.length ? [{ pt: "", io: "", steps: e.steps }] : []);
    const INF = "From the cable's own tags, not a drawn connection";
    const arrow = s => {
      const tip = s.k === "link" ? (s.s || "Linked by a note") : [s.k === "cable" ? "Cable" : "Wire", s.s].filter(Boolean).join(": ") + (s.inf ? " · " + INF : "");
      return `<span class="a${s.inf ? " inf" : ""}" title="${esc(tip)}" role="img" aria-label="${esc("to, " + tip)}"></span>`;
    };
    const node = s => {
      const tip = [s.s, s.page && s.page !== e.page ? "Sheet: " + s.page : "", s.inf ? INF : ""].filter(Boolean).join("\n");
      return `<span class="n ${s.k}${s.inf ? " inf" : ""}"${tip ? ` title="${esc(tip)}"` : ""}><b>${esc(s.t)}${s.n > 1 ? ` <i>×${s.n}</i>` : ""}</b>${s.s ? `<small>${esc(s.s)}</small>` : ""}</span>`;
    };
    const segs = st => { const o = [`<li>${node(st[0])}</li>`]; for (let i = 1; i + 1 < st.length; i += 2) o.push(`<li>${arrow(st[i])}${node(st[i + 1])}</li>`); return o.join(""); };
    box.innerHTML = `<h3>Wiring back to the controller</h3>${ps.length ? `<div class="trace">${ps.map(p => `<div>
      ${p.pt || ps.length > 1 ? `<p class="pt"><b>${esc(p.pt || "Point")}</b>${p.io ? ` <code>${esc(p.io)}</code>` : ""}</p>` : ""}
      <ol>${segs(p.steps)}</ol></div>`).join("")}</div>`
      : `<p class="note">Not wired to a controller on these sheets (often a mechanical symbol or a power item).</p>`}`;
  }
  function sel() { $("#fxpanel").querySelectorAll(".ex").forEach(x => x.classList.toggle("sel", +x.dataset.i === exI)); showTrace(); }
  // the Jobs tab's viewer opens the example at its sheet, boxes drawn (#3)
  function openSheet(m, i) { location.href = "/jobs/#fx/" + encodeURIComponent(m) + "/" + i; }

  function openSlug(sl) { const t = sl && D.types.find(t => slug(t.m) === sl); if (t) openType(t.m, true); }
  function load() {
    return loading || (loading = fetch("/fx/data.json").then(r => { if (!r.ok) throw new Error("HTTP " + r.status); return r.json(); }).then(d => {
      D = d; $("#fxsub").textContent = `${d.types.length} shapes from ${d.jobs} SystemDraw jobs · drawings from all ${d.rendered.length} rendered jobs`;
      render();
    }, () => { $("#fxsub").textContent = "Could not load /fx/data.json"; }));
  }
  function show(sl) {
    App.setTab("fx"); App.q.value = q0; want = sl || "";
    load().then(() => { if (D && on() && want) openSlug(want); want = ""; });
  }
  function query(v) { q0 = v; render(); }

  function init() {
    $("#fx").innerHTML = `<div class="cell fxbar"><div class="sub" id="fxsub">Loading the index…</div><span id="fxcnt" class="muted"></span>
        <label class="tog"><input type="checkbox" id="exonly" checked> With drawings only</label></div>
      <div class="cell fxmain" id="fxmain"><div class="grid scroll" id="fxgrid" role="list"></div><aside class="panel scroll" id="fxpanel" hidden aria-live="polite"></aside></div>`;
    $("#exonly").addEventListener("change", render);
    $("#fxgrid").addEventListener("click", e => { const c = e.target.closest(".card"); if (c) openType(c.dataset.m); });
    $("#fxpanel").addEventListener("click", e => {
      if (e.target.closest("[data-copy],.utags")) return;   // copy is the shell's, tags are Tags'
      const z = e.target.closest(".zm"); if (z) { exI = +z.dataset.i; sel(); openSheet(cur.m, exI); return; }
      const x = e.target.closest(".ex"); if (x) { exI = +x.dataset.i; sel(); }
    });
    document.addEventListener("keydown", e => { if (e.key === "Escape" && cur && on()) closePanel(); });
    Tags.onChange(() => { if (D) render(); });
  }

  window.Fx = { init, show, query };
})();
