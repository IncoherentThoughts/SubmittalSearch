/* A right-click menu and a centred confirm dialog, for any page (DESIGN.md › UI › Look: panel colour, 6px corners,
 * shadow). Load after shell.js, with /shell/menu.css.
 *   Menu.open(e | {x, y}, items, pick)  a menu at the pointer (or under the focused element, for the keyboard's menu
 *                     key / Shift+F10, whose event has no position). items: [{act, label, title?, danger?, disabled?}
 *                     | "-" (a rule)]; pick(act) runs on a choice. The first item takes the focus: ↑ ↓ Home End move,
 *                     Enter / Space choose, Esc / Tab close (the focus goes back where it was); a click outside, a
 *                     scroll, a resize or leaving the window close it too.
 *   Menu.close()  Menu.isOpen()
 *   Menu.confirm({title, text, ok, danger, body, read})  a modal dialog centred over the whole page on a scrim:
 *                     title, a short message, optional extra HTML (body), Cancel and ok (red when danger). Resolves
 *                     read(dialog) (default true) on ok, null on Cancel, Esc or a click on the scrim. Keys don't reach
 *                     the page while it is open.
 * Clicks and keys inside the menu or the dialog stop there, so the page's own handlers never see them. */
window.Menu = (() => {
  "use strict";
  const esc = s => String(s ?? "").replace(/[&<>"']/g, c => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
  let el = null, back = null, onPick = null, dlg = null;

  const buttons = () => (el ? [...el.querySelectorAll("button:not(:disabled)")] : []);
  function close(refocus = true) {
    if (!el) return;
    el.remove(); el = null; onPick = null;
    const b = back; back = null;
    if (refocus && b && b.isConnected) b.focus({ preventScroll: true });
  }
  function open(at, items, pick) {
    close(false);
    back = document.activeElement;
    onPick = pick;
    el = document.createElement("div");
    el.className = "cmenu"; el.setAttribute("role", "menu");
    el.innerHTML = items.map(it => (it === "-" ? `<hr role="separator">`
      : `<button type="button" role="menuitem" data-mact="${esc(it.act)}"${it.danger ? ' class="danger"' : ""}${it.disabled ? " disabled" : ""}${it.title ? ` title="${esc(it.title)}"` : ""}>${esc(it.label)}</button>`)).join("");
    el.addEventListener("click", e => {
      e.stopPropagation();
      const b = e.target.closest("button[data-mact]"); if (!b || b.disabled) return;
      const fn = onPick, act = b.dataset.mact;
      close(); if (fn) fn(act);
    });
    el.addEventListener("pointerdown", e => e.stopPropagation());
    el.addEventListener("contextmenu", e => { e.preventDefault(); e.stopPropagation(); });
    document.body.appendChild(el);
    // at the pointer; the keyboard's menu key fires with no position: under the element with the focus
    let x = at.clientX ?? at.x ?? 0, y = at.clientY ?? at.y ?? 0;
    if (!x && !y && at.target && at.target.getBoundingClientRect) { const r = at.target.getBoundingClientRect(); x = r.left + 16; y = r.bottom; }
    const w = el.offsetWidth, h = el.offsetHeight;
    el.style.left = Math.max(4, Math.min(x, innerWidth - w - 4)) + "px";
    el.style.top = Math.max(4, y + h > innerHeight - 4 ? y - h : y) + "px";
    const B = buttons(); if (B.length) B[0].focus({ preventScroll: true });
  }
  function move(e) {
    const B = buttons(); if (!B.length) return;
    const i = B.indexOf(document.activeElement), n = B.length;
    const to = { ArrowDown: (i + 1) % n, ArrowUp: (i - 1 + n) % n, Home: 0, End: n - 1 }[e.key];
    B[to].focus();
  }

  function confirm({ title, text, ok = "OK", danger = false, body = "", read = () => true }) {
    if (dlg) dlg.close();
    close(false);
    const was = document.activeElement;
    return new Promise(done => {
      const d = dlg = document.createElement("dialog");
      d.className = "mdlg" + (document.documentElement.classList.contains("dark") ? " dk" : "");
      d.setAttribute("aria-labelledby", "mdlg-t");
      d.innerHTML = `<form method="dialog"><h2 id="mdlg-t">${esc(title)}</h2>${text ? `<p class="mdlg-x">${esc(text)}</p>` : ""}${body}
        <div class="mdlg-b"><button type="button" class="mbtn" data-mdlg="no">Cancel</button><button type="submit" class="mbtn ${danger ? "danger" : "primary"}" data-mdlg="yes">${esc(ok)}</button></div></form>`;
      let out = null;
      const finish = v => { if (d.open) { out = v; d.close(); } };
      d.addEventListener("click", e => {
        e.stopPropagation();
        if (e.target === d) return finish(null);                     // the scrim (the dialog box itself is its form)
        const b = e.target.closest("[data-mdlg]");
        if (b && b.dataset.mdlg === "no") finish(null);
      });
      d.addEventListener("submit", e => { e.preventDefault(); finish(read(d)); });
      d.addEventListener("cancel", e => { e.preventDefault(); finish(null); });
      d.addEventListener("close", () => {
        d.remove(); if (dlg === d) dlg = null;
        if (was && was.isConnected) was.focus({ preventScroll: true });
        done(out);
      });
      document.body.appendChild(d);
      d.showModal();
      const y = d.querySelector("[data-mdlg=yes]"); if (y) y.focus();
    });
  }

  // first in line (window, capture): the open menu or dialog takes the keys before the page's own handlers
  addEventListener("keydown", e => {
    if (dlg) {
      if (e.key === "Escape") { e.preventDefault(); dlg.dispatchEvent(new Event("cancel", { cancelable: true })); }
      e.stopImmediatePropagation();
      return;
    }
    if (!el) return;
    if (e.key === "Escape") { e.preventDefault(); close(); }
    else if (e.key === "Tab") { e.preventDefault(); close(); }
    else if (["ArrowDown", "ArrowUp", "Home", "End"].includes(e.key)) { e.preventDefault(); move(e); }
    e.stopImmediatePropagation();   // Enter / Space still choose (the button's own click); no key reaches the page
  }, true);
  addEventListener("pointerdown", e => { if (el && !el.contains(e.target)) close(false); }, true);
  addEventListener("scroll", () => close(false), true);
  addEventListener("resize", () => close(false));
  addEventListener("blur", () => close(false));

  return { open, close: () => close(), isOpen: () => !!el, confirm };
})();
