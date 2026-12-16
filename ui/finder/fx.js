/* Field examples tab (#26, Jobs look #29): the past-jobs index (/fx/data.json, built by tools\sd-history) as a grid of shape-type
 * cards in the centre (Jobs card style) and the selected type's details in the right column (summary, tags, examples, wiring, parts, jobs).
 *   Fx.init()          build the tab's frame in #fx, plus its header bits (count by the search box, "With drawings only" in the tools)
 *   Fx.show(slug)      open the tab (route "#fx" or "#fx/<slug>"), opening that type's details
 *   Fx.query(q)        search box changed while on this tab
 * Opening a type sets #fx/<slug> (replaceState); an example's sheet opens in Jobs at /jobs/#fx/<type>/<n>, which shows this tab and
 * comes back to #fx/<slug>. The search is kept for the browser tab (sessionStorage) so it is still there on the way back. */
(function () {
  "use strict";
  const { $, $$, esc, ib, cp } = Shell;
  const QK = "sf-fxq";
  let q0 = ""; try { q0 = sessionStorage.getItem(QK) || ""; } catch (e) {}
  let D = null, ERR = "", cur = null, exI = 0, loading = null, want = "", shown = 0;
  const on = () => App.tab === "fx";
  const tk = m => Tags.shapeKey(m);
  const asset = u => /^(data:|\/|https?:)/.test(u) ? u : "/fx/" + u;   // data.json paths are relative to /fx/
  const plural = (n, w) => `${n} ${w}${n === 1 ? "" : "s"}`;

  const slug = Shell.fxSlug;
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

  /* ---------------- centre: the card grid ---------------- */
  function card(t, q) {
    const th = t.ex.find(e => e.th), h = t._h0 + " " + Tags.text(tk(t.m));
    // matched only through an alias: show the first alias that completes the match
    const ai = !q.length || q.every(w => h.includes(w)) ? -1 : t._ak.findIndex(k => q.every(w => h.includes(w) || k.includes(w)));
    const mini = Tags.mini(tk(t.m));
    return `<button type="button" class="jcard fcard" role="listitem" data-m="${esc(t.m)}" aria-pressed="${!!cur && cur.m === t.m}">
      <span class="th">${th ? `<img src="${esc(asset(th.th))}" alt="" loading="lazy" decoding="async">` : `<i>No drawing</i>`}</span>
      <span class="meta"><span class="nm">${esc(t.m)}</span>
        <span class="sub">${[plural(t.nj, "job"), "last " + t.last, t.tags.join(", ")].filter(Boolean).map(esc).join(" · ")}</span>
        ${ai >= 0 ? `<span class="al">as “${esc(t.al[ai])}”</span>` : ""}${mini ? `<span class="utags">${mini}</span>` : ""}</span></button>`;
  }
  function render() {
    const grid = $("#fxgrid");
    if (!D) { grid.innerHTML = `<p class="empty">${esc(ERR || "Loading…")}</p>`; return; }
    const q = q0.trim().toLowerCase().split(/\s+/).filter(Boolean), only = $("#exonly").checked;
    const L = D.types.filter(t => (!only || t.ex.length) && hit(t, q));
    shown = L.length; count();
    grid.innerHTML = L.length ? `<div class="fgrid">${L.map(t => card(t, q)).join("")}</div>` : `<p class="empty">No shape matches.</p>`;
  }
  function count() { $("#fxcnt").textContent = D ? `${shown} shown` : ""; }

  /* ---------------- right column: overview, or the selected type ---------------- */
  function side() {
    const a = $("#fxside");
    if (!cur) {
      a.innerHTML = `<div class="cell band pad"><div class="lab">Shape types</div><div class="stat">${D ? D.types.length : "…"}</div>
        <div class="bsub">${D ? `${esc(D.jobs)} SystemDraw jobs · ${D.rendered.length} with drawings` : esc(ERR || "Loading…")}</div></div>
        <div class="cell pad hint"><div class="lab">Field examples</div><p>Pick a card for its examples, wiring and typical parts.</p></div>`;
      return;
    }
    const t = cur, tr = t.traced || {}, tot = t.n, wired = (tr.glue || 0) + (tr.inferred || 0) + (tr.linked || 0);
    const row = (k, v) => (v ? `<dt>${k}</dt><dd>${v}</dd>` : "");
    const noPart = t.no_part >= tot / 2 ? "Usually no part." : t.no_part ? `No part on ${t.no_part} of ${tot}.` : "";
    a.innerHTML = `<div class="cell hd pad fxhead"><div class="hrow"><span class="lab">Shape</span>${ib("x", "fxclose", "Close (Esc)")}</div>
        <h2 class="dname">${esc(t.m)}</h2>${Tags.row(tk(t.m), true)}
        <dl class="kv">${row("Placed", `${tot}× in ${plural(t.nj, "job")}`)}${row("Last", esc(t.last))}
          ${row("Tag", t.tags.length ? `<b>${esc(t.tags[0])}</b>${t.tags.length > 1 ? " (also " + esc(t.tags.slice(1).join(", ")) + ")" : ""}` : "")}
          ${row("Wired", `${wired} of ${tot} to a controller`)}
          ${row("Labels", esc((t.al || []).join(", ")))}${row("Stencil", esc(t.where || ""))}</dl></div>
      <div class="cell grow scroll fxbody">
        <div class="ch"><b>Examples</b><span class="muted">${t.ex.length || ""}</span></div>
        ${t.ex.length ? `<div class="exs">${t.ex.map((e, i) => `<div class="ex${i === exI ? " sel" : ""}" data-i="${i}">
          <button type="button" class="zm" data-i="${i}" aria-label="Open the sheet in Jobs" title="Open the sheet in Jobs">${e.th ? `<img src="${esc(asset(e.th))}" alt="">` : ""}</button>
          <div class="em"><b>${esc(e.tag || "untagged")} · ${esc(e.page)}</b><span>${esc(e.job)} · ${esc(e.date)} · ${esc(e.by)}</span>
          ${cp(e.path, short(e.path))}</div></div>`).join("")}</div>`
          : `<p class="note">No drawing yet; see every job below.</p>`}
        <div id="fxtr"></div>
        <div class="ch"><b>Typical parts</b></div>
        ${t.parts.length ? `<div class="tw"><table><thead><tr><th>Part</th><th>Description</th><th class="n">Jobs</th><th class="n">Last</th></tr></thead><tbody>
          ${t.parts.map(p => `<tr><td><code>${esc(p[0])}</code><br><span class="mfr">${esc(p[5])}</span>${p[6] ? "" : ' <span class="gone" title="Not in the current parts export">not in catalog</span>'}</td><td>${esc(p[4])}</td><td class="n">${p[1]}</td><td class="n">${esc(p[3])}</td></tr>`).join("")}
          </tbody></table></div>` : ""}
        <p class="note">${noPart ? noPart + " " : ""}Checked against ${esc(D.parts_source)}.</p>
        <div class="ch"><b>Every job</b><span class="muted">${t.cites.length}</span></div>
        <details class="all"><summary>${plural(t.cites.length, "job")}, newest first</summary>
          ${t.cites.map(c => `<div class="cite"><b>${esc(c.job)}</b> <span>${esc(c.date)} · ${esc(c.by)}</span><ul>${c.sheets.map(s => `<li>${esc(s.file.replace(".vsdx", ""))} › ${esc(s.page)}${s.n > 1 ? ` (${s.n})` : ""}</li>`).join("")}</ul></div>`).join("")}
        </details></div>`;
    showTrace();
  }

  function short(p) { const a = p.split("\\"); return "…\\" + a.slice(-2).join("\\"); }
  function openType(m, fromHash) {
    const t = D.types.find(t => t.m === m); if (!t) return;
    cur = t; exI = 0;
    if (!fromHash) history.replaceState(null, "", "#fx/" + slug(m));
    pressed(); side(); $("#fx").classList.add("open");
    const b = $(".fxbody"); if (b) b.scrollTop = 0;
  }
  function closePanel() {
    cur = null; $("#fx").classList.remove("open");
    if (on()) history.replaceState(null, "", "#fx");
    pressed(); side();
  }
  function pressed() { $$("#fxgrid .fcard").forEach(c => c.setAttribute("aria-pressed", String(!!cur && c.dataset.m === cur.m))); }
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
    box.innerHTML = `<div class="ch"><b>Wiring</b><span class="muted ell">${esc(e.tag || "untagged")}</span></div>${ps.length ? `<div class="trace">${ps.map(p => `<div>
      ${p.pt || ps.length > 1 ? `<p class="pt"><b>${esc(p.pt || "Point")}</b>${p.io ? ` <code>${esc(p.io)}</code>` : ""}</p>` : ""}
      <ol>${segs(p.steps)}</ol></div>`).join("")}</div>`
      : `<p class="note">Not wired to a controller here (often mechanical or power).</p>`}`;
  }
  function sel() { $$("#fxside .ex").forEach(x => x.classList.toggle("sel", +x.dataset.i === exI)); showTrace(); }
  // the Jobs tab's viewer opens the example at its sheet, boxes drawn (#3)
  function openSheet(m, i) { location.href = "/jobs/#fx/" + encodeURIComponent(m) + "/" + i; }

  function openSlug(sl) { const t = sl && D.types.find(t => slug(t.m) === sl); if (t) openType(t.m, true); }
  function load() {
    return loading || (loading = fetch("/fx/data.json").then(r => { if (!r.ok) throw new Error("HTTP " + r.status); return r.json(); }).then(d => {
      D = d; render(); side();
    }, () => { ERR = "Could not load /fx/data.json"; render(); side(); }));
  }
  function show(sl) {
    App.setTab("fx"); App.q.value = q0; want = sl || "";
    if (!want && cur) closePanel();
    load().then(() => { if (D && on() && want) openSlug(want); want = ""; });
  }
  function query(v) { q0 = v; try { sessionStorage.setItem(QK, v); } catch (e) {} render(); }

  function init() {
    $("#fx").innerHTML = `<div class="cell fxgrid scroll" id="fxgrid" role="list" aria-label="Shape types"></div>
      <aside class="col fxside" id="fxside" aria-live="polite"></aside>`;
    // header bits for this tab: shown only while #fx is
    $(".top .sbox").insertAdjacentHTML("beforeend", `<span class="lab" id="fxcnt" style="white-space:nowrap" aria-live="polite"></span>`);
    $("#sdToggle").insertAdjacentHTML("afterend", `<label class="toggle" id="fxToggle"><input type="checkbox" id="exonly" checked> With drawings only</label>`);
    const sync = () => { const h = $("#fx").hidden; $("#fxcnt").hidden = h; $("#fxToggle").hidden = h; };
    new MutationObserver(sync).observe($("#fx"), { attributes: true, attributeFilter: ["hidden"] }); sync();
    render(); side();
    $("#exonly").addEventListener("change", render);
    $("#fxgrid").addEventListener("click", e => { const c = e.target.closest(".fcard"); if (c && D) openType(c.dataset.m); });
    $("#fxside").addEventListener("click", e => {
      if (e.target.closest("[data-copy],.utags")) return;   // copy is the shell's, tags are Tags'
      if (e.target.closest("[data-act=fxclose]")) { closePanel(); return; }
      const z = e.target.closest(".zm"); if (z) { exI = +z.dataset.i; sel(); openSheet(cur.m, exI); return; }
      const x = e.target.closest(".ex"); if (x) { exI = +x.dataset.i; sel(); }
    });
    document.addEventListener("keydown", e => { if (e.key === "Escape" && cur && on()) closePanel(); });
    Tags.onChange(() => { if (D) render(); });
  }

  window.Fx = { init, show, query };
})();
