'use strict';
// Entities: obstacles, pickups, goal arches and the pattern spawner.
(function (XR) {
  const { U, C, models: md, world: W } = XR;
  const E = (XR.ent = { obstacles: [], pickups: [], goals: [] });
  const col = (h) => new THREE.Color(h);
  const FLAME0 = col(0xffd86a), FLAME1 = col(0xe02800), SPARK = col(0xffb347);
  const SMOKE0 = col(0x6a5a50), SMOKE1 = col(0x9aa0aa);

  function place(obj, x, d) { obj.position.set(x, 0, -d); W.world.add(obj); return obj; }

  // ------------------------------------------------------------ obstacles
  E.addBarrier = function (x, d, len) {
    E.obstacles.push({ kind: 'barrier', obj: place(md.barrier(len), x, d), x, d, hw: len / 2 - 0.08, hd: 0.45, dmg: 10, alive: true, colors: [0xd42a35, 0xf3f1ee, 0xffffff] });
  };
  E.addSpikes = function (x0, x1, d) {
    const w = x1 - x0, x = (x0 + x1) / 2;
    E.obstacles.push({ kind: 'spikes', obj: place(md.spikes(w), x, d), x, d, hw: w / 2 - 0.1, hd: 0.6, dmg: 8, alive: true, colors: [0xd8f3ff, 0xffffff, 0x9fd8ff] });
  };
  // Seconds an obstacle with START has been moving at game time t (negative: not yet, by the present speed).
  const since = (o, t) => (o.t0 !== undefined ? t - o.t0 : t - XR.game.time - (o.d - XR.game.dist - o.START) / Math.max(1, XR.game.speed));
  const begin = (o, t) => { if (o.START && o.t0 === undefined && o.d - XR.game.dist <= o.START) o.t0 = t; };
  E.addSaw = function (d, xmin, xmax, period, phase) {
    const cx = (xmin + xmax) / 2;
    const o = {
      kind: 'saw', obj: place(md.saw(xmax - xmin + 1.8), cx, d), x: cx, d, hw: 0.8, hd: 0.3, dmg: 12, alive: true,
      colors: [0xc9d0d8, 0x8a929c, 0xffaa33], cx, amp: (xmax - xmin) / 2, period, phase,
    };
    o.at = function (t) {                              // offset from cx at game time t
      if (!this.START) return Math.sin((t * 2 * Math.PI) / this.period + this.phase) * this.amp;
      let u = this.x0 + this.v * Math.max(0, since(this, t)); const A = this.amp;
      if (u > A) u = 2 * A - u; else if (u < -A) u = -2 * A - u;
      return u;
    };
    o.update = function (dt, t, near) {
      begin(this, t); const off = this.at(t);
      this.x = this.cx + off;
      this.obj.userData.cart.position.x = off;
      this.obj.userData.blade.rotation.z += dt * 15;
      if (near && Math.random() < 0.7) {
        W.fxWorld.emit({ x: this.x + U.rand(-0.3, 0.3), y: 0.08, z: -this.d + U.rand(-0.1, 0.1), vx: U.rand(-3, 3), vy: U.rand(1.5, 4), vz: U.rand(-1, 1),
          life: U.rand(0.2, 0.4), s0: 0.12, s1: 0.03, c0: SPARK, grav: 9 });
      }
    };
    E.obstacles.push(o);
  };
  // Rotating flamethrower: two jets spin around the canister like a sprinkler.
  // L = flame length, omega = turn speed (rad/s, sign = direction), ang = start angle.
  const FLAME_V = 10.5; // average speed of the flame particles
  E.addFlamer = function (x, d, L, omega, ang) {
    const o = { kind: 'flamer', obj: place(md.flamer(), x, d), x, d, hw: 0.42, hd: 0.42, dmg: 10, fireDmg: 7, alive: true,
      colors: [0xc92a1c, 0x3a3f47, 0xffaa33], L, omega, ang, fire: true };
    o.angAt = function (tau) {                         // angle tau seconds from now
      if (!this.START || this.t0 !== undefined) return this.ang + this.omega * tau;
      return this.ang + this.omega * Math.max(0, since(this, XR.game.time + tau));
    };
    o.update = function (dt, t, near) {
      begin(this, t); if (this.START && this.t0 === undefined) near = false; else this.ang += this.omega * dt;
      this.obj.rotation.y = this.ang;
      this.obj.userData.warn.material.opacity = 0.7 + 0.25 * Math.sin(t * 31);
      if (!near) return;
      const ux = Math.cos(this.ang), uz = -Math.sin(this.ang), z = -this.d;
      for (const s of [-1, 1]) {
        for (let i = 0; i < 7; i++) {
          const v = FLAME_V * U.rand(0.9, 1.1);
          W.fxWorld.emit({ x: this.x + s * 0.7 * ux, y: 1.22 + U.rand(-0.05, 0.05), z: z + s * 0.7 * uz,
            vx: s * v * ux + U.rand(-0.5, 0.5), vy: U.rand(-0.4, 1.0), vz: s * v * uz + U.rand(-0.5, 0.5),
            life: (this.L / v) * U.rand(0.9, 1.1), s0: U.rand(0.3, 0.45), s1: U.rand(1.5, 2.1), c0: FLAME0, c1: FLAME1, a: 1, drag: 0.5 });
        }
        if (Math.random() < 0.5) {
          const r = 0.7 + this.L * U.rand(0.7, 1);
          const a = this.ang - (this.omega * (r - 0.7)) / FLAME_V;
          W.fxDebris.emit({ x: this.x + s * r * Math.cos(a), y: U.rand(1.3, 1.7), z: z - s * r * Math.sin(a),
            vx: U.rand(-1, 1), vy: U.rand(1, 2.2), vz: U.rand(-1, 1), life: U.rand(0.5, 0.8),
            s0: 0.5, s1: 1.4, c0: SMOKE0, c1: SMOKE1, a: 0.3, drag: 1 });
        }
      }
    };
    // Does the flame touch the box [pl,pr] x [d0,d1]? Flame drawn earlier lags
    // behind the nozzle, so each sample point uses the angle it was fired at.
    o.flameHits = function (pl, pr, d0, d1) {
      const R1 = 0.7 + this.L, th = 0.3;
      for (const s of [-1, 1]) {
        for (let k = 0; k <= 8; k++) {
          const r = 0.9 + ((R1 - 0.9) * k) / 8;
          const a = this.ang - (this.omega * (r - 0.7)) / FLAME_V;
          const fx = this.x + s * r * Math.cos(a), fd = this.d + s * r * Math.sin(a);
          if (fx > pl - th && fx < pr + th && fd > d0 - th && fd < d1 + th) return true;
        }
      }
      return false;
    };
    E.obstacles.push(o);
  };

  // ------------------------------------------------------------ pickups
  E.addPickup = function (type, x, d) {
    const obj = place(md[type](), x, d);
    const p = { type, obj, x, d, r: type === 'can' ? 0.7 : 0.95, alive: true, phase: Math.random() * 6, baseY: obj.userData.spin.position.y };
    E.pickups.push(p);
    return p;
  };
  E.addGoal = function (d, meters) {
    E.goals.push({ obj: place(md.goalArch(meters), 0, d), d, meters });
  };

  // ------------------------------------------------------------ per-frame visuals
  E.updateVisuals = function (dt, t, dist) {
    let fire = null, fireDist = 1e9;
    for (const o of E.obstacles) {
      if (!o.alive) continue;
      const ahead = o.d - dist;
      const near = ahead > -6 && ahead < 70;
      if (o.update) o.update(dt, t, near);
      if (o.kind === 'flamer' && ahead > -4 && ahead < fireDist) { fire = o; fireDist = ahead; }
      if (o.knock != null) {
        o.knock += dt;
        o.obj.rotation.x = -Math.min(1.35, o.knock * 5);
        o.obj.position.z = -o.d - Math.min(0.8, o.knock * 3);
      }
    }
    if (fire && fireDist < 45) {
      W.fireLight.position.set(fire.x, 1.6, -fire.d);
      W.fireLight.intensity = 22 + Math.random() * 10;
    } else W.fireLight.intensity = 0;

    for (const p of E.pickups) {
      if (!p.alive) continue;
      const s = p.obj.userData.spin;
      s.rotation.y = t * 2.6 + p.phase;
      s.position.y = p.baseY + Math.sin(t * 3 + p.phase) * 0.12;
    }
    for (const g of E.goals) {
      const b = g.obj.userData.bulbs;
      for (let i = 0; i < b.length; i++) b[i].visible = (Math.floor(t * 6) + i) % 3 !== 0;
    }
  };

  // ------------------------------------------------------------ removal
  function dispose(obj) {
    W.world.remove(obj);
    obj.traverse((o) => { if (o.isInstancedMesh) o.dispose(); });
  }
  function disposeGoal(g) {
    W.world.remove(g.obj);
    g.obj.traverse((o) => {
      if (o.userData.own) o.geometry.dispose();
      if (o.isMesh && o.material && o.material.map && o.material.map.isCanvasTexture && o.material.map !== XR.tex.cane) {
        o.material.map.dispose(); o.material.dispose();
      }
    });
  }
  E.removePickup = function (p) { p.alive = false; W.world.remove(p.obj); };
  E.cleanup = function (dist) {
    const lim = dist - C.BEHIND;
    E.obstacles = E.obstacles.filter((o) => { if (o.d < lim) { dispose(o.obj); return false; } return true; });
    E.pickups = E.pickups.filter((p) => { if (!p.alive) return false; if (p.d < lim) { W.world.remove(p.obj); return false; } return true; });
    E.goals = E.goals.filter((g) => { if (g.d < lim - 10) { disposeGoal(g); return false; } return true; });
  };
  E.clearAll = function () {
    for (const o of E.obstacles) dispose(o.obj);
    for (const p of E.pickups) W.world.remove(p.obj);
    for (const g of E.goals) disposeGoal(g);
    E.obstacles = []; E.pickups = []; E.goals = [];
    W.fireLight.intensity = 0;
  };

  // ------------------------------------------------------------ goals
  E.goalAt = function (i) {
    let g = 500;
    for (let k = 1; k <= i; k++) g += 600 + 200 * (k - 1);
    return g; // 500, 1100, 1900, 2900, 4100, 5500, 7100 ...
  };

  // ------------------------------------------------------------ spawner
  const RW = C.RW;
  // obstacles get harder; the speed does not change (a test camera may start further in: C.D_OFF)
  const difficulty = (d) => 1 - Math.exp(-(d + (C.D_OFF || 0)) / 2500);
  const chance = (p) => Math.random() < p;

  // spike strips across the road, leaving one gap of width gw centred on gx
  function gapRow(gx, gw, d) {
    const l = gx - gw / 2, r = gx + gw / 2;
    if (l > -RW + 0.3) E.addSpikes(-RW - 0.4, l, d);
    if (r < RW - 0.3) E.addSpikes(r, RW + 0.4, d);
  }
  // barricade on one side of the gap, spikes on the other
  function mixedRow(gx, gw, d) {
    const l = gx - gw / 2, r = gx + gw / 2, barLeft = chance(0.5);
    if (l > -RW + 0.5) { if (barLeft) E.addBarrier((-RW - 0.2 + l) / 2, d, l + RW + 0.2); else E.addSpikes(-RW - 0.4, l, d); }
    if (r < RW - 0.5) { if (barLeft) E.addSpikes(r, RW + 0.4, d); else E.addBarrier((RW + 0.2 + r) / 2, d, RW + 0.2 - r); }
  }
  // gaps stay where Santa can get to (only matters when a test camera keeps him off the edges)
  const gapLim = (gw) => Math.min(RW - gw / 2 - 0.25, C.PX + 0.2);
  const gapX = (gw) => U.rand(-gapLim(gw), gapLim(gw));
  // a new gap centre between `min` and `max` meters away from `from` (so it is reachable in time)
  function otherGap(from, gw, min, max = 6) {
    for (let i = 0; i < 20; i++) { const g = gapX(gw), dx = Math.abs(g - from); if (dx >= min && dx <= max) return g; }
    return U.clamp(from > 0 ? from - min : from + min, -gapLim(gw), gapLim(gw));
  }

  // Each pattern places obstacles from d0 on and returns how long it is.
  const P = {
    barSide(d0, D) {
      const side = U.sign(), len = U.rand(5, 6.2), d = d0 + 10;
      E.addBarrier(side * (RW - len / 2), d, len);
      if (chance(0.5)) E.addSpikes(side * 0.2 - (side > 0 ? 2.4 : 0), side * 0.2 + (side > 0 ? 0 : 2.4), d + 7); // a short strip behind it
      return 20;
    },
    barCenter(d0, D) {
      const len = U.rand(3.6, 4.8), d = d0 + 10;
      E.addBarrier(0, d, len);
      const s = U.sign();
      E.addBarrier(s * (RW - 1.1), d + 9, 2.2);
      return 22;
    },
    spikeGap(d0, D) {
      const gw = U.lerp(3.0, 2.4, D), gx = gapX(gw), d = d0 + 12;
      gapRow(gx, gw, d);
      return 20;
    },
    spikeDouble(d0, D, sp) {
      const gw = U.lerp(3.0, 2.4, D), s = Math.max(13, sp * 0.85);
      const g1 = gapX(gw), g2 = otherGap(g1, gw, 3);
      gapRow(g1, gw, d0 + 10); gapRow(g2, gw, d0 + 10 + s);
      return 10 + s + 6;
    },
    zigzag(d0, D, sp) {
      const n = 3 + (D > 0.55 ? 1 : 0), gw = U.lerp(3.0, 2.5, D), s = Math.max(12, sp * 0.8);
      let g = gapX(gw);
      for (let i = 0; i < n; i++) {
        if (i % 2) mixedRow(g, gw, d0 + 10 + i * s); else gapRow(g, gw, d0 + 10 + i * s);
        g = otherGap(g, gw, 3.2, 5.5);
      }
      return 10 + (n - 1) * s + 6;
    },
    slalom(d0, D, sp) {
      const n = 3 + (D > 0.5 ? 1 : 0), s = Math.max(13, sp * 0.85);
      let side = U.sign();
      for (let i = 0; i < n; i++) {
        const len = U.rand(5.6, 6.4), d = d0 + 10 + i * s;
        E.addBarrier(side * (RW - len / 2), d, len);
        side = -side;
      }
      return 10 + (n - 1) * s + 8;
    },
    funnel(d0, D, sp) {
      const s = Math.max(13, sp * 0.85), gw = U.lerp(3.2, 2.6, D), d = d0 + 10;
      const lw = RW + 0.2 - gw / 2;
      E.addBarrier(-RW - 0.2 + lw / 2, d, lw); E.addBarrier(RW + 0.2 - lw / 2, d, lw); // only the middle is open
      E.addSpikes(-1.7, 1.7, d + s);                                                   // ...then the middle closes
      return 10 + s + 6;
    },
    saw(d0, D) {
      const d = d0 + 12;
      let lo = -RW + 0.9, hi = RW - 0.9;
      if (D > 0.3) { // block one edge so hugging the side is no longer safe
        const s = U.sign();
        E.addSpikes(s > 0 ? RW - 1.6 : -RW - 0.4, s > 0 ? RW + 0.4 : -RW + 1.6, d);
        if (s > 0) hi = RW - 2.4; else lo = -RW + 2.4;
      }
      E.addSaw(d, lo, hi, U.lerp(3.0, 2.0, D), Math.random() * 6.28);
      return 22;
    },
    sawGap(d0, D) {
      const gw = 4.2, gx = U.rand(-RW + gw / 2 + 0.3, RW - gw / 2 - 0.3), d = d0 + 12;
      gapRow(gx, gw, d);
      E.addSaw(d - 0.9, gx - 1.3, gx + 1.3, U.lerp(2.0, 1.5, D), Math.random() * 6.28);
      return 22;
    },
    sawPair(d0, D, sp) {
      const s = Math.max(14, sp * 0.9), per = U.lerp(2.6, 1.9, D), ph = Math.random() * 6.28;
      E.addSaw(d0 + 10, -RW + 0.9, RW - 0.9, per, ph);
      E.addSaw(d0 + 10 + s, -RW + 0.9, RW - 0.9, per, ph + Math.PI);
      return 10 + s + 8;
    },
    sawBar(d0, D) {
      const side = U.sign(), len = 5.2, d = d0 + 10;
      E.addBarrier(side * (RW - len / 2), d, len);
      const a = -side * 0.9, b = -side * (RW - 0.9);
      E.addSaw(d, Math.min(a, b), Math.max(a, b), U.lerp(2.4, 1.8, D), Math.random() * 6.28);
      return 20;
    },
    flameSide(d0, D) {
      const side = U.sign(), d = d0 + 12, L = 2.6;
      E.addFlamer(side * 2.8, d, L, U.sign() * U.lerp(1.6, 2.4, D), Math.random() * 6.28);
      if (D > 0.35) E.addSpikes(side > 0 ? -RW - 0.4 : RW - 1.3, side > 0 ? -RW + 1.3 : RW + 0.4, d); // squeeze the safe lane
      return 22;
    },
    flameCenter(d0, D) {
      const d = d0 + 12, s = U.sign();
      E.addFlamer(0, d, 2.2, U.sign() * U.lerp(1.6, 2.2, D), Math.random() * 6.28);
      E.addSpikes(s > 0 ? RW - 1.6 : -RW - 0.4, s > 0 ? RW + 0.4 : -RW + 1.6, d); // one outer lane blocked
      return 22;
    },
    flameGauntlet(d0, D, sp) {
      const s = Math.max(14, sp * 0.9), side = U.sign(), w = U.sign() * U.lerp(1.7, 2.3, D);
      E.addFlamer(side * 2.8, d0 + 10, 2.6, w, Math.random() * 6.28);
      E.addFlamer(-side * 2.8, d0 + 10 + s, 2.6, -w, Math.random() * 6.28);
      return 10 + s + 8;
    },
    barSpike(d0, D, sp) {
      const s = Math.max(14, sp * 0.85), side = U.sign(), len = U.rand(5.4, 6.0);
      if (side > 0) E.addSpikes(-0.6, RW + 0.4, d0 + 10); else E.addSpikes(-RW - 0.4, 0.6, d0 + 10);
      E.addBarrier(-side * (RW - len / 2), d0 + 10 + s, len);
      if (D > 0.45) E.addSaw(d0 + 10 + s * 2, -RW + 0.9, RW - 0.9, U.lerp(2.6, 2.0, D), Math.random() * 6.28);
      return 10 + s * (D > 0.45 ? 2 : 1) + 6;
    },
    mixed(d0, D, sp) {
      const s = Math.max(13, sp * 0.85), gw = U.lerp(3.1, 2.5, D);
      const g1 = gapX(gw), g2 = otherGap(g1, gw, 2.5);
      mixedRow(g1, gw, d0 + 10);
      mixedRow(g2, gw, d0 + 10 + s);
      return 10 + s + 6;
    },
  };
  const weights = (D) => [
    ['barSide', D < 0.5 ? 2.4 : 1.2], ['barCenter', D < 0.5 ? 1.6 : 0.8], ['spikeGap', 2.4],
    ['spikeDouble', D > 0.08 ? 2.2 : 0], ['slalom', D > 0.05 ? 2.2 : 0], ['saw', D > 0.06 ? 2.2 : 0],
    ['flameSide', D > 0.08 ? 2.2 : 0], ['mixed', D > 0.15 ? 2 : 0], ['zigzag', D > 0.18 ? 2.2 : 0],
    ['barSpike', D > 0.2 ? 2 : 0], ['flameCenter', D > 0.25 ? 1.8 : 0], ['funnel', D > 0.3 ? 1.8 : 0],
    ['sawPair', D > 0.3 ? 1.8 : 0], ['sawBar', D > 0.3 ? 1.6 : 0], ['sawGap', D > 0.4 ? 1.6 : 0],
    ['flameGauntlet', D > 0.4 ? 1.6 : 0],
  ];

  // Batteries and skates only come now and then, but always as a group of C.CLUSTER:
  // a straight line, a diagonal or a wave, on a stretch with no obstacles.
  function cluster(type, d0) {
    const n = C.CLUSTER, s = 3.6, d = d0 + 8, lim = 3.2;
    const shape = U.weighted([['line', 1], ['diag', 1.3], ['wave', 1.3]]);
    let xAt;
    if (shape === 'line') {
      const x = U.rand(-lim, lim); xAt = () => x;
    } else if (shape === 'diag') {
      const a = U.sign() * U.rand(1.6, lim), b = -a * U.rand(0.4, 1); xAt = (t) => U.lerp(a, b, t);
    } else {
      const amp = U.rand(1.4, 2.2), c = U.rand(-lim + amp, lim - amp), ph = Math.random() * 6.28;
      xAt = (t) => c + amp * Math.sin(ph + t * Math.PI * 1.3);
    }
    for (let i = 0; i < n; i++) {
      const p = E.addPickup(type, U.clamp(xAt(i / (n - 1)), -lim, lim), d + i * s);
      p.phase = i * 0.55; // the group bobs like a wave
    }
    return 8 + (n - 1) * s + 6;
  }

  function seeded(a) {                       // mulberry32
    return () => {
      a = (a + 0x6D2B79F5) >>> 0;
      let t = Math.imul(a ^ (a >>> 15), a | 1);
      t ^= t + Math.imul(t ^ (t >>> 7), t | 61);
      return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
    };
  }
  E.spawner = {
    reset() {
      // C.CSEED (a test setting): the same courses in the same order on every page with that seed,
      // whatever the player does (the spawner draws its own numbers; effects keep Math.random)
      this.rng = C.CSEED ? seeded((C.CSEED * 1000 + (this.games = (this.games || 0) + 1)) >>> 0) : null;
      this.cursor = 45; this.last = ''; this.archIdx = 0;
      this.own(() => { this.nextCans = U.rand(140, 200); this.nextSkates = U.rand(330, 430); this.nextPower = U.rand(240, 320); });
    },
    own(fn) {
      if (!this.rng) return fn();
      const r0 = Math.random;
      Math.random = this.rng;
      try { return fn(); } finally { Math.random = r0; }
    },
    update(dist) {
      while (E.goalAt(this.archIdx) < dist + C.AHEAD) { const m = E.goalAt(this.archIdx); E.addGoal(m, m); this.archIdx++; }
      while (this.cursor < dist + C.AHEAD) this.spawnOne();
    },
    spawnOne() { this.own(() => this.spawnOne0()); },
    spawnOne0() {
      // C.SP_MUL < 1 packs a pattern's rows closer (as if slower); C.LEAD m of the empty run-in
      // before each pattern are dropped (test settings: both default to the game's own)
      const D = difficulty(this.cursor), sp = C.SPEED * (C.SP_MUL || 1), lead = C.LEAD || 0;
      let len;
      if (this.cursor >= this.nextCans) {
        len = cluster('can', this.cursor);
        this.nextCans = this.cursor + U.rand(240, 340);
        this.nextSkates = Math.max(this.nextSkates, this.cursor + 120); // never two groups back to back
      } else if (this.cursor >= this.nextSkates) {
        len = cluster('skate', this.cursor);
        this.nextSkates = this.cursor + U.rand(480, 680);
        this.nextCans = Math.max(this.nextCans, this.cursor + 120);
      } else {
        let name = U.weighted(weights(D));
        if (name === this.last) name = U.weighted(weights(D));
        this.last = name;
        len = P[name](this.cursor - lead, D, sp) - lead;
      }
      const gap = (U.lerp(22, 11, D) + sp * 0.4 + U.rand(0, 5)) * (C.GAP_MUL || 1);
      const g0 = this.cursor + len;
      if (g0 > this.nextPower) {
        E.addPickup(chance(0.5) ? 'magnet' : 'shield', U.rand(-3, 3), g0 + gap * 0.7);
        this.nextPower = g0 + U.rand(260, 420);
      }
      this.cursor = g0 + gap;
    },
  };
})(window.XR);
