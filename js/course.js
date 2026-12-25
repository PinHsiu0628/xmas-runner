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
  set({ ENERGY_MAX: 90, DRAIN_M: 66, DRAIN_S: 0, CAN_VALUE: 5, RUSH_MUL: 1.5, T_RUSH: 5, SKATE_NEED: 14, PX: 5.4, DMG: 36, RUNUP: 230, T_SHIELD: 4.8, CAP: 0, GIFT_E: 0 });
  // the App's games begin with a dash (to 800 m) and a shield (to ~890 m): here RUNUP units of empty
  // road under the shield, in which the AI finds Santa and calibrates. The score counts from there.
  set({ START_SHIELD: C.RUNUP / C.SPEED });
  // &open=1: the App's beginning as measured on 8 games (12/24): 0-800 m in 2.2 s (366 m/s) with the player still taking over, then at
  // once 23 m/s; the opening shield lasts to 889 m; metres are the App's. &appdrain=1 (on with open): the battery loses 1.9 a second,
  // skating or not (2 long recordings, 1.8-2.0 at every distance), from the end of the dash on. The bench had 0.39: five times too kind.
  const OPEN = P.get('open') === '1', K1 = 26 / 23;
  if (OPEN) { set({ DASH: 800 * K1, DASH_V: 366 * K1 }); C.RUNUP = 800 * K1; C.START_SHIELD = 800 / 366 + 89 / 23; }
  // &hudoff=12: the App's counter runs ~12 m ahead of the road map's metres (a wall mapped at 890 is touched when the counter says 902:
  // 6 of 6 games, realdata/hudoffset.py), and the shield ends when the COUNTER says 890. Without this the bench's shield still covers
  // the first wall, one obstacle fewer than in the App. Only the dash and the shield move, the road stays the planned one. Off = 0.
  const HUDOFF = +(P.get('hudoff') || 0);
  if (OPEN && HUDOFF) { set({ DASH: (800 - HUDOFF) * K1, DASH_V: 366 * K1 * (800 - HUDOFF) / 800 }); C.START_SHIELD = 800 / 366 + 90.5 / 23; }
  if (P.get('appdrain') === '1' || (OPEN && P.get('appdrain') !== '0')) set({ DRAIN_S: 1.9 });
  const VARY = +(P.get('vary') || 0), FIRSTS = (P.get('piece') || '').split('_');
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
    if (t > 12 && G.timers.shield > sh && E.spawner.fx() < 0.3) bT = t;
    sh = G.timers.shield;
    // for the bench's reports: the last shield that came by, taken or missed, and by how much (units)
    for (const p of E.pickups) if (p.type === 'shield' && Math.abs(p.d - G.dist) < 1.5 || p.type === 'shield' && !p.alive) {
      if (!p.alive && p.said) continue;
      const by = p.alive ? Math.max(0, Math.abs(G.px - p.x) - p.r - C.PH) : 0; p.by = Math.min(p.by === undefined ? 99 : p.by, by); p.said = !p.alive;
      XR.lastShield = [t, p.alive ? 0 : 1, p.by];
    }
    if (t < 0.1) XR.missed = [];
    for (const p of E.pickups) if (p.type === 'can' && p.alive && !p.gone && p.d < G.dist - 1.2) { p.gone = true; XR.missed.push([Math.round(p.d), +p.x.toFixed(2), +G.px.toFixed(2)]); }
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
  // What to build comes ready from the plan (js/courseplan.js). How it looks draws from its own numbers, one set
  // per object, so neither the page's history nor the player changes a course or what is on the road ahead.
  const looks = (seed, fn) => { const r0 = Math.random; Math.random = XRPlan.rng(seed); try { return fn(); } finally { Math.random = r0; } };
  function put(o) {
    const n0 = E.obstacles.length, last = () => E.obstacles[E.obstacles.length - 1];
    if (o.k === 'wall') E.addBarrier(o.x, o.d, o.w);
    else if (o.k === 'spikes') E.addSpikes(o.a, o.b, o.d);
    else if (o.k === 'fence') {
      const w = o.b - o.a, x = (o.a + o.b) / 2, obj = md.hollowFence(w); obj.position.set(x, 0, -o.d); XR.world.world.add(obj);
      E.obstacles.push({ kind: 'fence', obj, x, d: o.d, hw: w / 2 - 0.08, hd: 0.45, alive: true, colors: [0xffffff, 0x8a929c, 0xffffff] });
    } else if (o.k === 'ice') {
      const obj = md.iceRock(o.w); obj.position.set(o.x, 0, -o.d); XR.world.world.add(obj);
      E.obstacles.push({ kind: 'ice', obj, x: o.x, d: o.d, hw: o.w / 2 * 0.85, hd: 0.7, alive: true, colors: [0x9fd8ff, 0xffffff, 0x5ab0f0] });
    } else if (o.k === 'flame') { E.addFlamer(o.x, o.d, o.L, o.om, o.ang); last().START = o.START; }
    else if (o.k === 'saw') { E.addSaw(o.d, -5.6, 5.6, 1, 0); const s = last(); s.START = o.START; s.x0 = o.x0; s.v = o.v; }
    else E.addPickup(o.k, o.x, o.d).phase = o.ph;
    for (let i = n0; i < E.obstacles.length; i++) { E.obstacles[i].dmg = C.DMG; if (E.obstacles[i].fireDmg) E.obstacles[i].fireDmg = C.DMG; }
  }
  // what really stands there after building, read back from the game
  const f3 = (v) => (v === undefined ? '' : (+v).toFixed(3));
  const built = (obs, pks) => XRPlan.hash(obs.map((o) => [o.kind, ...[o.kind === 'saw' ? o.x0 : o.x, o.d, o.hw, o.hd, o.v, o.L, o.omega, o.ang, o.START].map(f3)].join()).join(';') + '#' + pks.map((p) => [p.type, f3(p.x), f3(p.d), f3(p.r), f3(p.phase)].join()).join(';'));
  const sp = E.spawner, MAN = P.get('manifest'), pool = (P.get('pool') || '').split('_').filter(Boolean).map(Number);
  function planFor(game) {                                // &manifest=NAME: made beforehand by realdata/manifest.js
    if (MAN) { const q = new XMLHttpRequest(); q.open('GET', `bot/realdata/manifests/${MAN}/${game}.json`, false); q.send(); if (q.status === 200) return JSON.parse(q.responseText); throw new Error('no manifest for game ' + game); }
    const c = {}; for (const k of ['PX', 'PH', 'SPEED', 'RUSH_MUL', 'T_SHIELD', 'RUNUP']) c[k] = C[k];
    c.LEN = Math.max(11000, (C.CAP || 0) + 400);
    return XRPlan.plan(DATA, { seed: C.CSEED || Math.floor(Math.random() * 1e6), game, vary: P.get('vary') === null ? undefined : VARY, first: FIRSTS, pool, open: OPEN, C: c });
  }
  sp.reset = function () {
    this.games = XR.gameNo || (this.games || 0) + 1;      // gameNo: the bench hands the games out
    this.plan = planFor(this.games); this.next = 0; this.rng = null; this.archIdx = 0; this.names = []; this.built = [];
    this.fx = XRPlan.rng(XRPlan.seedOf('cover', this.games));
    XR.game.timers.shield = C.START_SHIELD;
  };
  sp.update = function (dist) {
    const L = this.plan.pieces;
    while (this.next < L.length && L[this.next].d0 < dist + C.AHEAD) {
      const p = L[this.next++], n0 = E.obstacles.length, p0 = E.pickups.length;
      p.objs.forEach((o, j) => looks(XRPlan.seedOf('look', this.plan.seed, this.games, p.k, j), () => put(o)));
      this.names.push(p.id); this.built.push(built(E.obstacles.slice(n0), E.pickups.slice(p0)).slice(0, 8));
    }
  };
})(window.XR);
