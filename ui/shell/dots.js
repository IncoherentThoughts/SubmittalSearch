/* Page background (DESIGN.md › UI › Page background), shared by the Jobs and Estimates tabs: a dot grid behind
 * everything, drawn on one fixed canvas. Surfaces are the shell's cells (.cell) plus the Jobs cards and list; the Jobs
 * list (#jobs, a see-through cell) is the only scroller that drives the parallax, so on other pages the grid stays put.
 *   pointer light   dots near the pointer brighten softly, only over empty page (never over a card, row, panel, control)
 *   cable trace     now and then a short run of dots lights along a row or column, turns once or twice, and fades
 *   depth           the grid scrolls at a third of the job list's speed (parallax); every surface with a fill hides the
 *                   dots under it and shades those near its edge; a trace passing under a card's edge glows there.
 *                   Contact shadows and the halos round text and logos are CSS (dots.css, home.css).
 *   reduced motion  no traces, glows or parallax; the dots, the pointer light and the shading stay.
 * It redraws only while something moves (pointer light fading, a trace, a scroll) or when the layout or theme changed.
 */
(() => {
  const STEP = 22, R = 150, NB = 48, PAR = 1 / 3, HALO = 34;      // dot spacing, light radius, alpha buckets, parallax, edge shade (CSS px)
  const SOLID = ".jcard,.jrow,.jlist,.cell:not(.jobsgrid),a,button,input,select,label,.pill,.sv-stage,.dropzone";
  const OCC = ".jcard,.jlist,.cell:not(.jobsgrid):not(.top>.cell),.top .sbox,.dropzone";
  const TICK = .055, LIFE = .9, GLOW = .9;                       // trace step and trail life, edge glow life (s)

  const cv = document.createElement("canvas");
  cv.id = "dots"; cv.setAttribute("aria-hidden", "true");
  document.body.prepend(cv);
  const g = cv.getContext("2d");
  const BK = Array.from({ length: NB }, () => []);
  const still = matchMedia("(prefers-reduced-motion: reduce)");
  let W = 0, H = 0, C = 0, Rw = 0, dpr = 1, fx = new Float32Array(0), dirty = true;

  function size() {
    dpr = devicePixelRatio || 1; W = innerWidth; H = innerHeight;
    cv.width = Math.round(W * dpr); cv.height = Math.round(H * dpr);
    C = Math.ceil(W / STEP) + 2; Rw = Math.ceil(H / STEP) + 2;
    fx = new Float32Array(C * Rw); dirty = true;
  }
  size(); addEventListener("resize", size);
  still.addEventListener("change", () => { traces = []; glows = []; dirty = true; });

  /* ---------- pointer ---------- */
  let mx = -999, my = -999, on = false, lit = 0;
  document.addEventListener("pointermove", e => {
    mx = e.clientX; my = e.clientY;
    on = e.pointerType !== "touch" && !(e.target.closest && e.target.closest(SOLID));
    dirty = true;
  }, { passive: true });
  document.documentElement.addEventListener("mouseleave", () => { on = false; });

  /* ---------- surfaces the grid sits behind ---------- */
  let rects = [], sig = "";
  function readOcc() {
    const out = [];
    document.querySelectorAll(OCC).forEach(el => {
      const b = el.getBoundingClientRect();
      if (b.width && b.height && b.bottom > -HALO && b.top < H + HALO && b.right > -HALO && b.left < W + HALO) out.push([b.left, b.top, b.right, b.bottom]);
    });
    const s = out.map(r => r.map(Math.round).join(",")).join(";");
    if (s !== sig) { sig = s; dirty = true; }
    rects = out;
  }
  // 0 under a surface, 1 on open page, shaded in between near an edge
  function shade(x, y) {
    let f = 1;
    for (const [l, t, r, b] of rects) {
      if (x < l - HALO || x > r + HALO || y < t - HALO || y > b + HALO) continue;
      if (x >= l && x <= r && y >= t && y <= b) return 0;
      const d = Math.hypot(Math.max(l - x, 0, x - r), Math.max(t - y, 0, y - b));
      if (d < HALO) { const k = d / HALO; f = Math.min(f, .22 + .78 * k * k); }
    }
    return f;
  }
  const under = (x, y) => rects.some(([l, t, r, b]) => x >= l && x <= r && y >= t && y <= b);

  /* ---------- grid rows live in world space; the view is scrolled by the parallax offset ---------- */
  let jOff = 0, frac = 0, lastSy = -1;
  const sx = i => i * STEP - STEP / 2;                       // screen x of column i
  const sy = j => (j - jOff) * STEP - STEP / 2 - frac;       // screen y of world row j

  /* ---------- cable traces and the glows they leave at card edges ---------- */
  const rnd = (a, b) => a + Math.random() * (b - a), ri = k => Math.floor(Math.random() * k);
  let traces = [], glows = [], next = 0;
  function trace(now) {
    if (now > next) {
      const across = Math.random() < .5;
      traces.push({ i: across ? 0 : ri(C), j: (across ? ri(Rw) : 0) + jOff, di: across ? 1 : 0, dj: across ? 0 : 1,
        left: 4 + ri(14), turns: 1 + ri(2), path: [], t: now, done: false, inside: false });
      next = now + rnd(2.5, 4.5);
    }
    for (const r of traces) {
      while (!r.done && now - r.t > TICK) {
        r.t += TICK; r.path.push([r.i, r.j, r.t]);
        const px = sx(r.i), py = sy(r.j);
        r.i += r.di; r.j += r.dj; r.left--;
        const inside = under(sx(r.i), sy(r.j));
        // under a card or out from under one: a glow at its edge, halfway between the two dots (world y)
        if (inside !== r.inside && r.path.length > 1) glows.push({ x: (px + sx(r.i)) / 2, y: (py + sy(r.j)) / 2 + jOff * STEP + frac, s: r.t });
        r.inside = inside;
        if (r.left <= 0 && r.turns > 0) { const s = Math.random() < .5 ? 1 : -1; [r.di, r.dj] = [r.dj * s, r.di * s]; r.turns--; r.left = 5 + ri(14); }
        if (r.i < 0 || r.i >= C || r.j - jOff < 0 || r.j - jOff >= Rw || (r.left <= 0 && !r.turns)) r.done = true;
      }
      for (const [i, j, s] of r.path) {
        const a = now - s, k = j - jOff;
        if (a < LIFE && i >= 0 && i < C && k >= 0 && k < Rw) fx[k * C + i] += .55 * (1 - a / LIFE);
      }
    }
    traces = traces.filter(r => !r.done || now - r.path[r.path.length - 1][2] < LIFE);
    glows = glows.filter(gl => now - gl.s < GLOW);
  }

  /* ---------- draw ---------- */
  let tick = 0, wasDark = null, wasMoving = false;
  function frame(t) {
    requestAnimationFrame(frame);
    const now = t / 1000, dark = document.documentElement.classList.contains("dark"), calm = still.matches;
    if (dark !== wasDark) { wasDark = dark; dirty = true; }
    const sc = document.getElementById("jobs"), y = calm ? 0 : (sc ? sc.scrollTop : 0) * PAR;
    if (y !== lastSy) { lastSy = y; jOff = Math.floor(y / STEP); frac = y - jOff * STEP; readOcc(); dirty = true; }
    else if (tick++ % 20 === 0) readOcc();                  // layout changes without a scroll: check now and then
    const target = on ? 1 : 0;
    if (Math.abs(target - lit) > .005) { lit += (target - lit) * (on ? .25 : .08); dirty = true; } else lit = target;
    fx.fill(0);
    if (!calm) trace(now);
    const moving = traces.length > 0 || glows.length > 0;
    if (!dirty && !moving && !wasMoving) return;              // nothing changed (one more frame clears the last trail)
    dirty = false; wasMoving = moving;

    const rgb = dark ? "240,232,218" : "31,29,30", base = dark ? .15 : .16, top = dark ? .38 : .32;
    g.setTransform(dpr, 0, 0, dpr, 0, 0); g.clearRect(0, 0, W, H);
    for (let j = 0; j < Rw; j++) {
      const py = j * STEP - STEP / 2 - frac;
      for (let i = 0; i < C; i++) {
        const px = sx(i);
        let a = base + fx[j * C + i];
        if (lit) { const d = Math.hypot(px - mx, py - my); if (d < R) { const f = 1 - d / R; a += (top - base) * lit * f * f * (3 - 2 * f); } }
        a *= shade(px, py);
        if (a < .01) continue;
        BK[Math.min(NB - 1, Math.round(a / .9 * (NB - 1)))].push(px, py);   // one fill per alpha bucket
      }
    }
    BK[0].length = 0;
    for (let q = 1; q < NB; q++) {
      const L = BK[q]; if (!L.length) continue;
      const al = q / (NB - 1) * .9, s = al > base + .08 ? 2.6 : 2.2;
      g.fillStyle = `rgba(${rgb},${al.toFixed(3)})`; g.beginPath();
      for (let k = 0; k < L.length; k += 2) g.rect(L[k] - s / 2, L[k + 1] - s / 2, s, s);
      g.fill(); L.length = 0;
    }
    for (const gl of glows) {                                // the card covers half of each glow
      const x = gl.x, gy = gl.y - jOff * STEP - frac, a = (dark ? .3 : .22) * (1 - (now - gl.s) / GLOW);
      const rg = g.createRadialGradient(x, gy, 0, x, gy, 26);
      rg.addColorStop(0, `rgba(${rgb},${a.toFixed(3)})`); rg.addColorStop(1, `rgba(${rgb},0)`);
      g.fillStyle = rg; g.fillRect(x - 26, gy - 26, 52, 52);
    }
  }
  requestAnimationFrame(frame);
})();
