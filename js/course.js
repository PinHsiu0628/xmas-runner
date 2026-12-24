'use strict';
// &course=real: courses built from pieces measured on recordings of the phone App (which itself joins
// ready-made pieces at random), with the App's rules: 90 battery, every touch costs 36, cans +5,
// 1.5x skate rush for 5 s, and the last seconds of the opening shield. Test bench only.
//   &cfg=CSEED:n     which courses (game k of a page is always the same course)          CAP:11300     end a game after this many units (10 km)
//   &piece=921|974|<index>  start each game with this piece (87_174_79: they take turns)          &vary=1  mirror, squeeze, shift
(function (XR) {
  const P = new URLSearchParams(location.search);
  if (P.get('course') !== 'real') return;
  const { C, U, models: md, ent: E } = XR;
  const rq = new XMLHttpRequest(); rq.open('GET', 'bot/realdata/course.json', false); rq.send();
  const DATA = JSON.parse(rq.responseText), K = DATA.units_per_m, UX = DATA.units_per_u;
  const own = {};                                    // numbers set by &cfg= win over these
  for (const kv of (P.get('cfg') || '').split(',')) own[kv.split(':')[0]] = 1;
  const set = (o) => { for (const k in o) if (!own[k]) C[k] = o[k]; };
  set({ ENERGY_MAX: 90, DRAIN_M: 66, CAN_VALUE: 5, RUSH_MUL: 1.5, T_RUSH: 5, SKATE_NEED: 14, PX: 5.4, DMG: 36, RUNUP: 230, T_SHIELD: 4.8, CAP: 0, GIFT_E: 0 });
  // the App's games begin with a dash (to 800 m) and a shield (to ~890 m): here RUNUP units of empty
  // road under the shield, in which the AI finds Santa and calibrates. The score counts from there.
  set({ START_SHIELD: C.RUNUP / C.SPEED });
  const VARY = +(P.get('vary') || 0), FIRSTS = (P.get('piece') || '').split('_'); let FIRST = FIRSTS[0];
  const unit = (x0, x1, d, n, add) => { const w = (x1 - x0) / n; for (let i = 0; i < n; i++) add(x0 + i * w, x0 + (i + 1) * w, d); };
  // obstacle parts stand side by side, each hurts on its own (as in the App: two at once = -36 -36)
  // the App's shield: a plain gold one that always faces the player
  // as large (0.21-0.29 half road widths) and as bright as in the App (154509 at 3,893 m); it was 0.14 and brown
  const GOLD = new THREE.MeshStandardMaterial({ color: 0xffb52a, emissive: 0xb87400, emissiveIntensity: 0.75, roughness: 0.5 });
  const shield0 = md.shield;
  md.shield = function () { const g = shield0(), sp = g.userData.spin; sp.children[1].visible = false; sp.scale.setScalar(1.45); sp.position.y = 1.3; sp.children.forEach((c) => { c.material = GOLD; }); g.userData = { spin: new THREE.Group() }; return g; };
  // What covers the App's road: at each goal a small gift with the metres near the top for about a second, that
  // rises and shrinks away; now and then, with a shield, an animal on an orange ribbon over the right half.
  // None of this game's own ribbons, and a goal brings no battery (App, 154509 at 5,000 m: 54 before and after).
  const css = document.createElement('style'); css.textContent = '#banner,#bigText{display:none!important} .appcover{position:fixed;pointer-events:none;z-index:9;text-align:center;font:800 4.4vw sans-serif;color:#fff;text-shadow:0 0 3px #000,0 0 3px #000;line-height:1.05}';
  document.head.appendChild(css);
  const gift = document.createElement('div'), bear = document.createElement('div'); gift.className = bear.className = 'appcover';
  gift.innerHTML = '<div style="font-size:21vw;line-height:1">🎁</div><div>Meters</div><div class="n"></div>';
  bear.innerHTML = '<span style="font-size:20vw;line-height:1;vertical-align:middle">🐻‍❄️</span><span style="background:#d9581c;padding:2vw 9vw 2vw 3vw">Shields Up!</span>';
  bear.style.cssText = 'right:0;top:38%;white-space:nowrap';
  document.body.append(gift, bear);
  let gT = -9, bT = -9, idx = null, sh = 0; const vis0 = E.updateVisuals;
  E.updateVisuals = function (dt, t, dist) {
    const G = XR.game;
    if (t < 0.1) { gT = bT = -9; idx = null; sh = 0; }
    if (idx !== null && G.goalIdx > idx) { gT = t; gift.querySelector('.n').textContent = Math.round(G.prevGoal) + 'm'; }
    idx = G.goalIdx;
    if (t > 12 && G.timers.shield > sh && Math.random() < 0.3) bT = t;
    sh = G.timers.shield;
    // for the bench's reports: the last shield that came by, taken or missed, and by how much (units)
    for (const p of E.pickups) if (p.type === 'shield' && Math.abs(p.d - G.dist) < 1.5 || p.type === 'shield' && !p.alive) {
      if (!p.alive && p.said) continue;
      const by = p.alive ? Math.max(0, Math.abs(G.px - p.x) - p.r - C.PH) : 0; p.by = Math.min(p.by === undefined ? 99 : p.by, by); p.said = !p.alive;
      XR.lastShield = [t, p.alive ? 0 : 1, p.by];
    }
    if (t < 0.1) XR.lastShield = null; XR.playT = t;
    const a = t - gT, k = Math.max(0, (a - 0.6) / 0.35);
    gift.style.display = a < 0.95 ? '' : 'none';
    gift.style.cssText += `;left:50%;top:${21 - 5 * k}%;transform:translateX(-50%) scale(${1 - 0.6 * k})`;
    bear.style.display = t - bT < 1.1 ? '' : 'none';
    return vis0.call(E, dt, t, dist);
  };
  // Moving parts as measured in the App (realdata/sawspeed.py, flamespeed.py): a saw starts near the middle when
  // it comes into view and slides outwards at 0.2 or 0.4 u/s; a burner lights up lying across the road and turns
  // one way at about 1.1 rad/s, so it lies along the road when Santa gets there. START: how far ahead they begin.
  function put(o, d0, mir, sq, dx) {
    let [kind, m, u0, u1] = o;
    if (mir) [u0, u1] = [-u1, -u0];
    const d = d0 + m * K * sq, x0 = U.clamp(u0 * UX + dx, -6.6, 6.6), x1 = U.clamp(u1 * UX + dx, -6.6, 6.6), x = (x0 + x1) / 2, w = x1 - x0;
    const n0 = E.obstacles.length;
    if (kind === 'wall') E.addBarrier(x, d, w);
    else if (kind === 'spikes') unit(x0, x1, d, Math.max(1, Math.round(w / 2.95)), (a, b, dd) => E.addSpikes(a, b, dd));
    else if (kind === 'fence') unit(x0, x1, d, Math.max(1, Math.round(w / 2.1)), (a, b, dd) => {
      const obj = md.hollowFence(b - a); obj.position.set((a + b) / 2, 0, -dd); XR.world.world.add(obj);
      E.obstacles.push({ kind: 'fence', obj, x: (a + b) / 2, d: dd, hw: (b - a) / 2 - 0.08, hd: 0.45, alive: true, colors: [0xffffff, 0x8a929c, 0xffffff] });
    });
    else if (kind === 'ice') {
      const obj = md.iceRock(w); obj.position.set(x, 0, -d); XR.world.world.add(obj);
      E.obstacles.push({ kind: 'ice', obj, x, d, hw: w / 2 * 0.85, hd: 0.7, alive: true, colors: [0x9fd8ff, 0xffffff, 0x5ab0f0] });
    } else if (kind === 'flame') {
      E.addFlamer(U.clamp(x, -5, 5), d, U.rand(4, 4.8), (mir ? 1 : -1) * U.rand(1, 1.25), (mir ? 5 : 175) * Math.PI / 180);
      E.obstacles[E.obstacles.length - 1].START = 43;
    }
    else if (kind === 'saw') {
      E.addSaw(d, -5.6, 5.6, 1, 0);
      const s = E.obstacles[E.obstacles.length - 1], edge = Math.abs(x) > 0.7 * UX;
      s.START = 56; s.x0 = edge ? x : U.rand(-0.03, 0.03) * UX; s.v = edge ? 0 : (x - s.x0) / 1.2;
    }
    else E.addPickup(kind, U.clamp(x, -5.2, 5.2), d);
    for (let i = n0; i < E.obstacles.length; i++) { E.obstacles[i].dmg = C.DMG; if (E.obstacles[i].fireDmg) E.obstacles[i].fireDmg = C.DMG; }
  }
  // Some measured pieces, and some joins, leave no way through (a wall read too wide by a few pixels, two
  // rows too close); people run 14 km in the App, so its own courses always have one. A player who sees
  // everything and moves WAY_V u/s at skating speed must get through, or another piece is drawn.
  const NX = 109, X0 = -C.PX, DX = 2 * C.PX / (NX - 1), WAY_V = 5, STEP = 0.5, BODY = (C.PH || 0.55) + 0.05;
  const HD = { wall: 0.55, spikes: 0.6, fence: 0.45, ice: 0.7 };
  function passes(ok, objs, len, mir, sq, dx) {
    const n = Math.ceil(len / STEP) + 1, blk = [];
    for (const [k, m, a, b] of objs) {
      if (!(k in HD)) continue;
      const u0 = U.clamp((mir ? -b : a) * UX + dx, -6.6, 6.6) - BODY, u1 = U.clamp((mir ? -a : b) * UX + dx, -6.6, 6.6) + BODY, d = m * K * sq;
      for (let q = Math.max(0, Math.floor((d - HD[k] - 0.3) / STEP)); q <= Math.ceil((d + HD[k] + 0.3) / STEP); q++) (blk[q] = blk[q] || []).push([u0, u1]);
    }
    const shl = objs.filter(([k]) => k === 'shield').map(([, m, a, b]) => [Math.round(m * K * sq / STEP), U.clamp((mir ? -b : a) * UX + dx, -6.6, 6.6), U.clamp((mir ? -a : b) * UX + dx, -6.6, 6.6)]);
    let safe = -1;                                       // a shield within reach opens the road for a while
    let now = ok.slice(), acc = 0; const mv = WAY_V * UX * STEP / (C.SPEED * C.RUSH_MUL) / DX;
    for (let q = 0; q < n; q++) {
      acc += mv; const m = Math.floor(acc); acc -= m;
      const nx = new Uint8Array(NX); let any = 0;
      for (let i = 0; i < NX; i++) {
        let v = 0; for (let j = Math.max(0, i - m); j <= Math.min(NX - 1, i + m) && !v; j++) v = now[j];
        if (v) for (const [sq0, a, b] of shl) if (sq0 === q && Math.abs(X0 + i * DX - (a + b) / 2) < 1) safe = q + C.T_SHIELD * C.SPEED * 0.9 / STEP;
        if (v && blk[q] && q > safe) { const x = X0 + i * DX; for (const [a, b] of blk[q]) if (x > a && x < b) { v = 0; break; } }
        nx[i] = v; any |= v;
      }
      if (!any) return null;
      now = nx;
    }
    return now;
  }
  // The measuring took a few batteries and bits of flame for walls (12/24: all 22 'walls', 'fences' and
  // 'ice' narrower than 0.25 half road widths were checked in the pictures); real ones start at 0.40
  for (const p of DATA.pieces) p.objects = p.objects.filter(([k, , a, b]) => !((k === 'wall' || k === 'fence' || k === 'ice') && b - a < 0.25));
  const sp = E.spawner;
  sp.reset = function () {
    this.games = XR.gameNo || (this.games || 0) + 1;      // gameNo: the bench hands the games out
    let a = ((C.CSEED || Math.floor(Math.random() * 1e6)) * 1000 + this.games) >>> 0;
    this.rng = () => { a = (a + 0x6D2B79F5) >>> 0; let t = Math.imul(a ^ (a >>> 15), a | 1); t ^= t + Math.imul(t ^ (t >>> 7), t | 61); return ((t ^ (t >>> 14)) >>> 0) / 4294967296; };
    this.cursor = C.RUNUP + 14; this.archIdx = 0; this.k = 0; this.last = -1; this.names = []; this.ok = new Uint8Array(NX).fill(1); this.redrawn = 0;
    XR.game.timers.shield = C.START_SHIELD;
    FIRST = FIRSTS[this.games % FIRSTS.length];            // several pieces: they take turns
  };
  sp.update = function (dist) {
    while (this.archIdx * 283 + 283 < dist + C.AHEAD) { this.archIdx++; }
    while (this.cursor < dist + C.AHEAD) this.own(() => {
      const L = DATA.pieces, first = this.k === 0 && FIRST; let i, mir, sq, dx, ok = null;
      for (let tries = 0; !ok; tries++) {
        if (first && tries < 20) i = FIRST in DATA.named ? DATA.named[FIRST] : +FIRST;
        else do { i = Math.floor(Math.random() * DATA.n); } while (i === this.last);
        const v = VARY || (first && P.get('vary') !== '0');
        mir = v && Math.random() < 0.5; sq = v ? U.rand(0.92, 1.2) : 1; dx = v ? U.rand(-0.35, 0.35) : 0;
        ok = passes(this.ok, L[i].objects, L[i].len * K * sq, mir, sq, dx);
        if (!ok) { this.redrawn++; if (tries > 60) ok = new Uint8Array(NX).fill(1); }
      }
      this.ok = ok;
      for (const o of L[i].objects) put(o, this.cursor, mir, sq, dx);
      this.cursor += L[i].len * K * sq; this.k++; this.last = i; this.names.push(i);
    });
  };
})(window.XR);
