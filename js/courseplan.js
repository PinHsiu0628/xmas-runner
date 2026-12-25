'use strict';
// The whole course of a game as a list, made before the game starts and without the game: a pure function of
// (road pieces, seed, game number, settings). Nothing the player, the pictures, the page's history or three.js
// does can change it (12/25: three.js draws chance numbers for its ids when a shared model is made for the first
// time; those came out of the course's numbers, so the first games of every page got other courses).
// Runs in the page (js/course.js) and in node (bot/realdata/manifest.js) with the same result.
(function (root) {
  const clamp = (v, a, b) => Math.max(a, Math.min(b, v));
  function rng(a) {                                      // mulberry32
    a >>>= 0;
    return () => { a = (a + 0x6D2B79F5) >>> 0; let t = Math.imul(a ^ (a >>> 15), a | 1); t ^= t + Math.imul(t ^ (t >>> 7), t | 61); return ((t ^ (t >>> 14)) >>> 0) / 4294967296; };
  }
  function hash(s) {                                     // two FNV-1a lanes, 16 hex digits
    let a = 0x811c9dc5, b = 0x01000193;
    for (let i = 0; i < s.length; i++) { const c = s.charCodeAt(i); a = Math.imul(a ^ c, 0x01000193) >>> 0; b = Math.imul(b ^ c, 0x01000197) >>> 0; b = (b ^ (b >>> 13)) >>> 0; }
    return a.toString(16).padStart(8, '0') + b.toString(16).padStart(8, '0');
  }
  const seedOf = (...v) => parseInt(hash(v.join('|')).slice(0, 8), 16);
  const r4 = (v) => Math.round(v * 1e4) / 1e4;
  const DEF = { PX: 5.4, PH: 0.5, SPEED: 26, RUSH_MUL: 1.5, T_SHIELD: 4.8, RUNUP: 230, LEN: 11000 };
  const NX = 109, WAY_V = 5, STEP = 0.5, HD = { wall: 0.55, spikes: 0.6, fence: 0.45, ice: 0.7 };
  // The measuring took a few batteries and bits of flame for walls (12/24: all 22 'walls', 'fences' and 'ice'
  // narrower than 0.25 half road widths were checked in the pictures); real ones start at 0.40
  const real = ([k, , a, b]) => !((k === 'wall' || k === 'fence' || k === 'ice') && b - a < 0.25);
  // Some measured pieces, and some joins, leave no way through (a wall read too wide by a few pixels, two rows too
  // close); people run 14 km in the App, so its own courses always have one. A player who sees everything and
  // moves WAY_V u/s at skating speed must get through, or another piece is drawn.
  function passes(ok, objs, len, mir, sq, dx, K, UX, c) {
    const X0 = -c.PX, DX = 2 * c.PX / (NX - 1), BODY = c.PH + 0.05, n = Math.ceil(len / STEP) + 1, blk = [];
    for (const [k, m, a, b] of objs) {
      if (!(k in HD)) continue;
      const u0 = clamp((mir ? -b : a) * UX + dx, -6.6, 6.6) - BODY, u1 = clamp((mir ? -a : b) * UX + dx, -6.6, 6.6) + BODY, d = m * K * sq;
      for (let q = Math.max(0, Math.floor((d - HD[k] - 0.3) / STEP)); q <= Math.ceil((d + HD[k] + 0.3) / STEP); q++) (blk[q] = blk[q] || []).push([u0, u1]);
    }
    const shl = objs.filter(([k]) => k === 'shield').map(([, m, a, b]) => [Math.round(m * K * sq / STEP), clamp((mir ? -b : a) * UX + dx, -6.6, 6.6), clamp((mir ? -a : b) * UX + dx, -6.6, 6.6)]);
    let safe = -1, now = ok.slice(), acc = 0; const mv = WAY_V * UX * STEP / (c.SPEED * c.RUSH_MUL) / DX;
    for (let q = 0; q < n; q++) {
      acc += mv; const m = Math.floor(acc); acc -= m;
      const nx = new Uint8Array(NX); let any = 0;
      for (let i = 0; i < NX; i++) {
        let v = 0; for (let j = Math.max(0, i - m); j <= Math.min(NX - 1, i + m) && !v; j++) v = now[j];
        if (v) for (const [sq0, a, b] of shl) if (sq0 === q && Math.abs(X0 + i * DX - (a + b) / 2) < 1) safe = q + c.T_SHIELD * c.SPEED * 0.9 / STEP;   // a shield within reach opens the road
        if (v && blk[q] && q > safe) { const x = X0 + i * DX; for (const [a, b] of blk[q]) if (x > a && x < b) { v = 0; break; } }
        nx[i] = v; any |= v;
      }
      if (!any) return null;
      now = nx;
    }
    return now;
  }
  // one measured object -> what stands on the road, everything drawn by chance included
  function objects(o, d0, mir, sq, dx, K, UX, rnd) {
    let [kind, m, u0, u1] = o; if (mir) [u0, u1] = [-u1, -u0];
    const R = (a, b) => a + rnd() * (b - a), d = r4(d0 + m * K * sq), x0 = clamp(u0 * UX + dx, -6.6, 6.6), x1 = clamp(u1 * UX + dx, -6.6, 6.6), x = (x0 + x1) / 2, w = x1 - x0;
    const unit = (n) => Array.from({ length: n }, (_, i) => ({ k: kind, d, a: r4(x0 + i * w / n), b: r4(x0 + (i + 1) * w / n) }));
    if (kind === 'wall' || kind === 'ice') return [{ k: kind, d, x: r4(x), w: r4(w) }];
    if (kind === 'spikes') return unit(Math.max(1, Math.round(w / 2.95)));
    if (kind === 'fence') return unit(Math.max(1, Math.round(w / 2.1)));
    if (kind === 'flame') return [{ k: kind, d, x: r4(clamp(x, -5, 5)), L: r4(R(4, 4.8)), om: r4((mir ? 1 : -1) * R(1, 1.25)), ang: r4((mir ? 5 : 175) * Math.PI / 180), START: 43 }];
    if (kind === 'saw') { const edge = Math.abs(x) > 0.7 * UX, s = edge ? x : R(-0.03, 0.03) * UX; return [{ k: kind, d, x0: r4(s), v: r4(edge ? 0 : (x - s) / 1.2), START: 56 }]; }
    return [{ k: kind, d, x: r4(clamp(x, -5.2, 5.2)), ph: r4(R(0, 6)) }];
  }
  // o.open: the App's own beginning (metres are then the App's): the dash to 800 m, one of the measured stretches to 884 m
  // under the opening shield, then the piece 7 of the 8 recorded games go on with (921), or the other one (997, from 862 m).
  // o: { seed, game, vary, first: ['921'], pool: [piece numbers allowed], C: {settings} }
  function plan(DATA, o) {
    const c = Object.assign({}, DEF, o.C || {}), K = DATA.units_per_m, UX = DATA.units_per_u, L = DATA.pieces.map((p) => ({ len: p.len, objects: p.objects.filter(real) }));
    const pool = o.pool && o.pool.length ? o.pool : Array.from({ length: DATA.n }, (_, i) => i), firsts = (o.first || []).filter((s) => s !== ''), first = firsts.length ? firsts[o.game % firsts.length] : null;
    const rnd = rng(seedOf('course', o.seed, o.game)), R = (a, b) => a + rnd() * (b - a), out = [];
    let cur = c.RUNUP + 14, last = -1, ok = new Uint8Array(NX).fill(1), redrawn = 0;
    let open = o.open ? 1 : 0;
    const SQ = o.sq || [0.92, 1.2];                       // stretching of a piece; the default makes roads 6% longer on average, so 6% emptier than the App's (realdata/density.py)
    if (open) {
      const n = Object.keys(DATA.open)[Math.floor(rnd() * Object.keys(DATA.open).length)], alt = rnd() < 0.125, end = alt ? 862 : 884, pr = rng(seedOf('open', o.seed, o.game)), objs = [];
      for (const q of DATA.open[n].objects) if (800 + q[1] < end) objs.push(...objects(q, 800 * K, false, 1, 0, K, UX, pr));
      const p = { k: -1, id: 'open' + n, mir: 0, sq: 1, dx: 0, d0: r4(800 * K), len: r4((end - 800) * K), objs }; p.h = hash(JSON.stringify(p)); out.push(p);
      cur = end * K; firsts[0] = alt ? '997' : '921';
    }
    for (let k = 0; cur < c.LEN; k++) {
      const lead = k === 0 && (open || first !== null), first1 = open ? firsts[0] : first; let i, mir, sq, dx, nx = null;
      for (let tries = 0; !nx; tries++) {
        if (lead && tries < 20) i = first1 in DATA.named ? DATA.named[first1] : +first1;
        else do { i = pool[Math.floor(rnd() * pool.length)]; } while (i === last && pool.length > 1);
        const v = open && lead ? 0 : o.vary || (lead && o.vary !== 0);   // the App's beginning is always the same, unmirrored
        mir = v ? rnd() < 0.5 : false; sq = v ? r4(R(SQ[0], SQ[1])) : 1; dx = v ? r4(R(-0.35, 0.35)) : 0;
        nx = passes(ok, L[i].objects, L[i].len * K * sq, mir, sq, dx, K, UX, c);
        if (!nx) { redrawn++; if (tries > 60) nx = new Uint8Array(NX).fill(1); }
      }
      ok = nx;
      const pr = rng(seedOf('piece', o.seed, o.game, k)), objs = [];     // its own numbers: what one piece holds cannot move the next
      for (const q of L[i].objects) objs.push(...objects(q, cur, mir, sq, dx, K, UX, pr));
      const p = { k, id: i, mir: mir ? 1 : 0, sq, dx, d0: r4(cur), len: r4(L[i].len * K * sq), objs }; p.h = hash(JSON.stringify(p)); out.push(p);
      cur += L[i].len * K * sq; last = i;
    }
    const m = { v: 2, seed: o.seed, game: o.game, vary: o.vary ? 1 : 0, open, C: c, redrawn, pieces: out }; m.hash = hash(out.map((p) => p.h).join('')); return m;
  }
  const api = { plan, hash, rng, seedOf };
  if (typeof module !== 'undefined' && module.exports) module.exports = api; else root.XRPlan = api;
})(typeof window !== 'undefined' ? window : globalThis);
