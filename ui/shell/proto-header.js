/* PROTOTYPE, throwaway (branch prototype/header-bar): variants of the shared header bar, joining its four floating
 * cells (logo, tabs, search, tools) into something more coherent. Switch with ?hv=<key> or the bottom bar / ← →.
 * The choice rides in sessionStorage so it survives tab switches between the two pages. CSS: proto-header.css.
 * Never merge to main. */
(function () {
  "use strict";
  const V = [
    ["0", "Current: four cells"],
    ["A", "One bar"],
    ["B", "Accent band"],
    ["C", "Rail + bar (L-frame)"],
    ["D", "Chromeless strip"],
    ["E", "Folder tabs"],
  ];
  const keys = V.map(v => v[0]);
  const fromUrl = new URLSearchParams(location.search).get("hv");
  let cur = keys.includes(fromUrl) ? fromUrl : (() => { try { return sessionStorage.getItem("proto-hv"); } catch (_) { return null; } })();
  if (!keys.includes(cur)) cur = "A";
  const root = document.documentElement;

  function apply(k, push) {
    const go = () => {
      keys.forEach(x => root.classList.remove("hv-" + x));
      root.classList.add("hv-" + k);
      cur = k;
      try { sessionStorage.setItem("proto-hv", k); } catch (_) {}
      if (push) { const u = new URL(location.href); u.searchParams.set("hv", k); history.replaceState(history.state, "", u); }
      const lab = document.getElementById("proto-hv-lab");
      if (lab) lab.textContent = `${k} · ${V.find(v => v[0] === k)[1]}`;
    };
    if (push && window.Shell) Shell.morph(go); else go();
  }
  apply(cur, !!fromUrl);

  function step(d) { const i = keys.indexOf(cur); apply(keys[(i + d + keys.length) % keys.length], true); }

  function bar() {
    if (document.getElementById("proto-hv")) return;
    const b = document.createElement("div");
    b.id = "proto-hv";
    b.innerHTML = `<button type="button" data-d="-1" aria-label="Previous variant">‹</button><span id="proto-hv-lab"></span><button type="button" data-d="1" aria-label="Next variant">›</button>`;
    b.addEventListener("click", e => { const t = e.target.closest("[data-d]"); if (t) step(+t.dataset.d); });
    document.body.append(b);
    apply(cur, false);
  }
  if (document.body) bar(); else document.addEventListener("DOMContentLoaded", bar);

  addEventListener("keydown", e => {
    if (e.key !== "ArrowLeft" && e.key !== "ArrowRight") return;
    if (!e.shiftKey || e.ctrlKey || e.altKey) return;   // Shift+←/→: plain arrows already go prev / next sheet
    const a = document.activeElement;
    if (a && (a.matches("input,textarea,select,[contenteditable],[contenteditable] *"))) return;
    e.preventDefault(); e.stopPropagation();
    step(e.key === "ArrowLeft" ? -1 : 1);
  }, true);
})();
