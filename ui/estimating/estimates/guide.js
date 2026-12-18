/* Guide for the Estimates tab (DESIGN.md › Estimating › Keys, E28 E29): what the home list and the estimate viewer do and
 * every key they bind. The cell, opening and closing, ? and Esc are the shell's Guide frame (ui/shell/guide.js); this is
 * the content only. Keys live in app.js, viewer.js and parts.js (and / in the shell); tests/test_guide.py fails if a bound key is
 * missing here, or if a key shown here is bound nowhere. */
window.Guide = Shell.guide(({ k, key, sec }) => `
      <p class="gd-p">The list shows every job with estimates, newest first; the header box filters it as you type (job name, number, estimator). Click a job to open its Base estimate; the round button at the end of a row shows its documents' job, type and estimator instead. The <b>+</b> button adds workbooks.</p>
      <p class="gd-p">In an estimate the same box finds point names, devices and notes in every document of the job; the hits list at the top of the right column jumps to one.</p>
      ${sec("Estimate", `<p class="gd-p">Every block of the document scrolls in one column under its header; the bar's title follows the block in view. Tick a row when it is on the submittal; a block's box ticks all its rows. Progress counts the ticked rows of priced blocks: a <b>Not priced</b> block (all its devices at qty 0) counts only once something in it is ticked.</p>`)}
      ${sec("Catalog parts", `<p class="gd-p">A device whose name is a catalog part number links to it (dotted underline), and so do part numbers inside notes. Other names get <b>Pick part</b> on the row's part cell: search the catalog (standard parts first) or <b>Use as typed</b>. A pick is kept for the name in every estimate. The part cell's <b>Open in Parts</b> shows it on the Parts tab.</p>
        ${key(`${k("↑")} ${k("↓")}`, "in the picker's box: move through the parts")}
        ${key(`${k("Enter")}`, "in the picker's box: pick the part")}
        ${key(`${k("Esc")}`, "in the picker's box: close the picker")}`)}
      ${sec("Keys", `
        ${key(`${k("/")}`, "go to the header box (filter the list, or find in the estimate)")}
        ${key(`${k("Enter")}`, "in the box: next hit (on the list: open the only match)")}
        ${key(`${k("Shift+Enter")}`, "in the box: previous hit")}
        ${key(`${k("↑")} ${k("↓")}`, "previous / next row")}
        ${key(`${k("Space")}`, "tick / untick the selected row")}
        ${key(`${k("H")}`, "hide / show ticked rows")}
        ${key(`${k("T")}`, "show / hide the contents panel (documents and their blocks)")}
        ${key(`${k("Esc")}`, "in the box: clear it; else up: the row, then the estimate, then the selected job")}`)}
      ${sec("This guide", `${key(`${k("?")}`, "open / close")}${key(`${k("Esc")}`, "close")}`)}
`);
