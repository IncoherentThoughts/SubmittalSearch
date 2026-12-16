/* User tags (#26), shared by Shapes, Parts and Field examples. Kept by the local server (GET / PUT /api/tags, one entry per key
 * {k, t:[...]}), cached in localStorage. Shapes and field examples share a key by shape name.
 *   Tags.shapeKey(name) "s:<name>"   Tags.partKey(part) "p:<PartID>"
 *   Tags.of(k) list   Tags.text(k) lower-case text for search   Tags.save(k, list)
 *   Tags.row(k, big)  chips with remove buttons and "+ Tag" (a .utags[data-tk] row: clicks are handled here)
 *   Tags.mini(k)      plain chips
 *   Tags.onChange(fn) after any change (re-render lists that show mini chips)
 *   Tags.onSearch     fn(tag): a chip was clicked to search for it (set by the page) */
(function () {
  "use strict";
  const { esc } = Shell;
  const PAL_N = 14;
  function thash(s) { let h = 2166136261; for (const c of s) { h ^= c.codePointAt(0); h = Math.imul(h, 16777619); } return h >>> 0; }
  const tcls = t => "tc" + (thash(t.toLowerCase()) % PAL_N);
  const shapeKey = n => "s:" + String(n).trim().toLowerCase();
  const partKey = p => "p:" + p.ID;

  let TAGS = new Map(), TT = new Map();
  const TQ = new Map(), subs = [];
  try { TAGS = new Map(JSON.parse(localStorage.getItem("sf-tags") || "[]")); } catch (e) {}
  const of = k => TAGS.get(k) || [];
  const text = k => TT.get(k) || "";
  function rebuild() { TT = new Map([...TAGS].map(([k, v]) => [k, v.join(" ").toLowerCase()])); }
  rebuild();

  function row(k, big) {
    return `<div class="utags${big ? " big" : ""}" data-tk="${esc(k)}">${of(k).map(t => `<span class="utag ${tcls(t)}"><button type="button" data-tq="${esc(t)}" title="Search for ${esc(t)}">${esc(t)}</button><button type="button" class="ut-x" data-tdel="${esc(t)}" aria-label="Remove tag ${esc(t)}">×</button></span>`).join("")}<button type="button" class="ut-add" title="Add a tag">+ Tag</button></div>`;
  }
  const mini = k => of(k).map(t => `<span class="utag ${tcls(t)}"><span>${esc(t)}</span></span>`).join("");

  function changed(force, only) {
    rebuild();
    try { localStorage.setItem("sf-tags", JSON.stringify([...TAGS])); } catch (e) {}
    document.querySelectorAll(".utags[data-tk]").forEach(r => {
      const k = r.dataset.tk; if (only && k !== only) return;
      if (!force && r.contains(document.activeElement)) return;
      r.outerHTML = row(k, r.classList.contains("big"));
    });
    subs.forEach(f => f());
  }
  function say(t) { const l = document.getElementById("live"); if (l) l.textContent = t; }
  function save(k, list) {
    list.length ? TAGS.set(k, list) : TAGS.delete(k); changed(true, k);
    const prev = TQ.get(k) || Promise.resolve();
    const p = prev.then(() => fetch("/api/tags", { method: "PUT", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ k, t: list }) })
      .then(r => { if (!r.ok) throw new Error("HTTP " + r.status); }))
      .catch(() => { say("Couldn't save the tag"); document.querySelectorAll(".utags[data-tk]").forEach(r => { if (r.dataset.tk === k) r.insertAdjacentHTML("beforeend", `<span class="ds">Not saved</span>`); }); })
      .finally(() => { if (TQ.get(k) === p) TQ.delete(k); });
    TQ.set(k, p);
  }
  (async () => {
    try {
      const r = await fetch("/api/tags"); if (!r.ok) throw new Error("HTTP " + r.status);
      const m = new Map();
      for (const v of await r.json()) if (v && typeof v.k === "string" && Array.isArray(v.t)) m.set(v.k, v.t.filter(x => typeof x === "string").slice(0, 40));
      for (const k of TQ.keys()) { if (TAGS.has(k)) m.set(k, TAGS.get(k)); else m.delete(k); }   // keep edits still saving
      TAGS = m; changed(false);
    } catch (e) { console.warn("tags:", e); }
  })();

  function openInput(r) {
    const b = r.querySelector(".ut-add"), i = document.createElement("input");
    i.className = "ut-in"; i.placeholder = "New tag (comma for several)"; i.setAttribute("aria-label", "New tag");
    b.replaceWith(i); i.focus(); let done = false; const k = r.dataset.tk;
    const fin = add => {
      if (done) return; done = true;
      const v = add ? i.value.split(",").map(x => x.trim().replace(/\s+/g, " ").slice(0, 60)).filter(Boolean) : [];
      const L = [...of(k)], low = new Set(L.map(x => x.toLowerCase()));
      for (const t of v) if (!low.has(t.toLowerCase())) { L.push(t); low.add(t.toLowerCase()); }
      if (L.length !== of(k).length) save(k, L); else r.outerHTML = row(k, r.classList.contains("big"));
    };
    i.addEventListener("keydown", e => { if (e.key === "Enter") { e.preventDefault(); fin(true); } else if (e.key === "Escape") { e.preventDefault(); e.stopPropagation(); fin(false); } });
    i.addEventListener("blur", () => fin(true));
  }
  document.addEventListener("click", e => {
    const r = e.target.closest(".utags[data-tk]"); if (!r) return;
    const k = r.dataset.tk;
    const x = e.target.closest("[data-tdel]"); if (x) { save(k, of(k).filter(t => t !== x.dataset.tdel)); return; }
    const q = e.target.closest("[data-tq]"); if (q) { Tags.onSearch(q.dataset.tq); return; }
    if (e.target.closest(".ut-add")) openInput(r);
  });

  const Tags = { shapeKey, partKey, of, text, save, row, mini, onChange: f => subs.push(f), onSearch: () => {} };
  window.Tags = Tags;
})();
