/* PROTOTYPE — throwaway (#12), never for main.
 * The palette tweak bar, ported from the lyrics-site prototype's coolors-style editor:
 *  strip   — one column per colour role: lock, ‹ › step this role only, ◐ deep colours,
 *            ◻ neutral, −L+ −C+ −H+ nudges, ⟲ clear nudges, mirror…, contrast, drag to swap
 *  editor  — hex, picker, eyedropper, HSB/HSL/RGB/CMYK/OKLCH sliders, shades, harmonies,
 *            saved colours, contrast + text colour, colour info (click to copy), reset
 *  tools   — undo/redo, adjust palette, variations, colour blindness, quick view + contrast
 *            matrix, export, saved palettes, from image
 *  layout  — lock/unlock all, reset, gap, corners, shadow, tint page, go to palette #, theme
 * State lives in ?palette= &roles= &gadj= (mirrored to localStorage). A custom hex is kept
 * per theme, so light and dark can be balanced separately.
 * Loaded before the main script; touches TW / saveTw / applyTw / render / isDark only inside functions. */
const PAL = (() => {
  "use strict";
  const ROLES = ["page", "panel", "accent", "card", "head", "band", "mate", "thumb", "p0", "p1", "p2", "p3", "p4"];
  const LABEL = { page: "Page", panel: "Panels", accent: "Accent", card: "Card label", head: "Headers", band: "Bands", mate: "Mate", thumb: "Thumb paper", p0: "Part 1", p1: "Part 2", p2: "Part 3", p3: "Part 4", p4: "Part 5" };
  const MODES = ["light", "dark"];
  const r0 = Math.round;
  const wrap = (i, n) => ((i % n) + n) % n;

  /* ── colour maths ─────────────────────────────────────────── */
  function oklchToRgb(L, C, h) {
    const a = C * Math.cos((h * Math.PI) / 180), b = C * Math.sin((h * Math.PI) / 180);
    const l_ = (L + 0.3963377774 * a + 0.2158037573 * b) ** 3, m_ = (L - 0.1055613458 * a - 0.0638541728 * b) ** 3, s_ = (L - 0.0894841775 * a - 1.291485548 * b) ** 3;
    return [4.0767416621 * l_ - 3.3077115913 * m_ + 0.2309699292 * s_, -1.2684380046 * l_ + 2.6097574011 * m_ - 0.3413193965 * s_, -0.0041960863 * l_ - 0.7034186147 * m_ + 1.707614701 * s_]
      .map(v => (v <= 0.0031308 ? 12.92 * v : 1.055 * Math.pow(Math.max(v, 0), 1 / 2.4) - 0.055));
  }
  const inGamut = rgb => rgb.every(v => v >= -0.0005 && v <= 1.0005);
  function oklch(L, C, h) {
    let c = C, rgb = oklchToRgb(L, c, h);
    while (!inGamut(rgb) && c > 0) { c -= 0.004; rgb = oklchToRgb(L, Math.max(c, 0), h); }
    return "#" + rgb.map(v => r0(Math.min(1, Math.max(0, v)) * 255).toString(16).padStart(2, "0")).join("");
  }
  function lum(hex) {
    const [r, g, b] = [1, 3, 5].map(i => parseInt(hex.slice(i, i + 2), 16) / 255).map(v => (v <= 0.03928 ? v / 12.92 : ((v + 0.055) / 1.055) ** 2.4));
    return 0.2126 * r + 0.7152 * g + 0.0722 * b;
  }
  function contrast(a, b) { const [x, y] = [lum(a), lum(b)].sort((p, q) => q - p); return (x + 0.05) / (y + 0.05); }
  function hexToOklch(hex) {
    const [r, g, b] = [1, 3, 5].map(i => { const v = parseInt(hex.slice(i, i + 2), 16) / 255; return v <= 0.04045 ? v / 12.92 : ((v + 0.055) / 1.055) ** 2.4; });
    const l = Math.cbrt(0.4122214708 * r + 0.5363325363 * g + 0.0514459929 * b), m = Math.cbrt(0.2119034982 * r + 0.6806995451 * g + 0.1073969566 * b), s = Math.cbrt(0.0883024619 * r + 0.2817188376 * g + 0.6299787005 * b);
    const L = 0.2104542553 * l + 0.793617785 * m - 0.0040720468 * s, A = 1.9779984951 * l - 2.428592205 * m + 0.4505937099 * s, B = 0.0259040371 * l + 0.7827717662 * m - 0.808675766 * s;
    return [L, Math.hypot(A, B), ((Math.atan2(B, A) * 180) / Math.PI + 360) % 360];
  }
  const hexToRgb = hex => [1, 3, 5].map(i => parseInt(hex.slice(i, i + 2), 16));
  const rgbToHex = rgb => "#" + rgb.map(v => r0(Math.min(255, Math.max(0, v))).toString(16).padStart(2, "0")).join("");
  function normHex(input) {
    let h = String(input || "").trim().replace(/^#/, "").toLowerCase();
    if (/^[0-9a-f]{3}$/.test(h)) h = h.split("").map(x => x + x).join("");
    return /^[0-9a-f]{6}$/.test(h) ? "#" + h : null;
  }
  function rgbToHsl([r, g, b]) {
    const [R, G, B] = [r / 255, g / 255, b / 255], max = Math.max(R, G, B), min = Math.min(R, G, B), l = (max + min) / 2, d = max - min;
    if (!d) return [0, 0, l * 100];
    const s = d / (1 - Math.abs(2 * l - 1)), h = max === R ? ((G - B) / d) % 6 : max === G ? (B - R) / d + 2 : (R - G) / d + 4;
    return [(h * 60 + 360) % 360, s * 100, l * 100];
  }
  function hslToRgb(h, s, l) {
    const S = s / 100, L = l / 100, k = n => (n + h / 30) % 12, a = S * Math.min(L, 1 - L);
    const f = n => L - a * Math.max(-1, Math.min(k(n) - 3, 9 - k(n), 1));
    return [f(0) * 255, f(8) * 255, f(4) * 255];
  }
  function rgbToHsv([r, g, b]) {
    const [R, G, B] = [r / 255, g / 255, b / 255], max = Math.max(R, G, B), d = max - Math.min(R, G, B);
    const h = !d ? 0 : max === R ? ((G - B) / d) % 6 : max === G ? (B - R) / d + 2 : (R - G) / d + 4;
    return [(h * 60 + 360) % 360, max ? (d / max) * 100 : 0, max * 100];
  }
  function hsvToRgb(h, s, v) {
    const S = s / 100, V = v / 100, f = n => { const k = (n + h / 60) % 6; return V - V * S * Math.max(0, Math.min(k, 4 - k, 1)); };
    return [f(5) * 255, f(3) * 255, f(1) * 255];
  }
  function rgbToCmyk([r, g, b]) {
    const k = 1 - Math.max(r, g, b) / 255;
    if (k >= 1) return [0, 0, 0, 100];
    return [r, g, b].map(v => ((1 - v / 255 - k) / (1 - k)) * 100).concat(k * 100);
  }
  const cmykToRgb = (c, m, y, k) => [c, m, y].map(v => 255 * (1 - v / 100) * (1 - k / 100));

  /* ── swatches ─────────────────────────────────────────────── */
  const CREAM = "#f7efe3", DEEP_INK = "#1c1714", INK = { light: "#1f1d1e", dark: "#f0e8da" };
  const T = (light, dark) => ({ light, dark });
  const mk = (bg, ink, pop) => ({ bg, ink, pop });
  const bestInk = bg => (contrast(bg, CREAM) >= contrast(bg, DEEP_INK) ? CREAM : DEEP_INK);
  const fromBg = (bg, pop) => mk(bg, T(bestInk(bg.light), bestInk(bg.dark)), pop);
  const cream = T(CREAM, CREAM);
  /* Palette 0: the prototype's colours as they were before this bar. */
  const TODAY = {
    page: mk(T("#eeeae5", "#18171a"), INK, false),
    panel: mk(T("#fffdf7", "#2a292c"), INK, false),
    accent: mk(T("#ad5130", "#b85a36"), cream, true),
    card: mk(T("#ad5130", "#b85a36"), cream, true),
    head: mk(T("#7d4c1f", "#7d4c1f"), cream, true),
    band: mk(T("#ad5130", "#9a4a2b"), cream, true),
    mate: mk(T("#2f5f86", "#2f5f86"), T("#ffffff", "#ffffff"), true),
    thumb: mk(T("#ebe5dc", "#ffffff"), T(INK.light, INK.light), false),
    p0: fromBg(T("#e07b4f", "#f08a5d"), true), p1: fromBg(T("#2a8c84", "#3fb3a8"), true), p2: fromBg(T("#9a5b92", "#c27ab8"), true),
    p3: fromBg(T("#c49a1c", "#e0b33a"), true), p4: fromBg(T("#4d6fb3", "#7c9be0"), true),
  };
  function neutral(role, hue) {
    if (hue == null) return role === "page" || role === "thumb" ? TODAY[role] : TODAY.panel;
    const N = { page: [0.935, 0.2], thumb: [0.925, 0.95] }[role] || [0.99, 0.305];
    return mk(T(oklch(N[0], 0.012, hue), oklch(N[1], 0.012, hue)), role === "thumb" ? T(INK.light, INK.light) : INK, false);
  }
  /* deep carries cream ink, pastel dark ink; lightness walks until the ink clears 4.6:1 */
  function pop(h, C, tone, shift = 0) {
    const make = mode => {
      if (tone === "deep") {
        let L = (mode === "light" ? 0.56 : 0.5) + shift, bg = oklch(L, C, h);
        while (contrast(bg, CREAM) < 4.6 && L > 0.2) bg = oklch((L -= 0.01), C, h);
        return [bg, CREAM];
      }
      let L = (mode === "light" ? 0.84 : 0.76) + shift, bg = oklch(L, C * 0.75, h);
      while (contrast(bg, DEEP_INK) < 4.6 && L < 0.98) bg = oklch((L += 0.01), C * 0.75, h);
      return [bg, DEEP_INK];
    };
    const l = make("light"), d = make("dark");
    return mk(T(l[0], d[0]), T(l[1], d[1]), true);
  }
  /* reading surfaces (panels, paper) only take a hint of colour, and stay dark in dark mode */
  const surface = (role, h, C) => role === "thumb"
    ? mk(T(oklch(0.9, C * 0.4, h), oklch(0.9, C * 0.3, h)), T(INK.light, INK.light), true)
    : mk(T(oklch(0.955, C * 0.35, h), oklch(0.31, C * 0.35, h)), INK, true);
  /* hit colours: mid lightness so they read on a white sheet and on a dark page */
  const part = (h, C) => fromBg(T(oklch(0.64, Math.max(C, 0.1) * 1.1, h), oklch(0.74, Math.max(C, 0.1), h)), true);

  const SEED_HUES = [{ name: "Rust", h: 40 }, { name: "Almond", h: 62 }, { name: "Sage", h: 106 }, { name: "Logo blue", h: 250 }];
  const SCHEMES = [
    { name: "Mono", off: { accent: 0, card: 0, head: 0, band: 0, mate: 0, panel: 0, thumb: 0 } },
    { name: "Analogous", off: { accent: 0, card: -14, head: -28, band: 14, mate: 40, panel: 28, thumb: -40 } },
    { name: "Complement", off: { accent: 0, card: 0, head: 180, band: 0, mate: 180, panel: 180, thumb: 180 } },
    { name: "Split", off: { accent: 0, card: 0, head: 150, band: 0, mate: 210, panel: 210, thumb: 150 } },
    { name: "Triad", off: { accent: 0, card: 0, head: 120, band: 0, mate: 240, panel: 240, thumb: 120 } },
    { name: "Tetrad", off: { accent: 0, card: 0, head: 90, band: 180, mate: 270, panel: 180, thumb: 90 } },
  ];
  const COVERAGE = [
    { name: "2 pop", roles: ["accent", "head", "mate"] },
    { name: "3 pop", roles: ["accent", "head", "mate", "band", "card"] },
    { name: "4 pop", roles: ["accent", "head", "mate", "band", "card", "thumb"] },
    { name: "all pop", roles: ["accent", "head", "mate", "band", "card", "thumb", "panel"] },
  ];
  const CHROMA = [{ name: "rich", C: 0.13 }, { name: "muted", C: 0.07 }];
  const TONES = ["deep", "mixed", "pastel"];
  const NUDGE = { accent: [0, 0], card: [-0.04, 8], head: [-0.08, -10], band: [0.02, 12], mate: [0, 0], panel: [0, 0], thumb: [0, 0] };
  function hueList() {
    const out = [...SEED_HUES];
    for (let h = 0; h < 360; h += 24) { if (out.some(s => Math.abs(((s.h - h + 540) % 360) - 180) < 10)) continue; out.push({ name: `${h}°`, h }); }
    return out;
  }
  const PALETTES = [{ name: "Today’s colours", hue: 40, sw: TODAY }];
  for (const base of hueList()) for (const sc of SCHEMES) for (const cov of COVERAGE) for (const ch of CHROMA) for (const tone of TONES) {
    const sw = {};
    ROLES.forEach((r, i) => {
      if (/^p\d$/.test(r)) sw[r] = part((base.h + 18 + +r[1] * 72) % 360, ch.C);
      else if (r === "page") sw[r] = neutral("page", base.h);
      else if (!cov.roles.includes(r)) sw[r] = neutral(r, base.h);
      else {
        const h = (base.h + sc.off[r] + NUDGE[r][1] + 720) % 360;
        const C = sc.name === "Mono" ? ch.C * Math.max(0.16, 1 - i * 0.12) : ch.C;
        if (r === "panel" || r === "thumb") sw[r] = surface(r, h, C);
        else sw[r] = pop(h, C, tone === "mixed" ? (["accent", "head", "mate"].includes(r) ? "deep" : "pastel") : tone, NUDGE[r][0]);
      }
    });
    PALETTES.push({ name: `${base.name} · ${sc.name} · ${cov.name} · ${ch.name} · ${tone}`, hue: base.h, sw });
  }
  /* The owner's picks (exported Dec 15 2026), appended last so every palette number keeps its
     colours. Shown when the URL names no ?palette= ; ?palette=0 is still the original colours.
     Thumb paper = the page, so thumbnails sit flush with the background in both themes. */
  const I = n => T(n, n);
  PALETTES.push({
    name: "Default — the owner’s picks (Dec 15 2026)", hue: 62, sw: {
      page: mk(T("#e7e3dc", "#171610"), T(DEEP_INK, INK.dark), false),
      panel: mk(T("#fdfcf3", "#303029"), INK, false),
      accent: mk(T("#ad5130", "#b85a36"), cream, true),
      card: mk(I("#7d4c1f"), cream, true),
      head: mk(I("#7d4c1f"), cream, true),
      band: mk(T("#ad5130", "#b85a36"), cream, true),
      mate: mk(T("#3e778e", "#80536c"), cream, true),
      thumb: mk(I("#e7e3dc"), I(DEEP_INK), false),
      p0: fromBg(T("#c47455", "#e19678"), true), p1: fromBg(T("#8b933e", "#aab266"), true), p2: fromBg(T("#0fa196", "#54bfb4"), true),
      p3: fromBg(T("#618dce", "#83adea"), true), p4: fromBg(T("#b273ac", "#cf94c9"), true),
    },
  });
  const N = PALETTES.length, DEFAULT = N - 1;

  /* deep colours: darker, quieter, cream ink; ordered hue → lightness → chroma */
  const DEEP = [24, 40, 52, 62, 80, 106, 140, 175, 200, 222, 245, 270, 300, 330, 350]
    .flatMap(h => [0.3, 0.36, 0.42].flatMap(L => [0.03, 0.055, 0.08].map(C => ({ name: `${h}° · L${r0(L * 100)} · C${C}`, L, C, h }))));
  const deepSw = i => { const d = DEEP[wrap(i, DEEP.length)]; return fromBg(T(oklch(d.L, d.C, d.h), oklch(d.L - 0.03, d.C, d.h)), true); };
  /* nudges in OKLCH steps: lightness .02, chroma .01, hue 4° */
  function nudge(hex, a) {
    const [L, C, h] = hexToOklch(hex);
    return oklch(Math.min(0.99, Math.max(0.05, L + a.l * 0.02)), Math.max(0, C + a.c * 0.01), (h + a.h * 4 + 360) % 360);
  }
  /* palette-wide adjust: hue in degrees, the rest −100…100 */
  const ZERO_G = { h: 0, s: 0, b: 0, t: 0 };
  const isZeroG = g => !g.h && !g.s && !g.b && !g.t;
  function gShift(hex, g) {
    if (isZeroG(g)) return hex;
    let [L, C, h] = hexToOklch(hex);
    h = (h + g.h + 360) % 360; C = Math.max(0, C * (1 + g.s / 100)); L = Math.min(0.99, Math.max(0.04, L + g.b * 0.002));
    if (g.t && C > 0.005) { const target = g.t > 0 ? 55 : 250, diff = ((target - h + 540) % 360) - 180; h = (h + diff * Math.min(1, Math.abs(g.t) / 100) * 0.6 + 360) % 360; }
    return oklch(L, C, h);
  }

  /* ── state ────────────────────────────────────────────────── */
  const FREE = () => ({ src: null, deep: null, mirror: null, adj: { l: 0, c: 0, h: 0 }, hex: { light: null, dark: null }, ink: "a" });
  const fresh = () => Object.fromEntries(ROLES.map(r => [r, FREE()]));
  const isHeld = c => c.src !== null || c.deep !== null || !!c.mirror || !!c.hex.light || !!c.hex.dark;
  const nudged = c => c.adj.l || c.adj.c || c.adj.h;
  // role:VALUE[~l1c-2h3][^l|^d]   VALUE = =role | n | d12 | x<light|->.<dark|-> | 63 | f
  function parseCfg(s) {
    const cfg = fresh();
    for (const part of (s || "").split(",")) {
      const [r, rest] = part.split(":");
      if (!ROLES.includes(r) || rest === undefined) continue;
      const [body, inkS] = rest.split("^"), [v, adjS] = body.split("~"), c = FREE();
      if (inkS === "l" || inkS === "d") c.ink = inkS;
      if (v[0] === "x") { const [l, d] = v.slice(1).split("."); c.hex = { light: normHex(l), dark: normHex(d ?? l) }; }
      else if (v[0] === "=" && ROLES.includes(v.slice(1))) c.mirror = v.slice(1);
      else if (v === "n") c.src = "n";
      else if (v[0] === "d" && !isNaN(+v.slice(1))) c.deep = wrap(+v.slice(1), DEEP.length);
      else if (v !== "f" && v !== "" && !isNaN(+v)) c.src = wrap(+v, N);
      if (adjS) { const m = k => +(adjS.match(new RegExp(k + "(-?\\d+)"))?.[1] ?? 0); c.adj = { l: m("l"), c: m("c"), h: m("h") }; }
      cfg[r] = c;
    }
    return cfg;
  }
  function serCfg(cfg) {
    return ROLES.filter(r => isHeld(cfg[r]) || nudged(cfg[r]) || cfg[r].ink !== "a").map(r => {
      const c = cfg[r];
      const v = c.mirror ? "=" + c.mirror : c.hex.light || c.hex.dark ? "x" + (c.hex.light || "-").replace("#", "") + "." + (c.hex.dark || "-").replace("#", "")
        : c.deep !== null ? "d" + c.deep : c.src !== null ? String(c.src) : "f";
      return `${r}:${v}${nudged(c) ? `~l${c.adj.l}c${c.adj.c}h${c.adj.h}` : ""}${c.ink !== "a" ? "^" + c.ink : ""}`;
    }).join(",");
  }
  const parseG = s => { const m = k => +(String(s || "").match(new RegExp(k + "(-?\\d+)"))?.[1] ?? 0); return { h: m("h"), s: m("s"), b: m("b"), t: m("t") }; };
  const serG = g => (isZeroG(g) ? "" : `h${g.h}s${g.s}b${g.b}t${g.t}`);

  const KEY = "proto-pal";
  let P = { pal: DEFAULT, cfg: fresh(), g: { ...ZERO_G } };
  function fromQ(q) {
    const p = new URLSearchParams(q);
    return { pal: p.get("palette") == null ? DEFAULT : wrap(parseInt(p.get("palette"), 10) || 0, N), cfg: parseCfg(p.get("roles")), g: parseG(p.get("gadj")) };
  }
  function qstr(p = P) {
    const o = new URLSearchParams();
    if (p.pal !== DEFAULT) o.set("palette", String(p.pal));
    const r = serCfg(p.cfg); if (r) o.set("roles", r);
    const g = serG(p.g); if (g) o.set("gadj", g);
    return o.toString();
  }
  {
    const u = new URLSearchParams(location.search);
    P = fromQ(u.has("palette") || u.has("roles") || u.has("gadj") ? location.search : localStorage.getItem(KEY) || "");
  }
  const H = { list: [qstr()], at: 0, t: 0 };
  function commit(o = {}) {
    const q = qstr();
    localStorage.setItem(KEY, q);
    const u = new URL(location);
    ["palette", "roles", "gadj"].forEach(k => u.searchParams.delete(k));
    new URLSearchParams(q).forEach((v, k) => u.searchParams.set(k, v));
    history.replaceState(null, "", u);
    if (!o.noHist && H.list[H.at] !== q) {
      const now = Date.now();
      if (o.drag && now - H.t < 400 && H.at > 0) H.list[H.at] = q;
      else { H.list = H.list.slice(0, H.at + 1).concat(q).slice(-200); H.at = H.list.length - 1; }
      H.t = now;
    }
    apply();
    draw(o);
  }
  function go(d) {
    const at = H.at + d;
    if (at < 0 || at >= H.list.length) return;
    H.at = at; P = fromQ(H.list[at]); commit({ noHist: true });
  }
  const setCfg = (r, c, o) => { P.cfg[r] = c; commit(o); };
  const setPal = i => { P.pal = wrap(i, N); commit(); };
  const setG = (g, o) => { P.g = g; commit(o); };

  /* ── resolve: one mode at a time (custom hex is per theme) ───── */
  function resolve(mode, useG = true) {
    const cfg = P.cfg, g = P.g;
    const base = r => {
      const c = cfg[r], h = c.hex[mode];
      if (h) return { bg: h, ink: bestInk(h), pop: true, state: "custom" };
      if (c.deep !== null) { const s = deepSw(c.deep); return { bg: s.bg[mode], ink: s.ink[mode], pop: true, state: "deep", deep: c.deep }; }
      if (c.src === "n") { const s = neutral(r, null); return { bg: s.bg[mode], ink: s.ink[mode], pop: false, state: "neutral" }; }
      const idx = c.src ?? P.pal, s = PALETTES[idx].sw[r];
      return { bg: s.bg[mode], ink: s.ink[mode], pop: s.pop, state: c.src == null ? "follow" : "locked", idx };
    };
    const eff = (r, d = 0) => {
      const m = cfg[r].mirror;
      let x = m && m !== r && d < ROLES.length ? { ...eff(m, d + 1), state: "mirror", mirror: m } : base(r);
      if (nudged(cfg[r])) { const bg = nudge(x.bg, cfg[r].adj); x = { ...x, bg, ink: bestInk(bg) }; }
      return x;
    };
    const pinned = (r, d = 0) => { const m = cfg[r].mirror; return m && m !== r && d < ROLES.length ? pinned(m, d + 1) : !!cfg[r].hex[mode]; };
    const out = {};
    for (const r of ROLES) {
      let x = eff(r);
      if (useG && !isZeroG(g) && !pinned(r)) { const bg = gShift(x.bg, g); x = { ...x, bg, ink: bestInk(bg) }; }
      const ink = cfg[r].ink === "l" ? CREAM : cfg[r].ink === "d" ? DEEP_INK : x.ink;
      out[r] = { ...x, role: r, ink, ratio: contrast(x.bg, ink) };
    }
    return out;
  }

  /* ── apply to the page ────────────────────────────────────── */
  let CUR = { mode: "light", R: resolve("light") };
  let CVD = "none";
  const modeNow = () => (document.documentElement.classList.contains("dark") ? "dark" : "light");
  function apply() {
    const mode = modeNow(), R = resolve(mode), s = document.documentElement.style;
    CUR = { mode, R };
    let page = R.page.bg;
    if (typeof TW !== "undefined" && TW.tint && R.page.state === "follow") { const h = PALETTES[P.pal].hue; page = mode === "light" ? oklch(0.925, 0.03, h) : oklch(0.2, 0.022, h); }
    s.setProperty("--page", page);
    s.setProperty("--panel", R.panel.bg);
    const derived = ["--ink", "--ink2", "--ink3", "--line", "--line2", "--glass"];
    if (R.panel.bg === TODAY.panel.bg[mode] && R.panel.ink === INK[mode]) derived.forEach(k => s.removeProperty(k));
    else {
      const i = R.panel.ink, p = R.panel.bg;
      [i, `color-mix(in srgb,${i} 80%,${p})`, `color-mix(in srgb,${i} 62%,${p})`, `color-mix(in srgb,${i} 14%,transparent)`, `color-mix(in srgb,${i} 22%,transparent)`, `color-mix(in srgb,${p} 88%,transparent)`]
        .forEach((v, k) => s.setProperty(derived[k], v));
    }
    s.setProperty("--accent", R.accent.bg); s.setProperty("--on-accent", R.accent.ink);
    for (const r of ["card", "head", "band", "mate"]) { s.setProperty(`--${r}-bg`, R[r].bg); s.setProperty(`--${r}-ink`, R[r].ink); }
    // Thumbnails keep light paper in both themes (dark mode dims them in CSS).
    // "Thumb paper = page" uses the light page; in light mode that is the page as shown, tint included.
    const L = resolve("light"), matchPage = R.thumb.mirror === "page" || L.thumb.bg === L.page.bg;
    let thumb = matchPage ? (mode === "light" ? page : L.page.bg) : R.thumb.bg;
    if (mode === "dark" && hexToOklch(thumb)[0] < 0.6) thumb = L.thumb.bg;
    s.setProperty("--thumb", thumb);
    // "Thumbs in light: Dark" puts them on the dark theme's panel colour
    s.setProperty("--thumb-dk", resolve("dark").panel.bg);
    for (let k = 0; k < 5; k++) s.setProperty("--p" + k, R["p" + k].bg);
    const app = document.getElementById("app");
    if (app) app.style.filter = CVD === "none" ? "" : `url(#pt-cvd-${CVD})`;
    if (typeof pbar === "function" && document.getElementById("pbar")?.innerHTML) pbar();
  }

  /* ── UI ───────────────────────────────────────────────────── */
  const esc = s => String(s ?? "").replace(/[&<>"']/g, c => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[c]);
  const TOOLS = { adjust: "Adjust palette", variations: "Variations", blind: "Colour blindness", quick: "Quick view", export: "Export", saved: "Saved palettes", image: "From image" };
  let ED = null, TOOL = "variations", MATRIX = false, COPIED = null, IMG = { src: null, picked: [], target: "accent" }, host = null;
  const store = (k, d) => { try { return JSON.parse(localStorage.getItem(k)) ?? d; } catch { return d; } };
  const savedColours = () => store("proto-pal-colours", null) ?? [...new Set([...(typeof THUMBS !== "undefined" ? THUMBS.map(t => t[0]) : []), ...(typeof PAGES !== "undefined" ? PAGES.map(p => p[0]) : [])])].slice(0, 24);
  const setSavedColours = v => localStorage.setItem("proto-pal-colours", JSON.stringify(v));
  const copy = (label, text) => { navigator.clipboard?.writeText(text); COPIED = label; drawPanel(); setTimeout(() => { if (COPIED === label) { COPIED = null; drawPanel(); } }, 1200); };

  const stateText = x => x.state === "follow" ? `follows #${P.pal}` : x.state === "locked" ? `locked #${x.idx}` : x.state === "neutral" ? "neutral"
    : x.state === "deep" ? `deep ${x.deep} · ${DEEP[x.deep].name}` : x.state === "custom" ? `custom (${CUR.mode})` : `= ${LABEL[x.mirror]}`;
  const chip = (h, extra = "", title = h.toUpperCase()) => `<button type="button" class="pt-chip" style="background:${h}" data-pa="usehex" data-hex="${h}" draggable="true" title="${esc(title)}" ${extra}></button>`;
  const btn = (pa, label, o = {}) => `<button type="button" class="btn${o.on ? " on" : ""}" data-pa="${pa}"${o.r ? ` data-r="${o.r}"` : ""}${o.v != null ? ` data-v="${esc(o.v)}"` : ""}${o.dis ? " disabled" : ""}${o.title ? ` title="${esc(o.title)}"` : ""}>${label}</button>`;

  function col(r) {
    const x = CUR.R[r], c = P.cfg[r], b = (pa, label, title, extra = "", on = false) => `<button type="button" data-pa="${pa}" data-r="${r}" ${extra} title="${title}"${on ? ' class="is-on"' : ""}>${label}</button>`;
    const nud = k => `<span class="nud">${b("nud", "−", "", `data-k="${k}" data-v="-1"`)}${k.toUpperCase()}${b("nud", "+", "", `data-k="${k}" data-v="1"`)}</span>`;
    return `<div class="pt-sw${ED && ED.role === r ? " on" : ""}" draggable="true" data-role="${r}" style="background:${x.bg};color:${x.ink}" title="Drag onto another to swap">
<span class="pt-sw-role">${LABEL[r]}</span>
<div class="pt-sw-ctrl">${b("lock", x.state === "follow" ? "🔓" : "🔒", x.state === "follow" ? "Lock" : "Unlock")}${b("step", "‹", "Previous for this one", 'data-v="-1"')}${b("step", "›", "Next for this one", 'data-v="1"')}${b("deep", "◐", "Deep colours", "", x.state === "deep")}${b("neutral", "◻", "Neutral", "", x.state === "neutral")}</div>
<div class="pt-sw-ctrl">${nud("l")}${nud("c")}${nud("h")}${nudged(c) ? b("clearnud", "⟲", "Clear nudges") : ""}</div>
<div class="pt-sw-foot"><button type="button" class="pt-sw-hex" data-pa="edit" data-r="${r}" title="Edit">${x.bg.toUpperCase()} ✎</button>
<span class="${x.ratio < 4.5 ? "fail" : ""}">${x.ratio.toFixed(2)}:1 ${x.ratio < 4.5 ? "✗" : "✓"}</span><span>${esc(stateText(x))}</span>
<select data-pam="${r}" title="Mirror"><option value="">mirror…</option>${ROLES.filter(o => o !== r).map(o => `<option value="${o}"${c.mirror === o ? " selected" : ""}>= ${LABEL[o]}</option>`).join("")}</select></div></div>`;
  }
  const held = () => ROLES.filter(r => CUR.R[r].state !== "follow").length;

  /* editor */
  const MODELS = ["HSB", "HSL", "RGB", "CMYK", "OKLCH"];
  const SLIDERS = {
    HSB: [["Hue", 0, 360], ["Saturation", 0, 100], ["Brightness", 0, 100]],
    HSL: [["Hue", 0, 360], ["Saturation", 0, 100], ["Lightness", 0, 100]],
    RGB: [["Red", 0, 255], ["Green", 0, 255], ["Blue", 0, 255]],
    CMYK: [["Cyan", 0, 100], ["Magenta", 0, 100], ["Yellow", 0, 100], ["Key", 0, 100]],
    OKLCH: [["Lightness", 0, 100, 0.5], ["Chroma", 0, 0.37, 0.005], ["Hue", 0, 360]],
  };
  function toModel(hex, m) {
    const rgb = hexToRgb(hex);
    if (m === "HSB") return rgbToHsv(rgb); if (m === "HSL") return rgbToHsl(rgb); if (m === "RGB") return rgb; if (m === "CMYK") return rgbToCmyk(rgb);
    const [L, C, H] = hexToOklch(hex); return [L * 100, C, H];
  }
  function fromModel(v, m) {
    if (m === "HSB") return rgbToHex(hsvToRgb(v[0], v[1], v[2])); if (m === "HSL") return rgbToHex(hslToRgb(v[0], v[1], v[2]));
    if (m === "RGB") return rgbToHex(v); if (m === "CMYK") return rgbToHex(cmykToRgb(v[0], v[1], v[2], v[3]));
    return oklch(v[0] / 100, v[1], v[2]);
  }
  const ownHex = r => resolve(CUR.mode, false)[r].bg;
  function formats(hex) {
    const rgb = hexToRgb(hex), [h, s, l] = rgbToHsl(rgb), [hh, ss, v] = rgbToHsv(rgb), [c, m, y, k] = rgbToCmyk(rgb), [L, C, H] = hexToOklch(hex);
    return [["HEX", hex.toUpperCase()], ["RGB", `rgb(${rgb.join(", ")})`], ["HSL", `hsl(${r0(h)}, ${r0(s)}%, ${r0(l)}%)`], ["HSB", `hsb(${r0(hh)}, ${r0(ss)}%, ${r0(v)}%)`],
      ["CMYK", `cmyk(${r0(c)}, ${r0(m)}, ${r0(y)}, ${r0(k)})`], ["OKLCH", `oklch(${(L * 100).toFixed(1)}% ${C.toFixed(3)} ${r0(H)})`]];
  }
  const fmtVal = (i, v) => (ED.model === "OKLCH" && i === 1 ? (+v).toFixed(3) : r0(v ?? 0));
  function slidersHTML() {
    return `<div class="pt-tabs">${MODELS.map(m => btn("model", m, { on: m === ED.model, v: m })).join("")}</div>` +
      SLIDERS[ED.model].map(([k, min, max, step = 1], i) => `<label class="pt-sl"><span>${k}</span><input type="range" min="${min}" max="${max}" step="${step}" value="${ED.vals[i] ?? 0}" data-pas="${i}"><input type="number" min="${min}" max="${max}" step="${step}" value="${fmtVal(i, ED.vals[i])}" data-pan="${i}"></label>`).join("");
  }
  function midHTML(hex) {
    const [L, C, H] = hexToOklch(hex), saved = savedColours();
    const shades = Array.from({ length: 13 }, (_, i) => oklch(0.14 + i * 0.065, C, H));
    const harm = [["Complement", 180], ["Analogous −30°", -30], ["Analogous +30°", 30], ["Triad −120°", -120], ["Triad +120°", 120], ["Split −150°", -150], ["Split +150°", 150]];
    return `<span class="pt-k">Shades</span><div class="pt-row">${shades.map(h => chip(h, "", h.toUpperCase() + (Math.abs(hexToOklch(h)[0] - L) < 0.033 ? " (current)" : ""))).join("")}</div>
<span class="pt-k">Harmonies</span><div class="pt-row">${harm.map(([n, d]) => { const h = oklch(L, C, (H + d + 360) % 360); return chip(h, "", `${n} · ${h.toUpperCase()}`); }).join("")}</div>
<span class="pt-k">Saved colours</span><div class="pt-row">${saved.length ? saved.map(h => chip(h, 'data-saved="1"', h.toUpperCase() + " · right-click to remove")).join("") : `<em class="pt-sub">♡ a colour to keep it</em>`}</div>`;
  }
  function rightHTML(r) {
    const x = CUR.R[r], c = P.cfg[r], grade = v => (v >= 7 ? "AAA" : v >= 4.5 ? "AA" : v >= 3 ? "AA large" : "Fail");
    return `<span class="pt-k">Contrast</span><div class="pt-contrast" style="background:${x.bg};color:${x.ink}"><b>${x.ratio.toFixed(2)}:1</b> <span>${grade(x.ratio)}</span><p>HPC-3 · TB 1-2 · 24 VAC</p></div>
<div class="pt-tabs">${btn("ink", "Auto", { on: c.ink === "a", v: "a" })}${btn("ink", `Light text ${contrast(x.bg, CREAM).toFixed(1)}`, { on: c.ink === "l", v: "l" })}${btn("ink", `Dark text ${contrast(x.bg, DEEP_INK).toFixed(1)}`, { on: c.ink === "d", v: "d" })}</div>
<span class="pt-k">Colour info</span><div class="pt-info">${formats(ownHex(r)).map(([k, v]) => `<button type="button" data-pa="copy" data-v="${esc(v)}" data-k="${k}"><b>${k}</b><span>${COPIED === k ? "copied ✓" : esc(v)}</span></button>`).join("")}</div>`;
  }
  function editorHTML() {
    const r = ED.role, x = CUR.R[r], hex = ownHex(r), saved = savedColours().includes(hex), c = P.cfg[r];
    const sub = (x.state === "custom" ? `custom colour, ${CUR.mode} theme only` : `from ${x.state}`) + ` · ${CUR.mode}` + (!isZeroG(P.g) && !c.hex[CUR.mode] ? ` · shown as ${x.bg.toUpperCase()} after Adjust` : "");
    return `<div class="pt-ci"><div class="pt-ci-head"><span class="pt-ci-big" style="background:${x.bg};color:${x.ink}">Aa</span><div class="who"><b>${LABEL[r]}</b><span class="pt-sub">${esc(sub)}</span></div>
<form class="pt-hex" data-paf="hex">#<input aria-label="Hex" value="${hex.slice(1).toUpperCase()}" maxlength="7" data-pah></form>
<input type="color" value="${hex}" data-pac title="Pick">
${window.EyeDropper ? btn("eye", "⌖", { title: "Eyedropper" }) : ""}${btn("copyhex", COPIED === "hex" ? "✓" : "⧉", { title: "Copy hex" })}${btn("savecol", saved ? "♥" : "♡", { title: "Save colour" })}${btn("reset", "⟲ Reset", { title: "Back to the palette" })}${btn("close", "✕", { title: "Close" })}</div>
<div class="pt-ci-body"><section class="ed-sl">${slidersHTML()}</section><section class="ed-mid">${midHTML(hex)}</section><section class="ed-right">${rightHTML(r)}</section></div></div>`;
  }
  function liveEditor(fromSlider) {
    const el = host?.querySelector(".pt-ci");
    if (!el || !ED) return;
    const r = ED.role, x = CUR.R[r], hex = ownHex(r), big = el.querySelector(".pt-ci-big");
    big.style.background = x.bg; big.style.color = x.ink;
    const hi = el.querySelector("[data-pah]"); if (document.activeElement !== hi) hi.value = hex.slice(1).toUpperCase();
    const pc = el.querySelector("[data-pac]"); if (document.activeElement !== pc) pc.value = hex;
    if (!fromSlider) { ED.vals = toModel(hex, ED.model); el.querySelector(".ed-sl").innerHTML = slidersHTML(); }
    el.querySelector(".ed-mid").innerHTML = midHTML(hex);
    el.querySelector(".ed-right").innerHTML = rightHTML(r);
  }

  /* tools */
  const VARIATIONS = [["Lighter", { b: 12 }], ["Darker", { b: -12 }], ["More vivid", { s: 35 }], ["Muted", { s: -40 }], ["Warmer", { t: 45 }], ["Cooler", { t: -45 }],
    ["Hue −20°", { h: -20 }], ["Hue +20°", { h: 20 }], ["Soft & light", { b: 10, s: -30 }], ["Deep & rich", { b: -10, s: 25 }]].map(([n, v]) => [n, { ...ZERO_G, ...v }]);
  const CVD_M = {
    protanopia: "0.567 0.433 0 0 0  0.558 0.442 0 0 0  0 0.242 0.758 0 0  0 0 0 1 0",
    deuteranopia: "0.625 0.375 0 0 0  0.7 0.3 0 0 0  0 0.3 0.7 0 0  0 0 0 1 0",
    tritanopia: "0.95 0.05 0 0 0  0 0.433 0.567 0 0  0 0.475 0.525 0 0  0 0 0 1 0",
    achromatopsia: "0.299 0.587 0.114 0 0  0.299 0.587 0.114 0 0  0.299 0.587 0.114 0 0  0 0 0 1 0",
  };
  function ensureFilters() {
    if (document.getElementById("pt-cvd")) return;
    document.body.insertAdjacentHTML("beforeend", `<svg id="pt-cvd" width="0" height="0" style="position:absolute" aria-hidden="true">${Object.entries(CVD_M).map(([k, m]) => `<filter id="pt-cvd-${k}"><feColorMatrix type="matrix" values="${m}"/></filter>`).join("")}</svg>`);
  }
  const vstrip = cols => `<span class="pt-vstrip">${cols.map(h => `<i style="background:${h}"></i>`).join("")}</span>`;
  async function extract(src, k = 8) {
    const img = new Image(); img.src = src; await img.decode();
    const cv = document.createElement("canvas"); cv.width = 64; cv.height = Math.max(1, r0((64 * img.height) / img.width));
    const ctx = cv.getContext("2d"); ctx.drawImage(img, 0, 0, cv.width, cv.height);
    const d = ctx.getImageData(0, 0, cv.width, cv.height).data, px = [];
    for (let i = 0; i < d.length; i += 4) px.push([d[i], d[i + 1], d[i + 2]]);
    px.sort((a, b) => a[0] + a[1] + a[2] - (b[0] + b[1] + b[2]));
    let cents = Array.from({ length: k }, (_, i) => px[Math.floor(((i + 0.5) / k) * px.length)]);
    for (let it = 0; it < 10; it++) {
      const sums = cents.map(() => [0, 0, 0, 0]);
      for (const p of px) {
        let best = 0, bd = Infinity;
        cents.forEach((c, j) => { const dd = (p[0] - c[0]) ** 2 + (p[1] - c[1]) ** 2 + (p[2] - c[2]) ** 2; if (dd < bd) { bd = dd; best = j; } });
        const sm = sums[best]; sm[0] += p[0]; sm[1] += p[1]; sm[2] += p[2]; sm[3]++;
      }
      cents = sums.map((sm, j) => (sm[3] ? [sm[0] / sm[3], sm[1] / sm[3], sm[2] / sm[3]] : cents[j]));
    }
    return [...new Set(cents.map(c => rgbToHex(c)))];
  }
  function toolHTML() {
    const R = CUR.R, hexOf = r => R[r].bg;
    if (TOOL === "adjust") return `<div class="pt-tp"><p class="pt-sub">Shifts every role at once. Hand-picked colours stay as picked.</p>${[["h", "Hue", -180, 180], ["s", "Saturation", -100, 100], ["b", "Brightness", -100, 100], ["t", "Temperature", -100, 100]]
      .map(([k, l, min, max]) => `<label class="pt-sl"><span>${l}</span><input type="range" min="${min}" max="${max}" value="${P.g[k]}" data-pag="${k}"><input type="number" min="${min}" max="${max}" value="${P.g[k]}" data-pagn="${k}"></label>`).join("")}
${btn("greset", "⟲ Reset adjustments", { dis: isZeroG(P.g) })}</div>`;
    if (TOOL === "variations") return `<div class="pt-grid">${VARIATIONS.map(([n, v], i) => `<button type="button" class="pt-var" data-pa="variation" data-v="${i}">${vstrip(ROLES.map(r => gShift(hexOf(r), v)))}${n}</button>`).join("")}</div>`;
    if (TOOL === "blind") return `<div class="pt-tabs">${["none", ...Object.keys(CVD_M)].map(k => btn("cvd", k === "none" ? "Normal vision" : k[0].toUpperCase() + k.slice(1), { on: CVD === k, v: k })).join("")}</div>`;
    if (TOOL === "quick") return `<div class="pt-tabs">${btn("matrix", "Roles", { on: !MATRIX, v: "0" })}${btn("matrix", "Contrast between roles", { on: MATRIX, v: "1" })}</div>` + (!MATRIX
      ? `<div class="pt-quick">${ROLES.map(r => `<div style="background:${R[r].bg};color:${R[r].ink}"><b>${LABEL[r]}</b><span>${R[r].bg.toUpperCase()}</span><span>text ${R[r].ink.toUpperCase()} · ${R[r].ratio.toFixed(2)}:1 ${R[r].ratio >= 4.5 ? "✓" : "✗"}</span></div>`).join("")}</div>`
      : `<table class="pt-matrix"><thead><tr><th></th>${ROLES.map(r => `<th style="background:${hexOf(r)}" title="${LABEL[r]}"></th>`).join("")}</tr></thead><tbody>${ROLES.map(a => `<tr><th style="background:${hexOf(a)};color:${R[a].ink}">${LABEL[a]}</th>${ROLES.map(b => { const v = contrast(hexOf(a), hexOf(b)); return `<td class="${a === b ? "self" : v < 1.25 ? "close" : ""}">${a === b ? "—" : v.toFixed(2)}</td>`; }).join("")}</tr>`).join("")}</tbody></table><p class="pt-sub">Red: under 1.25:1, the two only separate by hue.</p>`);
    if (TOOL === "export") return `<div class="pt-tabs">${btn("exp", COPIED === "link" ? "Copied ✓" : "Copy link", { v: "link" })}${btn("exp", COPIED === "css" ? "Copied ✓" : `Copy CSS (${CUR.mode})`, { v: "css" })}${btn("exp", COPIED === "json" ? "Copied ✓" : "Copy JSON (both themes)", { v: "json" })}${btn("exp", COPIED === "hexl" ? "Copied ✓" : "Copy hex list", { v: "hexl" })}</div><pre class="pt-export">${esc(exportCss())}</pre>`;
    if (TOOL === "saved") {
      const list = store("proto-pal-saved", []);
      return `<form class="pt-tabs" data-paf="savepal"><input type="text" placeholder="Name this palette" data-pasn>${btn("", "Save current palette")}</form>
${list.length ? "" : `<p class="pt-sub">Nothing saved yet. Saved palettes stay in this browser.</p>`}<div class="pt-grid">${list.map((p, i) => `<div class="pt-var"><button type="button" data-pa="loadpal" data-v="${i}">${vstrip(p.colours)}${esc(p.name)}</button><button type="button" class="x" data-pa="delpal" data-v="${i}" title="Delete">✕</button></div>`).join("")}</div>`;
    }
    if (TOOL === "image") return `<div class="pt-tabs">${btn("imgthumb", "Use a job thumbnail")}<label class="btn pt-file">Upload an image…<input type="file" accept="image/*" data-pafile hidden></label><span class="pt-sub">Apply to</span><select data-patarget>${ROLES.map(r => `<option value="${r}"${IMG.target === r ? " selected" : ""}>${LABEL[r]}</option>`).join("")}</select></div>
${IMG.src ? `<div class="pt-img"><img src="${esc(IMG.src)}" alt=""><div><p class="pt-sub">Click a colour to put it on ${LABEL[IMG.target]}, or drag it onto any role.</p><div class="pt-row">${IMG.picked.map(h => chip(h, 'data-totarget="1"')).join("")}</div></div></div>` : ""}`;
    return "";
  }
  function exportCss() { return `:root {\n${ROLES.map(r => `  --${r}-bg: ${CUR.R[r].bg};\n  --${r}-ink: ${CUR.R[r].ink};`).join("\n")}\n}`; }

  function drawPanel() {
    const el = host?.querySelector(".pt-panel");
    if (!el) return;
    el.innerHTML = ED ? editorHTML() : TOOL ? toolHTML() : "";
  }
  function drawStrip() {
    if (!host) return;
    host.querySelector(".pt-strip").innerHTML = ROLES.map(col).join("");
    host.querySelector(".pt-tools").innerHTML = btn("undo", "↶ Undo", { dis: H.at <= 0, title: "Ctrl+Z" }) + btn("redo", "↷ Redo", { dis: H.at >= H.list.length - 1, title: "Ctrl+Shift+Z" }) + `<span class="pt-sep"></span>` +
      Object.entries(TOOLS).map(([k, l]) => btn("tool", l + ((k === "adjust" && !isZeroG(P.g)) || (k === "blind" && CVD !== "none") ? " •" : ""), { on: TOOL === k && !ED, v: k })).join("");
    const tp = host.querySelector("[data-pathumb]");
    if (tp) tp.innerHTML = btn("thumbpage", "Thumb paper = page", { on: P.cfg.thumb.mirror === "page" || resolve("light").thumb.bg === resolve("light").page.bg, title: "Thumbnails sit flush with the page, both themes" });
    const h = held();
    host.querySelector(".pt-name").textContent = `Global #${P.pal} — ${PALETTES[P.pal].name}${h ? ` · ${h} held` : ""}`;
  }
  function drawLay() {
    const el = host?.querySelector(".pt-lay");
    if (!el) return;
    const defR = { A: 3, B: 18, C: 10 }[V], defG = { A: { hair: 1, air: 8, airy: 16 }[TW.bsp || "airy"], B: 22, C: 0 }[V];
    el.innerHTML = `<label><span>Gap <b data-pagl>${TW.gap ?? defG}px</b>${TW.gap != null ? ` <button type="button" class="k" data-pa="gapreset">reset</button>` : ""}</span><input type="range" min="0" max="48" value="${TW.gap ?? defG}" data-pagap${V === "C" ? " disabled title=\"Bento and Floating\"" : ""}></label>
<label><span>Corners <b data-parl>${TW.radius ?? defR}px</b>${TW.radius != null ? ` <button type="button" class="k" data-pa="radreset">reset</button>` : ""}</span><input type="range" min="0" max="36" value="${TW.radius ?? defR}" data-parad></label>
<label><span>Shadow</span><select data-pashadow>${["none", "soft", "lifted"].map(s => `<option${TW.shadow === s ? " selected" : ""}>${s}</option>`).join("")}</select></label>
<label class="row1"><input type="checkbox" data-patint${TW.tint ? " checked" : ""}> Tint page from palette</label>
<label><span>Go to palette #</span><form data-paf="goto"><input type="text" placeholder="0–${N - 1}" data-pagoto></form></label>
${btn("theme", `Theme: ${CUR.mode} ⇄`)}`;
  }
  function draw(o = {}) {
    if (!host || !host.isConnected) return;
    drawStrip();
    if (o.drag && ED) liveEditor(o.fromSlider);
    else if (ED && host.querySelector(".pt-ci")) liveEditor(false);
    else if (!o.keepPanel) drawPanel();
  }
  function mount(el) {
    host = el;
    ensureFilters();
    el.innerHTML = `<div class="pt-strip"></div><div class="pt-tools"></div><div class="pt-panel"></div><div class="pt-name"></div>
<div class="pt-acts">${btn("lockall", "Lock all")}${btn("unlockall", "Unlock all")}${btn("default", "Reset to default")}${btn("today", "Original colours")}<span class="pt-sep"></span><span data-pathumb></span></div><div class="pt-lay"></div>
<div class="k pt-keys">, . palette (held roles stay) · Space random · 1–9 lock a role · Ctrl+Z / Ctrl+Shift+Z · T tweaks · click a hex to edit · drag a swatch onto another to swap</div>`;
    drawStrip(); drawPanel(); drawLay();
  }

  /* ── actions ──────────────────────────────────────────────── */
  const tw = () => document.getElementById("tw");
  function toggle(on) {
    const el = tw(), next = on ?? !el.classList.contains("on");
    if (next && !el.classList.contains("on")) { ED = null; TOOL = "variations"; }
    el.classList.toggle("on", next);
    if (next) tweaks();
  }
  function setHex(r, h, o) {
    const c = P.cfg[r];
    setCfg(r, { ...FREE(), ink: c.ink, hex: { ...c.hex, [CUR.mode]: h } }, o);
  }
  function dropOn(target, dt) {
    const hex = normHex(dt.getData("text/pt-hex"));
    if (hex) return setHex(target, hex);
    const from = dt.getData("text/pt-role");
    if (!ROLES.includes(from) || from === target) return;
    const own = resolve(CUR.mode, false), a = P.cfg[target], b = P.cfg[from], m = CUR.mode;
    P.cfg[target] = { ...FREE(), hex: { ...a.hex, [m]: own[from].bg } };
    P.cfg[from] = { ...FREE(), hex: { ...b.hex, [m]: own[target].bg } };
    commit();
  }
  function act(pa, el) {
    const r = el.dataset.r, v = el.dataset.v, c = r && P.cfg[r], x = r && CUR.R[r];
    switch (pa) {
      case "lock": return setCfg(r, x.state === "follow" ? { ...c, src: P.pal } : { ...FREE(), adj: c.adj });
      case "step": {
        const d = +v;
        if (x.state === "deep") return setCfg(r, { ...c, mirror: null, deep: wrap((x.deep ?? 0) + d, DEEP.length) });
        return setCfg(r, { ...c, mirror: null, deep: null, hex: { ...c.hex, [CUR.mode]: null }, src: wrap((x.idx ?? P.pal) + d, N) });
      }
      case "deep": return setCfg(r, x.state === "deep" ? { ...FREE(), adj: c.adj } : { ...c, mirror: null, src: null, hex: { light: null, dark: null }, deep: c.deep ?? 4 });
      case "neutral": return setCfg(r, x.state === "neutral" ? { ...FREE(), adj: c.adj } : { ...c, mirror: null, deep: null, hex: { light: null, dark: null }, src: "n" });
      case "nud": return setCfg(r, { ...c, adj: { ...c.adj, [el.dataset.k]: c.adj[el.dataset.k] + +v } });
      case "clearnud": return setCfg(r, { ...c, adj: { l: 0, c: 0, h: 0 } });
      case "edit": ED = ED && ED.role === r ? null : { role: r, model: ED?.model || "HSB", vals: [] }; if (ED) ED.vals = toModel(ownHex(r), ED.model); drawStrip(); drawPanel(); return;
      case "undo": return go(-1);
      case "redo": return go(1);
      case "tool": ED = null; TOOL = TOOL === v ? null : v; drawStrip(); drawPanel(); return;
      case "lockall": ROLES.forEach(k => { if (!isHeld(P.cfg[k])) P.cfg[k] = { ...P.cfg[k], src: P.pal }; }); return commit();
      case "unlockall": P.cfg = fresh(); return commit();
      case "today": P = { pal: 0, cfg: fresh(), g: { ...ZERO_G } }; return commit();
      case "default": P = { pal: DEFAULT, cfg: fresh(), g: { ...ZERO_G } }; return commit();
      case "thumbpage": return setCfg("thumb", { ...FREE(), mirror: P.cfg.thumb.mirror === "page" ? null : "page" });
      case "theme": TW.theme = CUR.mode === "dark" ? "light" : "dark"; return saveTw();
      case "gapreset": TW.gap = null; return saveTw();
      case "radreset": TW.radius = null; return saveTw();
      case "pprev": return setPal(P.pal - 1);
      case "pnext": return setPal(P.pal + 1);
      case "rand": return setPal(Math.floor(Math.random() * N));
      case "toggle": return toggle();
      // editor
      case "model": ED.model = v; ED.vals = toModel(ownHex(ED.role), v); host.querySelector(".ed-sl").innerHTML = slidersHTML(); return;
      case "usehex": {
        const h = normHex(el.dataset.hex);
        if (el.dataset.totarget) return setHex(IMG.target, h);
        if (ED) return setHex(ED.role, h);
        return;
      }
      case "ink": return setCfg(ED.role, { ...P.cfg[ED.role], ink: v });
      case "copy": return copy(el.dataset.k, v);
      case "copyhex": return copy("hex", ownHex(ED.role).toUpperCase());
      case "savecol": { const h = ownHex(ED.role), s = savedColours(); if (!s.includes(h)) setSavedColours([h, ...s].slice(0, 24)); return drawPanel(); }
      case "reset": return setCfg(ED.role, FREE());
      case "close": ED = null; drawStrip(); drawPanel(); return;
      case "eye": new window.EyeDropper().open().then(res => { const h = normHex(res.sRGBHex); if (h) setHex(ED.role, h); }).catch(() => {}); return;
      // tools
      case "greset": return setG({ ...ZERO_G });
      case "variation": return setG({ ...VARIATIONS[+v][1] });
      case "cvd": CVD = v; apply(); drawStrip(); drawPanel(); return;
      case "matrix": MATRIX = v === "1"; return drawPanel();
      case "exp": {
        if (v === "link") return copy("link", location.href);
        if (v === "css") return copy("css", exportCss());
        if (v === "hexl") return copy("hexl", ROLES.map(r => CUR.R[r].bg).join(", "));
        const both = Object.fromEntries(MODES.map(m => [m, resolve(m)]));
        return copy("json", JSON.stringify(Object.fromEntries(ROLES.map(r => [r, { bg: T(both.light[r].bg, both.dark[r].bg), ink: T(both.light[r].ink, both.dark[r].ink) }])), null, 2));
      }
      case "loadpal": { const p = store("proto-pal-saved", [])[+v]; if (p) { P = fromQ(p.q); commit(); } return; }
      case "delpal": { const l = store("proto-pal-saved", []); l.splice(+v, 1); localStorage.setItem("proto-pal-saved", JSON.stringify(l)); return drawPanel(); }
      case "imgthumb": {
        const id = (typeof S !== "undefined" && S.job) || (typeof JOBS !== "undefined" && JOBS[0]?.id);
        if (id) loadImg(`/api/proto/thumb?job=${encodeURIComponent(id)}`);
        return;
      }
    }
  }
  function loadImg(src) { IMG.src = src; IMG.picked = []; drawPanel(); extract(src).then(c => { if (IMG.src === src) { IMG.picked = c; drawPanel(); } }).catch(() => {}); }

  /* events: buttons anywhere (strip, panel, bottom bar) */
  document.addEventListener("click", e => {
    const b = e.target.closest("[data-pa]");
    if (!b || !(b.closest("#pal") || b.closest("#pbar"))) return;
    if (b.disabled) return;
    act(b.dataset.pa, b);
  });
  document.addEventListener("submit", e => {
    const f = e.target.closest("[data-paf]");
    if (!f) return;
    e.preventDefault();
    const k = f.dataset.paf;
    if (k === "hex") { const h = normHex(f.querySelector("input").value); if (h) setHex(ED.role, h); else liveEditor(false); }
    if (k === "goto") { const i = parseInt(f.querySelector("input").value, 10); if (!isNaN(i)) setPal(i); }
    if (k === "savepal") {
      const l = store("proto-pal-saved", []), name = f.querySelector("input").value.trim() || `Palette ${l.length + 1}`;
      l.unshift({ name, q: qstr(), colours: ROLES.map(r => CUR.R[r].bg) });
      localStorage.setItem("proto-pal-saved", JSON.stringify(l)); drawPanel();
    }
  });
  document.addEventListener("focusout", e => { if (e.target.matches("[data-pah]")) { const h = normHex(e.target.value); if (h && ED && h !== ownHex(ED.role)) setHex(ED.role, h); } });
  document.addEventListener("input", e => {
    const t = e.target;
    if (!t.closest("#pal")) return;
    if (t.matches("[data-pas],[data-pan]")) {
      const i = +(t.dataset.pas ?? t.dataset.pan), [, min, max] = SLIDERS[ED.model][i];
      ED.vals[i] = Math.min(max, Math.max(min, +t.value));
      const row = t.closest(".pt-sl");
      if (t.dataset.pas != null) row.querySelector("[data-pan]").value = fmtVal(i, ED.vals[i]); else row.querySelector("[data-pas]").value = ED.vals[i];
      return setHex(ED.role, fromModel(ED.vals, ED.model), { drag: true, fromSlider: true });
    }
    if (t.matches("[data-pac]")) return setHex(ED.role, t.value, { drag: true });
    if (t.matches("[data-pag],[data-pagn]")) {
      const k = t.dataset.pag ?? t.dataset.pagn, g = { ...P.g, [k]: +t.value || 0 };
      const row = t.closest(".pt-sl"); (t.dataset.pag ? row.querySelector("[data-pagn]") : row.querySelector("[data-pag]")).value = g[k];
      P.g = g; commit({ drag: true, keepPanel: true }); host.querySelector('[data-pa="greset"]')?.toggleAttribute("disabled", isZeroG(g)); return;
    }
    if (t.matches("[data-pagap]")) { TW.gap = +t.value; localStorage.setItem("proto-tw", JSON.stringify(TW)); applyTw(); host.querySelector("[data-pagl]").textContent = TW.gap + "px"; return; }
    if (t.matches("[data-parad]")) { TW.radius = +t.value; localStorage.setItem("proto-tw", JSON.stringify(TW)); applyTw(); host.querySelector("[data-parl]").textContent = TW.radius + "px"; return; }
  });
  document.addEventListener("change", e => {
    const t = e.target;
    if (!t.closest("#pal")) return;
    if (t.matches("[data-pam]")) { const r = t.dataset.pam; return setCfg(r, { ...FREE(), adj: P.cfg[r].adj, mirror: t.value || null }); }
    if (t.matches("[data-pashadow]")) { TW.shadow = t.value; return saveTw(); }
    if (t.matches("[data-patint]")) { TW.tint = t.checked; return saveTw(); }
    if (t.matches("[data-patarget]")) { IMG.target = t.value; return drawPanel(); }
    if (t.matches("[data-pafile]") && t.files[0]) return loadImg(URL.createObjectURL(t.files[0]));
    if (t.matches("[data-pagap],[data-parad]")) return saveTw();
  });
  document.addEventListener("contextmenu", e => {
    const b = e.target.closest('[data-saved="1"]');
    if (!b) return;
    e.preventDefault();
    setSavedColours(savedColours().filter(h => h !== b.dataset.hex)); drawPanel();
  });
  document.addEventListener("dragstart", e => {
    const ch = e.target.closest?.(".pt-chip"), sw = e.target.closest?.(".pt-sw");
    if (ch) e.dataTransfer.setData("text/pt-hex", ch.dataset.hex);
    else if (sw) e.dataTransfer.setData("text/pt-role", sw.dataset.role);
  });
  document.addEventListener("dragover", e => { if (e.target.closest?.(".pt-sw")) e.preventDefault(); });
  document.addEventListener("drop", e => { const sw = e.target.closest?.(".pt-sw"); if (!sw) return; e.preventDefault(); dropOn(sw.dataset.role, e.dataTransfer); });
  document.addEventListener("keydown", e => {
    const t = e.target;
    if (/^(INPUT|TEXTAREA|SELECT)$/.test(t.tagName) || t.isContentEditable) return;
    if ((e.ctrlKey || e.metaKey) && (e.key === "z" || e.key === "Z" || e.key === "y")) { e.preventDefault(); go(e.shiftKey || e.key === "y" ? 1 : -1); return; }
    if (e.ctrlKey || e.metaKey || e.altKey) return;
    const d = parseInt(e.key, 10);
    if (d >= 1 && d <= 9) { const r = ROLES[d - 1], c = P.cfg[r]; return setCfg(r, isHeld(c) ? { ...FREE(), adj: c.adj } : { ...c, src: P.pal }); }
    if (e.key === ",") return setPal(P.pal - 1);
    if (e.key === ".") return setPal(P.pal + 1);
    if (e.key === " ") { e.preventDefault(); return setPal(Math.floor(Math.random() * N)); }
    if (e.key === "t" || e.key === "T") return toggle();
  });

  /* the bottom bar's palette strip */
  function barHTML() {
    return `<span class="sep"></span><button type="button" data-pa="pprev" aria-label="Previous palette">‹</button><span class="pt-bstrip" data-pa="toggle" title="${esc(PALETTES[P.pal].name)}">${ROLES.map(r => `<i style="background:${CUR.R[r].bg}"${CUR.R[r].state !== "follow" ? ' class="held"' : ""}></i>`).join("")}<em>${P.pal}/${N - 1}</em></span><button type="button" data-pa="pnext" aria-label="Next palette">›</button><button type="button" data-pa="rand" aria-label="Random palette">⚄</button>`;
  }

  return { apply, mount, barHTML, toggle, drawLay, get count() { return N; } };
})();
