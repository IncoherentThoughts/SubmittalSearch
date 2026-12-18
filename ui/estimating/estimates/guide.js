/* Guide for the Estimates tab (DESIGN.md › Estimating › Keys, E28 E29): what the home list and the estimate viewer do and
 * every key they bind. The cell, opening and closing, ? and Esc are the shell's Guide frame (ui/shell/guide.js); this is
 * the content only. Keys live in app.js, viewer.js and parts.js (revisions.js binds none) (and / in the shell); tests/test_guide.py fails if a bound key is
 * missing here, or if a key shown here is bound nowhere. */
window.Guide = Shell.guide(({ k, key, sw, sec }) => `
      <p class="gd-p">The list shows every job with estimates, newest first; the header box filters it as you type (job name, number, estimator). Click a job to select it (its documents' job, type and estimator show on the right); click it again, or its <b>Open</b> button, to open its Base estimate. Right-click a job for <b>Mark completed</b> (every row ticked, 100%), <b>Reset</b> (no row ticked, 0%) and <b>Delete…</b>; each asks first. The <b>+</b> button adds workbooks.</p>
      ${sec("Job", `<p class="gd-p">A document's Job box (its info card, or its row while adding) lists the library's jobs under it as you type, by job number or name. An empty box files it under <b>No job yet</b>.</p>
        ${key(`${k("↑")} ${k("↓")}`, "in a Job box: move through the jobs")}
        ${key(`${k("Enter")}`, "in a Job box: pick the highlighted job")}
        ${key(`${k("Tab")}`, "in a Job box: complete to the highlighted job (else the first)")}
        ${key(`${k("Esc")}`, "in a Job box: put it back as it was")}`)}
      <p class="gd-p">In an estimate the same box finds point names, devices and notes in every document of the job; the hits list at the top of the right column jumps to one.</p>
      ${sec("Estimate", `<p class="gd-p">Every block of the document scrolls in one column under its header; the bar's title follows the block in view. Tick a row when it is on the submittal; a block's box ticks all its rows. Progress counts the ticked rows of priced blocks: a <b>Not priced</b> block (all its devices at qty 0) counts only once something in it is ticked.</p>`)}
      ${sec("Catalog parts", `<p class="gd-p">A device whose name is a catalog part number links to it (dotted underline), and so do part numbers inside notes. Other names get <b>Pick part</b> on the row's part cell: search the catalog (standard parts first) or <b>Use as typed</b>. A pick is kept for the name in every estimate. The part cell's <b>Open in Parts</b> shows it on the Parts tab.</p>
        ${key(`${k("↑")} ${k("↓")}`, "in the picker's box: move through the parts")}
        ${key(`${k("Enter")}`, "in the picker's box: pick the part")}
        ${key(`${k("Esc")}`, "in the picker's box: close the picker")}`)}
      ${sec("Overrides and comments", `<p class="gd-p">Where the estimate is wrong, override it: any field of a row or its block, as many as needed. A selected row's fields are editable in its card at once, or double-click a cell in the table to edit it in place. The workbook is never edited. Right-click a row for <b>Insert row above</b> / <b>below</b>: a blank row of the same kind (point or block device) right there, its name cell open to type in (<b>Esc</b> on it untouched takes it out again); <b>+</b> on a block header adds one at the end. <b>Remove</b> keeps a row in place, struck through; it, <b>Revert</b> and <b>Delete row</b> act at once. Double-click a block header's name to rename the equipment, or right-click the header for <b>Rename</b>. Comments take a source (document, page or sheet) and a date; the Estimate card lists them all.</p>
        ${sw("var(--changed)", "Changed: an overridden value, its cell ringed in this colour; hover shows the estimate's value")}`)}
      ${sec("Revisions and change orders", `<p class="gd-p">A job opens on its Base; the document pill (<b>Base</b> <b>R1</b> <b>CO1</b>) and the contents panel switch documents. Base and its revisions share one checklist: a tick, override or comment in one shows in the others. A revision upload carries it over: a row the revision changed is unticked again and marked <b>re-check</b>, and the revision's Estimate card lists what didn't match. Change orders keep their own ticks.</p>
        ${sw("var(--mate)", "R1 on a Base row or block: the revision changed or removed it (click: open it there); CO1 +3 pts: a change order on that equipment. In a revision, a value it changed from Base, Base's value on hover")}`)}
      ${sec("Keys", `
        ${key(`${k("/")}`, "go to the header box (filter the list, or find in the estimate)")}
        ${key(`${k("Enter")}`, "in the box: next hit (on the list: open the only match)")}
        ${key(`${k("Shift+Enter")}`, "in the box: previous hit")}
        ${key(`${k("↑")} ${k("↓")}`, "previous / next row")}
        ${key(`${k("Space")}`, "tick / untick the selected row")}
        ${key(`${k("H")}`, "hide / show ticked rows")}
        ${key(`${k("E")}`, "edit the selected row: the focus in its card's field of the cell last clicked")}
        ${key(`${k("C")}`, "comment on the selected row, or its block")}
        ${key(`${k("R")}`, "revert every change to the selected row (asks first; deletes an added row)")}
        ${key(`${k("Enter")}`, "in a field of the row card, or a cell edited in place: save (leaving it saves too)")}
        ${key(`${k("Tab")}`, "in a cell edited in place: save, then the next cell (Shift+Tab: the previous)")}
        ${key(`${k("Ctrl+Enter")}`, "in a comment: save")}
        ${key(`${k("T")}`, "show / hide the contents panel (documents and their blocks)")}
        ${key(`${k("Esc")}`, "in the box: clear it; in a form or a confirm: cancel; else up: the row, then the estimate, then the selected job")}`)}
      ${sec("This guide", `${key(`${k("?")}`, "open / close")}${key(`${k("Esc")}`, "close")}`)}
`);
