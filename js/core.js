'use strict';
// Core: namespace, helpers, constants, storage and synthesized audio.
window.XR = window.XR || {};
(function (XR) {
  const U = XR.U = {
    rand: (a, b) => a + Math.random() * (b - a),
    randi: (a, b) => Math.floor(a + Math.random() * (b - a + 1)),
    pick: (arr) => arr[Math.floor(Math.random() * arr.length)],
    clamp: (v, a, b) => (v < a ? a : v > b ? b : v),
    lerp: (a, b, t) => a + (b - a) * t,
    damp: (a, b, k, dt) => a + (b - a) * (1 - Math.exp(-k * dt)),
    sign: () => (Math.random() < 0.5 ? -1 : 1),
    weighted(list) {
      let tot = 0;
      for (const [, w] of list) tot += w;
      let r = Math.random() * tot;
      for (const [it, w] of list) { r -= w; if (r <= 0) return it; }
      return list[list.length - 1][0];
    },
    fmt: (n) => Math.floor(n).toLocaleString('en-US'),
  };

  // World units are meters. Forward is -Z. Track distance "d" grows forward.
  XR.C = {
    RW: 5,            // road half width
    PX: 4.3,          // how far Santa may move from the center
    PH: 0.5,          // Santa collision half width
    PD: 0.4,          // Santa collision half depth
    AHEAD: 175,       // spawn content this far ahead
    BEHIND: 14,       // remove content this far behind
    ENERGY_MAX: 50,   // the battery is also Santa's health
    DRAIN_M: 16,      // running uses 1 battery every N meters
    CAN_VALUE: 5,     // battery gained per battery pickup
    SPEED: 18,        // running speed in m/s, the same for the whole run
    RUSH_MUL: 1.4,    // speed multiplier while skate-rushing
    CLUSTER: 6,       // batteries / skates come in groups of this many
    SKATE_NEED: 6,    // skates to fill the rush gauge (one full group)
    T_MAGNET: 8, T_SHIELD: 6, T_RUSH: 5,
  };

  XR.store = {
    get(k, d) {
      try { const v = localStorage.getItem('xmasrunner.' + k); return v == null ? d : JSON.parse(v); }
      catch (e) { return d; }
    },
    set(k, v) { try { localStorage.setItem('xmasrunner.' + k, JSON.stringify(v)); } catch (e) { /* ignore */ } },
  };

  // ---------------------------------------------------------------- audio
  const NOTE = {
    A2: 110, C3: 130.81, D3: 146.83, F2: 87.31, G2: 98, G3: 196,
    C5: 523.25, D5: 587.33, E5: 659.25, F5: 698.46, G5: 783.99,
  };
  // "Jingle Bells" chorus (public domain, 1857): [note, beats]
  const MEL = [
    ['E5', 1], ['E5', 1], ['E5', 2], ['E5', 1], ['E5', 1], ['E5', 2],
    ['E5', 1], ['G5', 1], ['C5', 1.5], ['D5', 0.5], ['E5', 4],
    ['F5', 1], ['F5', 1], ['F5', 1.5], ['F5', 0.5], ['F5', 1], ['E5', 1], ['E5', 1], ['E5', 0.5], ['E5', 0.5],
    ['E5', 1], ['D5', 1], ['D5', 1], ['E5', 1], ['D5', 2], ['G5', 2],
    ['E5', 1], ['E5', 1], ['E5', 2], ['E5', 1], ['E5', 1], ['E5', 2],
    ['E5', 1], ['G5', 1], ['C5', 1.5], ['D5', 0.5], ['E5', 4],
    ['F5', 1], ['F5', 1], ['F5', 1], ['F5', 1], ['F5', 1], ['E5', 1], ['E5', 1], ['E5', 0.5], ['E5', 0.5],
    ['G5', 1], ['G5', 1], ['F5', 1], ['D5', 1], ['C5', 4],
  ];
  const CHORDS = ['C', 'C', 'C', 'C', 'F', 'C', 'D', 'G', 'C', 'C', 'C', 'C', 'F', 'C', 'G', 'C'];
  const BASS = { C: ['C3', 'G2'], F: ['F2', 'C3'], G: ['G2', 'D3'], D: ['D3', 'A2'] };
  const LOOP_BEATS = 64;
  const EVENTS = [];
  {
    let b = 0;
    for (const [n, len] of MEL) { EVENTS.push({ b, f: NOTE[n], dur: len, k: 'mel' }); b += len; }
    CHORDS.forEach((c, bar) => {
      for (let i = 0; i < 4; i++) EVENTS.push({ b: bar * 4 + i, f: NOTE[BASS[c][i % 2]], dur: 0.9, k: 'bass' });
    });
    for (let i = 0; i < LOOP_BEATS * 2; i++) EVENTS.push({ b: i / 2, k: i % 2 ? 'bell2' : 'bell' });
    EVENTS.sort((a, b2) => a.b - b2.b);
  }

  const A = XR.audio = {
    ctx: null, master: null, sfx: null, mus: null, noiseBuf: null,
    muted: XR.store.get('muted', false),
    playing: false, timer: 0, beat0: 0, cursor: 0, bpm: 168,

    init() {
      if (this.ctx) { if (this.ctx.state === 'suspended') this.ctx.resume(); return; }
      const AC = window.AudioContext || window.webkitAudioContext;
      if (!AC) return;
      const c = this.ctx = new AC();
      this.master = c.createGain(); this.master.gain.value = this.muted ? 0 : 0.8; this.master.connect(c.destination);
      this.sfx = c.createGain(); this.sfx.gain.value = 0.9; this.sfx.connect(this.master);
      this.mus = c.createGain(); this.mus.gain.value = 0.32; this.mus.connect(this.master);
      const len = c.sampleRate;
      const buf = c.createBuffer(1, len, c.sampleRate);
      const d = buf.getChannelData(0);
      for (let i = 0; i < len; i++) d[i] = Math.random() * 2 - 1;
      this.noiseBuf = buf;
    },
    setMuted(m) {
      this.muted = m; XR.store.set('muted', m);
      if (this.master) this.master.gain.setTargetAtTime(m ? 0 : 0.8, this.ctx.currentTime, 0.05);
    },
    tone(f, dur, o = {}) {
      const c = this.ctx; if (!c) return;
      const t = c.currentTime + Math.max(0, o.when || 0);
      const osc = c.createOscillator(), g = c.createGain();
      const vol = o.vol || 0.2, att = o.attack || 0.005;
      osc.type = o.type || 'square';
      osc.frequency.setValueAtTime(f, t);
      if (o.slide) osc.frequency.exponentialRampToValueAtTime(Math.max(20, o.slide), t + dur);
      g.gain.setValueAtTime(0.0001, t);
      g.gain.exponentialRampToValueAtTime(vol, t + att);
      g.gain.exponentialRampToValueAtTime(0.0001, t + dur);
      osc.connect(g); g.connect(o.out || this.sfx);
      osc.start(t); osc.stop(t + dur + 0.03);
    },
    noise(dur, o = {}) {
      const c = this.ctx; if (!c) return;
      const t = c.currentTime + Math.max(0, o.when || 0);
      const s = c.createBufferSource(); s.buffer = this.noiseBuf; s.loop = true;
      const f = c.createBiquadFilter(); f.type = o.type || 'lowpass';
      f.frequency.setValueAtTime(o.freq || 1000, t); f.Q.value = o.q || 1;
      if (o.sweep) f.frequency.exponentialRampToValueAtTime(o.sweep, t + dur);
      const g = c.createGain();
      g.gain.setValueAtTime(o.vol || 0.3, t);
      g.gain.exponentialRampToValueAtTime(0.0001, t + dur);
      s.connect(f); f.connect(g); g.connect(o.out || this.sfx);
      s.start(t, Math.random() * 0.5); s.stop(t + dur + 0.03);
    },

    can(combo) {
      const f = 988 * Math.pow(2, Math.min(combo, 14) / 12);
      this.tone(f, 0.07, { type: 'square', vol: 0.06 });
      this.tone(f * 1.5, 0.1, { type: 'sine', vol: 0.08, when: 0.035 });
    },
    skate() { [1319, 1760, 2093].forEach((f, i) => this.tone(f, 0.12, { type: 'triangle', vol: 0.12, when: i * 0.05 })); },
    power() { [523, 659, 784, 1047, 1319].forEach((f, i) => this.tone(f, 0.16, { type: 'square', vol: 0.06, when: i * 0.06 })); },
    hit() {
      this.noise(0.3, { vol: 0.5, freq: 900, sweep: 200 });
      this.tone(160, 0.25, { type: 'sine', vol: 0.5, slide: 50 });
    },
    smash() {
      this.noise(0.25, { vol: 0.35, type: 'highpass', freq: 1500 });
      this.tone(300, 0.15, { type: 'square', vol: 0.07, slide: 80 });
    },
    rush() {
      this.noise(0.8, { vol: 0.35, type: 'bandpass', freq: 400, sweep: 4000, q: 2 });
      [784, 988, 1175, 1568].forEach((f, i) => this.tone(f, 0.2, { type: 'sawtooth', vol: 0.045, when: i * 0.07 }));
    },
    goal() {
      [784, 988, 1175, 1568, 1175, 1568].forEach((f, i) =>
        this.tone(f, i === 5 ? 0.5 : 0.14, { type: 'square', vol: 0.07, when: i * 0.09 }));
      for (let i = 0; i < 6; i++) this.tone(2637 + Math.random() * 400, 0.25, { type: 'sine', vol: 0.045, when: i * 0.05 });
    },
    warn() {
      this.tone(440, 0.12, { type: 'square', vol: 0.05 });
      this.tone(330, 0.16, { type: 'square', vol: 0.05, when: 0.13 });
    },
    over() { [523, 440, 349, 262].forEach((f, i) => this.tone(f, 0.32, { type: 'triangle', vol: 0.15, when: i * 0.18 })); },
    click() { this.tone(660, 0.05, { type: 'square', vol: 0.05 }); },

    startMusic() {
      if (!this.ctx || this.playing) return;
      this.playing = true;
      this.beat0 = this.ctx.currentTime + 0.12;
      this.cursor = 0;
      this.schedule();
      this.timer = setInterval(() => this.schedule(), 50);
    },
    stopMusic() { this.playing = false; clearInterval(this.timer); },
    schedule() {
      if (!this.playing) return;
      const c = this.ctx, spb = 60 / this.bpm, until = c.currentTime + 0.3;
      while (this.beat0 + this.cursor * spb < until) {
        const loopBeat = this.cursor % LOOP_BEATS, loopStart = this.cursor - loopBeat;
        for (const ev of EVENTS) {
          if (ev.b < loopBeat || ev.b >= loopBeat + 0.5) continue;
          const when = this.beat0 + (loopStart + ev.b) * spb - c.currentTime;
          if (ev.k === 'mel') {
            this.tone(ev.f, ev.dur * spb * 0.92, { type: 'square', vol: 0.055, when, out: this.mus });
            this.tone(ev.f * 2, ev.dur * spb * 0.5, { type: 'sine', vol: 0.03, when, out: this.mus });
          } else if (ev.k === 'bass') {
            this.tone(ev.f, ev.dur * spb, { type: 'triangle', vol: 0.16, when, out: this.mus });
          } else {
            this.noise(0.05, { vol: ev.k === 'bell' ? 0.05 : 0.025, type: 'highpass', freq: 7000, when, out: this.mus });
          }
        }
        this.cursor += 0.5;
      }
    },
  };
})(window.XR);
