'use strict';
// Game: state, input, collisions, power-ups, camera, HUD and menus.
(function (XR) {
  const { U, C, world: W, ent: E, audio: A, models: md, store } = XR;
  const $ = (id) => document.getElementById(id);

  W.init();
  if (XR.skin) XR.skin.afterInit(W);       // test variants only (?skin=...)
  const cam = W.camera;
  const santa = md.santa();
  W.scene.add(santa);
  W.santa = santa;
  const SU = santa.userData;
  const bubble = md.shieldBubble(); bubble.visible = false; santa.add(bubble);
  const magRing = new THREE.Mesh(new THREE.RingGeometry(1.1, 1.45, 40).rotateX(-Math.PI / 2), new THREE.MeshBasicMaterial({
    color: 0xff5a6e, transparent: true, opacity: 0.5, depthWrite: false, blending: THREE.AdditiveBlending,
  }));
  magRing.position.y = 0.05; magRing.visible = false; santa.add(magRing);

  const COL = {
    gold: new THREE.Color(0xffd65a), blue: new THREE.Color(0x5fb8ff), cyan: new THREE.Color(0x8fe9ff),
    white: new THREE.Color(0xffffff), red: new THREE.Color(0xff4a4a), green: new THREE.Color(0x3ddc6b),
  };
  const CONFETTI = [0xd7263d, 0x3ddc6b, 0xffd23f, 0xffffff, 0x3c8bff].map((c) => new THREE.Color(c));

  const G = (XR.game = {
    state: 'menu', dist: 0, prevDist: 0, speed: 0, px: 0, prevPx: 0, vx: 0, time: 0,
    energy: C.ENERGY_MAX, gifts: 0, cans: 0, skates: 0,
    timers: { magnet: 0, shield: 0, rush: 0 }, stumble: 0, lastHitT: -9,
    combo: 0, lastCan: -9, goalIdx: 0, prevGoal: 0, nextGoal: E.goalAt(0), lowWarned: false,
    runPhase: 0, overT: 0, overReason: '', dragDX: 0,
  });

  // ------------------------------------------------------------ input
  const keys = {};
  addEventListener('keydown', (e) => {
    const k = e.key, kl = k.toLowerCase();
    if (['arrowleft', 'arrowright', 'arrowup', 'arrowdown', ' '].includes(kl)) e.preventDefault();
    keys[kl] = true;
    if (e.repeat) return;
    if (k === 'Enter') {
      if (G.state === 'menu' || G.state === 'over') startRun();
      else if (G.state === 'paused') resume();
    } else if (k === ' ') {
      if (G.state === 'menu') startRun();
    } else if (kl === 'p' || k === 'Escape') togglePause();
    else if (kl === 'm') toggleMute();
    else if (kl === 'r' && G.state === 'paused') startRun();
  });
  addEventListener('keyup', (e) => { keys[e.key.toLowerCase()] = false; });
  addEventListener('blur', () => { for (const k in keys) keys[k] = false; if (G.state === 'playing') pause(); });
  document.addEventListener('visibilitychange', () => { if (document.hidden && G.state === 'playing') pause(); });

  // Hold the left mouse button (or a finger) and drag: Santa moves exactly as
  // far across the screen as the pointer does.
  const cvs = W.renderer.domElement;
  let drag = null;
  cvs.addEventListener('pointerdown', (e) => {
    if (G.state !== 'playing' || (e.pointerType === 'mouse' && e.button !== 0)) return;
    drag = { x: e.clientX }; G.dragDX = 0;
    try { cvs.setPointerCapture(e.pointerId); } catch (err) { /* pointer already gone */ }
  });
  cvs.addEventListener('pointermove', (e) => {
    if (!drag) return;
    G.dragDX += e.clientX - drag.x; drag.x = e.clientX;
  });
  const endDrag = () => { drag = null; G.dragDX = 0; };
  cvs.addEventListener('pointerup', endDrag);
  cvs.addEventListener('pointercancel', endDrag);

  const btn = (id, fn) => $(id).addEventListener('click', (e) => { e.currentTarget.blur(); A.init(); A.click(); fn(); });
  btn('startBtn', startRun);
  btn('againBtn', startRun);
  btn('restartBtn', startRun);
  btn('resumeBtn', resume);
  btn('homeBtn', showMenu);
  btn('overHomeBtn', showMenu);
  btn('pauseBtn', togglePause);
  btn('muteBtn', toggleMute);

  // ------------------------------------------------------------ HUD helpers
  const H = {
    hud: $('hud'), energy: $('energy'), eFill: document.querySelector('#energy .bar i'), eText: document.querySelector('#energy .bar span'),
    meters: document.querySelector('#meters strong'), goal: $('goal'), goalFg: document.querySelector('#goal .fg'),
    goalLabel: document.querySelector('#goal .label b'), gifts: document.querySelector('#goal .count'),
    powers: $('powers'), gauge: $('gauge'), gaugeFill: document.querySelector('#gauge .tube i'),
    banner: $('banner'), big: $('bigText'),
    flash: $('flash'), mute: $('muteBtn'),
  };
  const last = {};
  function set(key, val, fn) { if (last[key] !== val) { last[key] = val; fn(val); } }
  function banner(icon, text, cls = '') {
    const el = document.createElement('div');
    el.className = 'ribbon ' + cls;
    el.innerHTML = `<b>${icon}</b><span></span>`;
    el.lastChild.textContent = text;
    H.banner.appendChild(el);
    while (H.banner.children.length > 3) H.banner.firstChild.remove();
    setTimeout(() => el.remove(), 2300);
  }
  // "+5" / "-10" popping up above Santa
  function floatText(txt, cls) {
    _pa.set(G.px, 2.8, 0).project(cam);
    const el = document.createElement('div');
    el.className = 'float ' + cls; el.textContent = txt;
    el.style.left = ((_pa.x + 1) / 2) * innerWidth + 'px';
    el.style.top = ((1 - _pa.y) / 2) * innerHeight + 'px';
    document.body.appendChild(el);
    setTimeout(() => el.remove(), 900);
  }
  function bigText(t) {
    H.big.textContent = t;
    H.big.classList.remove('show'); void H.big.offsetWidth; H.big.classList.add('show');
  }
  function flash() {
    H.flash.style.transition = 'none'; H.flash.style.opacity = '1';
    requestAnimationFrame(() => requestAnimationFrame(() => { H.flash.style.transition = 'opacity .55s'; H.flash.style.opacity = '0'; }));
  }
  const POWER_UI = { magnet: ['🧲', 'magnet', C.T_MAGNET], shield: ['🛡️', 'shield', C.T_SHIELD], rush: ['⛸️', 'skate', C.T_RUSH] };
  const powerEls = {};
  function updatePowers() {
    for (const k in POWER_UI) {
      const t = G.timers[k];
      if (t > 0) {
        let el = powerEls[k];
        if (!el) {
          el = powerEls[k] = document.createElement('div');
          el.className = 'pw ' + POWER_UI[k][1];
          el.innerHTML = `<b>${POWER_UI[k][0]}</b><span></span><i></i>`;
          H.powers.appendChild(el);
        }
        el.children[1].textContent = Math.ceil(t) + 's';
        el.children[2].style.width = (t / POWER_UI[k][2]) * 100 + '%';
      } else if (powerEls[k]) { powerEls[k].remove(); delete powerEls[k]; }
    }
  }
  const _pa = new THREE.Vector3(), _pb = new THREE.Vector3();
  // screen pixels per meter of sideways movement at Santa's depth
  function pxPerMeter() {
    _pa.set(-1, 1, 0).project(cam); _pb.set(1, 1, 0).project(cam);
    return Math.max(1, ((_pb.x - _pa.x) / 4) * innerWidth);
  }
  function updateHUD() {
    const e = Math.ceil(G.energy);
    set('e', e, (v) => { H.eText.textContent = `${v}/${C.ENERGY_MAX}`; H.eFill.style.width = (v / C.ENERGY_MAX) * 100 + '%'; H.energy.classList.toggle('low', v <= 10); });
    set('m', Math.floor(G.dist), (v) => { H.meters.textContent = U.fmt(v); });
    const p = U.clamp((G.dist - G.prevGoal) / (G.nextGoal - G.prevGoal), 0, 1);
    set('g', Math.round(p * 200), (v) => { H.goalFg.style.strokeDashoffset = 276.5 * (1 - v / 200); });
    set('gl', G.nextGoal, (v) => { H.goalLabel.textContent = U.fmt(v) + 'm'; });
    set('gc', G.gifts, (v) => { H.gifts.textContent = '×' + v; });
    // the gauge fills with skates; while rushing it shows the time left
    const rushing = G.timers.rush > 0;
    const fill = rushing ? G.timers.rush / C.T_RUSH : G.skates / C.SKATE_NEED;
    set('sk', Math.round(fill * 100), (v) => { H.gaugeFill.style.height = v + '%'; });
    set('ready', rushing, (v) => H.gauge.classList.toggle('ready', v));
    updatePowers();
  }

  // ------------------------------------------------------------ particles
  function sparkle(x, y, d, c0, c1, n = 10, spd = 3) {
    for (let i = 0; i < n; i++) {
      const a = Math.random() * Math.PI * 2, b = Math.random() * Math.PI;
      W.fxWorld.emit({ x, y, z: -d, vx: Math.cos(a) * Math.sin(b) * spd, vy: Math.cos(b) * spd + 1, vz: Math.sin(a) * Math.sin(b) * spd,
        life: U.rand(0.3, 0.55), s0: U.rand(0.25, 0.4), s1: 0.04, c0, c1, drag: 2 });
    }
  }
  function debris(o, n = 26, x = o.x, spread = Math.min(o.hw, 2)) {
    const cs = o.colors.map((c) => new THREE.Color(c));
    for (let i = 0; i < n; i++) {
      W.fxDebris.emit({ x: x + U.rand(-spread, spread), y: U.rand(0.2, 1), z: -o.d + U.rand(-0.4, 0.4),
        vx: U.rand(-4, 4), vy: U.rand(3, 8), vz: U.rand(-5, 1), life: U.rand(0.7, 1.2), s0: U.rand(0.14, 0.3), s1: 0.08,
        c0: U.pick(cs), grav: 16, drag: 0.6 });
    }
  }
  function confetti() {
    for (let i = 0; i < 140; i++) {
      W.fxConfetti.emit({ x: G.px + U.rand(-1, 1), y: U.rand(2.5, 4), z: U.rand(-6, -2), vx: U.rand(-7, 7), vy: U.rand(3, 9), vz: U.rand(-4, 4),
        life: U.rand(1.4, 2.3), s0: U.rand(0.12, 0.2), s1: 0.1, c0: U.pick(CONFETTI), grav: 7, drag: 1.2 });
    }
  }

  // ------------------------------------------------------------ gameplay
  function startRun() {
    A.init(); A.stopMusic(); A.startMusic();
    E.clearAll();
    W.reset(G.dist);
    Object.assign(G, {
      state: 'playing', dist: 0, prevDist: 0, speed: C.SPEED, px: 0, prevPx: 0, vx: 0, time: 0, dragDX: 0,
      energy: C.ENERGY_MAX, gifts: 0, cans: 0, skates: 0, stumble: 0, lastHitT: -9,
      // where the battery went (test bench reports): run out, filled, lost because full, hurt, how often, seconds skating
      acct: { drain: 0, gain: 0, waste: 0, hurt: 0, nhurt: 0, rush: 0, t: 0, took: [], hits: [] },
      combo: 0, lastCan: -9, goalIdx: 0, prevGoal: 0, nextGoal: E.goalAt(0), lowWarned: false, overT: 0,
    });
    G.timers = { magnet: 0, shield: 0, rush: 0 };
    E.spawner.reset();
    santa.rotation.set(0, 0, 0); santa.position.set(0, 0, 0); santa.visible = true;
    for (const id of ['menu', 'over', 'pause']) $(id).classList.add('hidden');
    H.hud.classList.remove('hidden');
    bigText('GO!');
  }
  function pause() {
    if (G.state !== 'playing') return;
    G.state = 'paused'; A.stopMusic();
    $('pause').classList.remove('hidden');
  }
  function resume() {
    if (G.state !== 'paused') return;
    $('pause').classList.add('hidden');
    G.state = 'playing'; A.init(); A.startMusic();
  }
  function togglePause() { if (G.state === 'playing') pause(); else if (G.state === 'paused') resume(); }
  function toggleMute() {
    A.setMuted(!A.muted);
    H.mute.textContent = A.muted ? '🔇' : '🔊';
  }
  function showMenu() {
    A.stopMusic();
    E.clearAll();
    G.state = 'menu';
    for (const id of ['over', 'pause']) $(id).classList.add('hidden');
    $('menu').classList.remove('hidden');
    H.hud.classList.add('hidden');
    santa.rotation.set(0, 0, 0); santa.position.y = 0; santa.visible = true;
    G.timers = { magnet: 0, shield: 0, rush: 0 };
    renderBest();
  }
  function renderBest() {
    const best = store.get('best', 0);
    const txt = best > 0 ? `最佳紀錄：${U.fmt(best)} m・禮物 ×${store.get('bestGifts', 0)}` : '';
    $('bestMenu').textContent = txt; $('bestOver').textContent = txt;
  }
  function gameOver(reason) {
    G.state = 'dying'; G.overT = 0; G.overReason = reason;
    G.timers = { magnet: 0, shield: 0, rush: 0 };
    A.stopMusic(); A.over();
  }
  function showOver() {
    G.state = 'over';
    const dist = Math.floor(G.dist), best = store.get('best', 0);
    const isBest = dist > best;
    if (isBest) { store.set('best', dist); store.set('bestGifts', G.gifts); }
    $('overTitle').textContent = G.overReason === 'energy' ? '電池沒電了…' : '聖誕老人撞倒了…';
    $('newBest').classList.toggle('hidden', !isBest);
    $('stDist').textContent = U.fmt(dist) + ' m';
    $('stGifts').textContent = '×' + G.gifts;
    $('stCans').textContent = '×' + G.cans;
    renderBest();
    $('over').classList.remove('hidden');
    H.hud.classList.add('hidden');
  }

  // starts by itself as soon as the skate gauge is full
  function startRush() {
    G.skates = 0; G.timers.rush = C.T_RUSH;
    A.rush(); banner('⛸️', '溜冰加速！小心障礙', 'blue');
  }

  function hurt(o, dmg, atX) {
    if (G.acct) { G.acct.hurt += Math.min(dmg, Math.max(0, G.energy)); G.acct.nhurt++;
      // every obstacle on its own: units run, kind, battery before, after (0 at least), really lost, the obstacle's damage, batteries of the last 2 s, his x
      const b = Math.max(0, G.energy), n2 = G.acct.took.filter((c) => G.time - c[3] <= 2).length;
      G.acct.hits.push([Math.round(G.dist), o.kind, +b.toFixed(1), +Math.max(0, b - dmg).toFixed(1), +Math.min(dmg, b).toFixed(1), dmg, n2, +G.px.toFixed(2)]); }
    G.energy -= dmg; G.lastHitT = G.time; G.stumble = 1; G.combo = 0;
    flash(); A.hit(); floatText('-' + dmg, 'minus');
    debris(o, 18, atX, 0.6);
    if (o.kind === 'barrier' && o.knock == null) o.knock = 0;
  }
  function smash(o) {
    o.alive = false; o.obj.visible = false;
    debris(o, o.kind === 'spikes' ? 34 : 40, o.kind === 'spikes' ? G.px : o.x, o.kind === 'spikes' ? 1.6 : Math.min(o.hw, 2.2));
    A.smash();
  }
  function collide() {
    const z0 = G.prevDist - C.PD, z1 = G.dist + C.PD;
    const pl = Math.min(G.prevPx, G.px) - C.PH, pr = Math.max(G.prevPx, G.px) + C.PH;
    const invuln = G.timers.shield > 0; // only the shield protects; skating does not
    for (const o of E.obstacles) {
      if (!o.alive || o.hit) continue;
      const reach = o.kind === 'flamer' ? 1.1 + o.L : o.hd; // spinning flames reach ahead and behind too
      if (o.d + reach < z0 || o.d - reach > z1) continue;
      const body = !(o.d + o.hd < z0 || o.d - o.hd > z1) && !(pr < o.x - o.hw || pl > o.x + o.hw);
      if (body) {
        if (invuln) { smash(o); continue; }
        hurt(o, o.dmg, G.px); o.hit = true;
        continue;
      }
      if (o.kind === 'flamer' && !invuln && !o.burned && o.flameHits(pl, pr, z0, z1)) { o.burned = true; hurt(o, o.fireDmg, G.px); }
    }
  }
  function collect(dt) {
    const magnet = G.timers.magnet > 0 || G.timers.rush > 0;
    const k = 1 - Math.exp(-dt * 9);
    for (const p of E.pickups) {
      if (!p.alive) continue;
      if (magnet && p.type === 'can' && !p.pull) {
        const ahead = p.d - G.dist;
        if (ahead < 16 && ahead > -2 && Math.abs(p.x - G.px) < 9) p.pull = true;
      }
      if (p.pull) {
        p.x += (G.px - p.x) * k; p.d += (G.dist + 0.2 - p.d) * k;
        p.obj.position.set(p.x, 0, -p.d);
      }
      if (p.d + p.r < G.prevDist - C.PD || p.d - p.r > G.dist + C.PD) continue;
      if (p.x + p.r < Math.min(G.prevPx, G.px) - C.PH || p.x - p.r > Math.max(G.prevPx, G.px) + C.PH) continue;
      pick(p);
    }
  }
  function pick(p) {
    E.removePickup(p);
    switch (p.type) {
      case 'can':
        if (G.acct) { const got = Math.min(C.CAN_VALUE, C.ENERGY_MAX - G.energy); G.acct.gain += got; G.acct.waste += C.CAN_VALUE - got; G.acct.took.push([Math.round(p.d), Math.round(G.energy), +p.x.toFixed(2), +G.time.toFixed(2)]); }
        G.energy = Math.min(C.ENERGY_MAX, G.energy + C.CAN_VALUE); G.cans++;
        floatText('+' + C.CAN_VALUE, 'plus');
        G.combo = G.time - G.lastCan < 0.7 ? G.combo + 1 : 0; G.lastCan = G.time;
        A.can(G.combo); sparkle(p.x, 0.9, p.d, COL.gold, COL.blue, 9);
        break;
      case 'skate':
        G.skates = Math.min(C.SKATE_NEED, G.skates + 1); A.skate(); sparkle(p.x, 0.9, p.d, COL.white, COL.cyan, 16, 4);
        break;
      case 'magnet':
        G.timers.magnet = C.T_MAGNET; A.power(); sparkle(p.x, 1, p.d, COL.white, COL.red, 22, 5);
        banner('🧲', '磁鐵！自動吸電池', 'red');
        break;
      case 'shield':
        G.timers.shield = C.T_SHIELD; A.power(); sparkle(p.x, 1, p.d, COL.white, COL.gold, 22, 5);
        banner('🛡️', '護盾啟動！');
        break;
    }
  }
  function checkGoal() {
    if (G.dist < G.nextGoal) return;
    const reached = G.nextGoal;
    G.gifts++; G.goalIdx++; G.prevGoal = reached; G.nextGoal = E.goalAt(G.goalIdx);
    G.energy = Math.min(C.ENERGY_MAX, G.energy + (C.GIFT_E === undefined ? 15 : C.GIFT_E));
    A.goal(); confetti();
    bigText(`🎁 ${U.fmt(reached)} m 達成！`);
    banner('🎁', '獲得禮物！電池 +15', 'green');
    H.goal.classList.remove('pop'); void H.goal.offsetWidth; H.goal.classList.add('pop');
  }

  function update(dt) {
    G.time += dt;
    // steering
    const left = keys.arrowleft || keys.a, right = keys.arrowright || keys.d;
    const lat = 10 + Math.max(0, G.speed - 17) * 0.25;
    G.prevPx = G.px;
    if (left || right) {
      G.vx = U.damp(G.vx, ((right ? 1 : 0) - (left ? 1 : 0)) * lat, 16, dt);
      G.px += G.vx * dt;
      G.dragDX = 0;
    } else if (drag) {
      G.px = U.clamp(G.px + G.dragDX / pxPerMeter(), -C.PX, C.PX);
      G.dragDX = 0;
      G.vx = U.damp(G.vx, (G.px - G.prevPx) / dt, 18, dt);
    } else {
      G.vx = U.damp(G.vx, 0, 16, dt);
      G.px += G.vx * dt;
    }
    if (G.px > C.PX) { G.px = C.PX; G.vx = Math.min(0, G.vx); }
    if (G.px < -C.PX) { G.px = -C.PX; G.vx = Math.max(0, G.vx); }

    // forward motion
    const rush = G.timers.rush > 0;
    G.speed = U.damp(G.speed, C.SPEED * (rush ? C.RUSH_MUL : 1), rush ? 3 : 2, dt); // hits do not slow Santa down
    if (C.DASH) { if (G.dist < C.DASH) G.speed = C.DASH_V; else if (G.prevDist < C.DASH) { G.speed = C.SPEED; G.dist = C.DASH; } }   // test bench: the App's opening dash
    G.prevDist = G.dist;
    G.dist += G.speed * dt;
    const e0 = G.energy;
    if (C.DRAIN_S) { if (!C.DASH || G.dist > C.DASH) G.energy -= C.DRAIN_S * dt; }
    else if (!rush) G.energy -= (G.dist - G.prevDist) / C.DRAIN_M;
    if (G.acct) { G.acct.drain += e0 - G.energy; if (e0 !== G.energy) { G.acct.t += dt; if (rush) G.acct.rush += dt; } }

    E.spawner.update(G.dist);
    E.updateVisuals(dt, G.time, G.dist);
    collide();
    collect(dt);
    checkGoal();
    for (const k in G.timers) if (G.timers[k] > 0) G.timers[k] = Math.max(0, G.timers[k] - dt);
    if (G.skates >= C.SKATE_NEED && G.timers.rush <= 0) startRush();
    E.cleanup(G.dist);

    if (G.energy <= 10 && !G.lowWarned) { G.lowWarned = true; A.warn(); banner('⚡', '電量不足！快吃電池', 'red'); }
    if (G.energy > 16) G.lowWarned = false;
    if (C.IMMORTAL && G.energy <= 0) G.energy = C.ENERGY_MAX;   // a test setting: one long run, hits still counted
    if (C.CAP && G.dist >= C.CAP) { gameOver('cap'); return; }   // test setting: far enough
    if (G.energy <= 0) { G.energy = 0; gameOver(G.time - G.lastHitT < 0.3 ? 'hit' : 'energy'); }
  }

  function animateSanta(dt) {
    const rush = G.timers.rush > 0 && G.state === 'playing';
    const moving = G.state === 'playing' || G.state === 'menu';
    if (moving) G.runPhase += dt * (rush ? 6.5 : 3.2 + G.speed * 0.32);
    const ph = G.runPhase, s = Math.sin(ph);
    G.stumble = Math.max(0, G.stumble - dt * 2.5);
    santa.position.x = G.px;
    if (G.state === 'dying') {
      G.overT += dt;
      const k = Math.min(1, G.overT * 2.2);
      santa.rotation.x = U.lerp(0, -1.45, k * k);
      santa.position.y = Math.sin(k * Math.PI) * 0.4;
      return;
    }
    if (!rush) {
      SU.legs[0].hip.rotation.x = s * 0.95; SU.legs[1].hip.rotation.x = -s * 0.95;
      for (const l of SU.legs) { l.hip.rotation.z = 0; l.blade.visible = false; }
      SU.arms[0].rotation.x = -s * 0.9; SU.arms[1].rotation.x = s * 0.9;
      SU.arms[0].rotation.z = -0.18; SU.arms[1].rotation.z = 0.18;
      SU.body.position.y = Math.abs(s) * 0.1;
      SU.torso.rotation.x = -0.12 - G.stumble * 0.5;
    } else {
      const g = Math.sin(ph * 0.5);
      SU.legs.forEach((l, i) => {
        const sd = i ? 1 : -1, push = Math.max(0, sd * g);
        l.hip.rotation.x = 0.1 + sd * g * 0.25;
        l.hip.rotation.z = sd * (0.12 + push * 0.45);
        l.blade.visible = true;
      });
      SU.arms[0].rotation.x = 0.6 + g * 0.5; SU.arms[1].rotation.x = 0.6 - g * 0.5;
      SU.arms[0].rotation.z = -0.6; SU.arms[1].rotation.z = 0.6;
      SU.body.position.y = 0.05 + Math.abs(g) * 0.05;
      SU.torso.rotation.x = -0.38;
    }
    santa.rotation.z = U.damp(santa.rotation.z, U.clamp(-G.vx * 0.035, -0.35, 0.35), 10, dt);
    santa.rotation.y = U.damp(santa.rotation.y, U.clamp(-G.vx * 0.025, -0.3, 0.3), 10, dt);
    santa.rotation.x = 0;
  }

  function effects(dt) {
    const sh = G.timers.shield;
    bubble.visible = sh > 0 && (sh > 1.5 || Math.floor(G.time * 10) % 2 === 0);
    bubble.material.uniforms.time.value = G.time;
    magRing.visible = G.timers.magnet > 0;
    magRing.rotation.y += dt * 3;
    magRing.material.opacity = 0.35 + Math.sin(G.time * 8) * 0.15;
    if (G.timers.rush > 0 && G.state === 'playing') {
      for (const sd of [-1, 1]) {
        W.fxWorld.emit({ x: G.px + sd * 0.26 + U.rand(-0.05, 0.05), y: 0.06, z: -G.dist + 0.2, vx: U.rand(-0.5, 0.5), vy: U.rand(0, 0.6), vz: 0,
          life: U.rand(0.35, 0.6), s0: 0.35, s1: 0.05, c0: COL.white, c1: COL.cyan, a: 0.9 });
      }
    }
    if (sh > 0 && Math.random() < 0.5) {
      const a = Math.random() * Math.PI * 2;
      W.fxPlayer.emit({ x: G.px + Math.cos(a) * 1.2, y: U.rand(0.3, 2.4), z: Math.sin(a) * 1.2, vy: U.rand(0.5, 1.5),
        life: 0.6, s0: 0.2, s1: 0.02, c0: COL.white, c1: COL.gold });
    }
  }

  // Fixed high camera centred on the road: no following, shaking, rolling or zooming.
  const CAM = Object.assign({ y: 12, z: 9, lookZ: -8 }, XR.skin && XR.skin.cam);
  const FOVK = (XR.skin && XR.skin.fovMul) || 1;
  // or (?close=, see skins.js) where Santa's feet, the vanishing point and the road's edges
  // should be in the picture: the camera is worked out from them for the window's shape
  const FIT = XR.skin && XR.skin.camFit;
  let fitKey = '';
  function fitCamera(fov, aspect) {
    const t = Math.tan(THREE.MathUtils.degToRad(fov) / 2);
    const al = Math.atan(2 * (0.5 - FIT.vp) * t);                   // how steeply it looks down
    const th = Math.atan(2 * (FIT.feet - 0.5) * t);                 // Santa's feet below the middle
    const be = Math.min(al + th, THREE.MathUtils.degToRad(80));     // camera -> feet, below level
    const depth = C.RW / (FIT.road * t * aspect), D = depth / Math.cos(be - al);
    CAM.y = D * Math.sin(be); CAM.z = D * Math.cos(be); CAM.lookZ = CAM.z - CAM.y / Math.tan(al);
    // a narrow lens sits far back: the fog moves back with it (the game's own camera is ~15 m away)
    const sc = W.scene;
    if (!fog0) {
      fog0 = { near: sc.fog.near, far: sc.fog.far, u: [] };
      sc.traverse((o) => { const u = o.material && o.material.uniforms; if (u && u.fogNear) fog0.u.push([u, u.fogNear.value, u.fogFar.value]); });
    }
    const sh = Math.max(0, D - 15);
    sc.fog.near = fog0.near + sh; sc.fog.far = fog0.far + sh;
    for (const [u, n, f] of fog0.u) { u.fogNear.value = n + sh; u.fogFar.value = f + sh; }
  }
  let fog0 = null;
  function updateCamera() {
    const fov = W.baseFov * FOVK;
    if (FIT) { const k = fov + ':' + cam.aspect; if (k !== fitKey) { fitKey = k; fitCamera(fov, cam.aspect); } }
    cam.position.set(0, CAM.y, CAM.z);
    cam.lookAt(0, 0, CAM.lookZ);
    if (cam.fov !== fov) { cam.fov = fov; cam.updateProjectionMatrix(); W.updateParticleScale(); }
  }

  // ------------------------------------------------------------ main loop
  let lastT = performance.now();
  function frame(now) {
    requestAnimationFrame(frame);
    const dt = Math.max(0, Math.min(0.05, (now - lastT) / 1000));   // max: a test clock may start below lastT
    lastT = now;
    if (G.state === 'playing') update(dt);
    else if (G.state === 'menu') {
      G.time += dt; G.speed = U.damp(G.speed, 9, 2, dt);
      G.prevDist = G.dist; G.dist += G.speed * dt;
      G.px = U.damp(G.px, 0, 3, dt); G.vx = 0;
    } else if (G.state === 'dying') {
      G.time += dt; G.speed = U.damp(G.speed, 0, 3.5, dt);
      G.prevDist = G.dist; G.dist += G.speed * dt;
      E.updateVisuals(dt, G.time, G.dist);
      if (G.overT > 1.3) showOver();
    } else if (G.state === 'over') {
      G.time += dt;
      E.updateVisuals(dt, G.time, G.dist);
    }
    if (G.state !== 'paused') {
      animateSanta(dt);
      effects(dt);
      W.update(dt, G.dist, G.speed, G.px, G.time);
      updateCamera();
      W.fx2d.update(dt, G.timers.rush > 0 && G.state === 'playing' ? 1 : 0);
    }
    updateHUD();
    W.renderer.render(W.scene, cam);
  }

  // Draw every model once behind the loading screen so their shaders are
  // compiled up front instead of stuttering the first time one appears.
  (function warmup() {
    const tmp = [md.barrier(3), md.spikes(2), md.saw(4), md.flamer(), md.can(), md.skate(), md.magnet(), md.shield(), md.goalArch(500)];
    tmp.forEach((o, i) => { o.position.set(-6 + (i % 5) * 3, 0, -12 - Math.floor(i / 5) * 4); W.scene.add(o); });
    bubble.visible = magRing.visible = true;
    updateCamera();
    W.renderer.render(W.scene, cam);
    bubble.visible = magRing.visible = false;
    for (const o of tmp) {
      W.scene.remove(o);
      o.traverse((m) => { if (m.isInstancedMesh) m.dispose(); if (m.userData.own) m.geometry.dispose(); });
    }
    for (const m of [tmp[8].userData.banner, tmp[8].children.find((c) => c.material && c.material.map && c !== tmp[8].userData.banner && c.material.map.isCanvasTexture && c.material.map !== XR.tex.cane)]) {
      if (m) { m.material.map.dispose(); m.material.dispose(); }
    }
  })();

  H.mute.textContent = A.muted ? '🔇' : '🔊';
  renderBest();
  $('loading').classList.add('hidden');
  requestAnimationFrame(frame);
})(window.XR);
