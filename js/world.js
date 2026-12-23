'use strict';
// World: renderer, scene, lights, road, scenery recycling, falling snow and particles.
(function (XR) {
  const { U, C, models: md, tex, mat, M } = XR;
  const W = (XR.world = {});
  const FOG = 0xa9b6ca;

  // ------------------------------------------------------------ particles
  class FX {
    constructor(max, additive, hard) {
      this.max = max; this.next = 0;
      const g = new THREE.BufferGeometry();
      this.pos = new Float32Array(max * 3); this.col = new Float32Array(max * 3);
      this.alpha = new Float32Array(max); this.size = new Float32Array(max);
      this.vel = new Float32Array(max * 3); this.life = new Float32Array(max); this.maxLife = new Float32Array(max);
      this.s0 = new Float32Array(max); this.s1 = new Float32Array(max);
      this.c0 = new Float32Array(max * 3); this.c1 = new Float32Array(max * 3);
      this.grav = new Float32Array(max); this.drag = new Float32Array(max); this.a0 = new Float32Array(max);
      g.setAttribute('position', new THREE.BufferAttribute(this.pos, 3).setUsage(THREE.DynamicDrawUsage));
      g.setAttribute('pcolor', new THREE.BufferAttribute(this.col, 3).setUsage(THREE.DynamicDrawUsage));
      g.setAttribute('palpha', new THREE.BufferAttribute(this.alpha, 1).setUsage(THREE.DynamicDrawUsage));
      g.setAttribute('psize', new THREE.BufferAttribute(this.size, 1).setUsage(THREE.DynamicDrawUsage));
      this.mat = new THREE.ShaderMaterial({
        uniforms: { scale: { value: 600 }, fogNear: { value: 40 }, fogFar: { value: 150 }, hard: { value: hard ? 1 : 0 } },
        vertexShader: `attribute vec3 pcolor; attribute float palpha; attribute float psize;
          uniform float scale; uniform float fogNear; uniform float fogFar; varying vec3 vC; varying float vA;
          void main(){ vec4 mv = modelViewMatrix * vec4(position, 1.0); gl_Position = projectionMatrix * mv;
            gl_PointSize = psize * scale / max(0.1, -mv.z);
            vC = pcolor; vA = palpha * (1.0 - smoothstep(fogNear, fogFar, -mv.z)); }`,
        fragmentShader: `uniform float hard; varying vec3 vC; varying float vA;
          void main(){ float r = length(gl_PointCoord - 0.5); if (r > 0.5) discard;
            float a = mix(smoothstep(0.5, 0.0, r), smoothstep(0.5, 0.38, r), hard);
            gl_FragColor = vec4(vC, vA * a); }`,
        transparent: true, depthWrite: false,
        blending: additive ? THREE.AdditiveBlending : THREE.NormalBlending,
      });
      this.points = new THREE.Points(g, this.mat);
      this.points.frustumCulled = false;
      this.geo = g;
    }
    // p: {x,y,z, vx,vy,vz, life, s0, s1, c0, c1, a, grav, drag}
    emit(p) {
      const i = this.next; this.next = (this.next + 1) % this.max;
      const i3 = i * 3;
      this.pos[i3] = p.x; this.pos[i3 + 1] = p.y; this.pos[i3 + 2] = p.z;
      this.vel[i3] = p.vx || 0; this.vel[i3 + 1] = p.vy || 0; this.vel[i3 + 2] = p.vz || 0;
      this.life[i] = this.maxLife[i] = p.life || 0.6;
      this.s0[i] = p.s0 == null ? 0.3 : p.s0; this.s1[i] = p.s1 == null ? this.s0[i] : p.s1;
      const c0 = p.c0, c1 = p.c1 || p.c0;
      this.c0[i3] = c0.r; this.c0[i3 + 1] = c0.g; this.c0[i3 + 2] = c0.b;
      this.c1[i3] = c1.r; this.c1[i3 + 1] = c1.g; this.c1[i3 + 2] = c1.b;
      this.a0[i] = p.a == null ? 1 : p.a; this.grav[i] = p.grav || 0; this.drag[i] = p.drag || 0;
    }
    update(dt) {
      const { pos, vel, life, maxLife, col, c0, c1, alpha, size, s0, s1, grav, drag, a0 } = this;
      for (let i = 0; i < this.max; i++) {
        if (life[i] <= 0) { if (alpha[i] !== 0) alpha[i] = 0; continue; }
        life[i] -= dt;
        const t = 1 - Math.max(0, life[i]) / maxLife[i], i3 = i * 3;
        vel[i3 + 1] -= grav[i] * dt;
        const k = 1 - Math.min(1, drag[i] * dt);
        vel[i3] *= k; vel[i3 + 1] *= k; vel[i3 + 2] *= k;
        pos[i3] += vel[i3] * dt; pos[i3 + 1] += vel[i3 + 1] * dt; pos[i3 + 2] += vel[i3 + 2] * dt;
        col[i3] = c0[i3] + (c1[i3] - c0[i3]) * t;
        col[i3 + 1] = c0[i3 + 1] + (c1[i3 + 1] - c0[i3 + 1]) * t;
        col[i3 + 2] = c0[i3 + 2] + (c1[i3 + 2] - c0[i3 + 2]) * t;
        size[i] = s0[i] + (s1[i] - s0[i]) * t;
        alpha[i] = life[i] > 0 ? a0[i] * (t < 0.15 ? t / 0.15 : 1 - (t - 0.15) / 0.85) : 0;
      }
      const a = this.geo.attributes;
      a.position.needsUpdate = a.pcolor.needsUpdate = a.palpha.needsUpdate = a.psize.needsUpdate = true;
    }
    clear() { this.life.fill(0); this.alpha.fill(0); this.geo.attributes.palpha.needsUpdate = true; }
  }
  W.FX = FX;

  // ------------------------------------------------------------ setup
  W.init = function () {
    const renderer = (W.renderer = new THREE.WebGLRenderer({ antialias: true, powerPreference: 'high-performance' }));
    renderer.setPixelRatio(Math.min(window.devicePixelRatio || 1, 2));
    renderer.setSize(innerWidth, innerHeight);
    renderer.shadowMap.enabled = true;
    renderer.shadowMap.type = THREE.PCFSoftShadowMap;
    renderer.toneMapping = THREE.ACESFilmicToneMapping;
    renderer.toneMappingExposure = 1.05;
    document.getElementById('stage').appendChild(renderer.domElement);
    const aniso = renderer.capabilities.getMaxAnisotropy();
    for (const t of [tex.road, tex.snow]) t.anisotropy = aniso;

    const scene = (W.scene = new THREE.Scene());
    scene.background = new THREE.Color(FOG);
    scene.fog = new THREE.Fog(FOG, 38, 150);
    const camera = (W.camera = new THREE.PerspectiveCamera(55, innerWidth / innerHeight, 0.1, 320));
    camera.position.set(0, 9, 10);

    scene.add(new THREE.HemisphereLight(0xe6eeff, 0x75819a, 1.75));
    const sun = (W.sun = new THREE.DirectionalLight(0xfff1dd, 2.1));
    sun.castShadow = true;
    sun.shadow.mapSize.set(2048, 2048);
    Object.assign(sun.shadow.camera, { left: -18, right: 18, top: 26, bottom: -26, near: 0.5, far: 90 });
    sun.shadow.bias = -0.0004; sun.shadow.normalBias = 0.03;
    scene.add(sun, sun.target);

    const world = (W.world = new THREE.Group());
    scene.add(world);

    // road + ground are fixed to the camera rig; their textures scroll. C.ROAD_PAD > 1 (a test
    // setting) widens the picture of the road so its snowy edges lie outside where Santa can run
    tex.road.repeat.set(1, 13);
    const road = (W.road = new THREE.Mesh(new THREE.PlaneGeometry(C.RW * 2 * (C.ROAD_PAD || 1), 260).rotateX(-Math.PI / 2),
      new THREE.MeshStandardMaterial({ map: tex.road, roughness: 0.92 })));
    road.position.set(0, 0, -90); road.receiveShadow = true; scene.add(road);
    tex.snow.repeat.set(400 / 16, 260 / 16);
    const ground = (W.ground = new THREE.Mesh(new THREE.PlaneGeometry(400, 260).rotateX(-Math.PI / 2),
      new THREE.MeshStandardMaterial({ map: tex.snow, roughness: 1 })));
    ground.position.set(0, -0.03, -90); ground.receiveShadow = true; scene.add(ground);

    // trees (instanced, recycled)
    W.treeSpan = 300;
    const NT = 320;
    W.trees = new THREE.InstancedMesh(md.treeGeometry(), mat.vcol, NT);
    W.trees.castShadow = true; W.trees.receiveShadow = false; W.trees.frustumCulled = false;
    W.treeData = [];
    for (let i = 0; i < NT; i++) { const t = { d: U.rand(-20, W.treeSpan - 20) }; W.treeData.push(t); placeTree(i, t); }
    world.add(W.trees);

    // snow berms along the road edges
    W.bermSpan = 288;
    const NB = 240;
    W.berms = new THREE.InstancedMesh(md.bermGeometry, mat.snow, NB);
    W.berms.receiveShadow = true; W.berms.frustumCulled = false;
    W.bermData = [];
    for (let i = 0; i < NB; i++) {
      const b = { d: (i >> 1) * 2.4 - 20 + Math.random(), side: i % 2 ? 1 : -1 };
      W.bermData.push(b); placeBerm(i, b);
    }
    world.add(W.berms);

    // roadside decorations
    W.decorSpan = 330;
    const types = [['snowman', 3], ['gifts', 3], ['lamp', 3.2], ['cane', 2], ['sign', 1.4], ['fence', 2], ['xmasTree', 1.6], ['cabin', 1]];
    W.decor = [];
    let d = -10;
    while (d < W.decorSpan - 10) {
      const type = U.weighted(types);
      const obj = XR.bake(md[type]());
      const item = { obj, type, d };
      placeDecor(item);
      world.add(obj); W.decor.push(item);
      d += U.rand(5, 11);
    }
    W.decorSpan = d + 10;

    // falling snow (camera space)
    const NS = 1800;
    const sp = new Float32Array(NS * 3);
    for (let i = 0; i < NS; i++) { sp[i * 3] = U.rand(-32, 32); sp[i * 3 + 1] = U.rand(0, 20); sp[i * 3 + 2] = U.rand(-70, 14); }
    const sg = new THREE.BufferGeometry();
    sg.setAttribute('position', new THREE.BufferAttribute(sp, 3).setUsage(THREE.DynamicDrawUsage));
    W.snow = new THREE.Points(sg, new THREE.PointsMaterial({
      size: 0.17, map: tex.glow, transparent: true, depthWrite: false, opacity: 0.95, color: 0xffffff, fog: true,
    }));
    W.snow.frustumCulled = false;
    scene.add(W.snow);

    // particle layers: world space (scrolls with the road) and player space
    W.fxWorld = new FX(2500, true); world.add(W.fxWorld.points);
    W.fxDebris = new FX(1200, false, true); world.add(W.fxDebris.points);
    W.fxPlayer = new FX(900, true); scene.add(W.fxPlayer.points);
    W.fxConfetti = new FX(600, false, true); scene.add(W.fxConfetti.points);

    // one warm light reused by the nearest firing flamethrower
    W.fireLight = new THREE.PointLight(0xff7a2a, 0, 9, 1.6);
    world.add(W.fireLight);

    W.fx2d.init();
    W.resize();
    window.addEventListener('resize', W.resize);
  };

  function placeTree(i, t) {
    const side = Math.random() < 0.5 ? -1 : 1;
    t.x = side * (11 + Math.pow(Math.random(), 1.3) * 42);
    const s = U.rand(0.9, 1.6) * (1 + Math.abs(t.x) / 40);
    W.trees.setMatrixAt(i, M(t.x, 0, -t.d, 0, Math.random() * 6.28, 0, s, s * U.rand(0.9, 1.25), s));
    const k = U.rand(0.85, 1.08);
    W.trees.setColorAt(i, new THREE.Color(k, k, k * U.rand(1, 1.06)));
  }
  function placeBerm(i, b) {
    const x = b.side * (C.RW + 0.35 + Math.random() * 0.35);
    W.berms.setMatrixAt(i, M(x, -0.03, -b.d, 0, Math.random() * 3, 0, U.rand(0.45, 0.8), U.rand(0.12, 0.26), U.rand(0.8, 1.3)));
  }
  function placeDecor(item) {
    const side = Math.random() < 0.5 ? -1 : 1;
    const o = item.obj;
    let x;
    switch (item.type) {
      case 'cabin': x = side * U.rand(13, 19); o.rotation.y = -side * 0.6; break;
      case 'xmasTree': x = side * U.rand(8, 11.5); break;
      case 'fence': x = side * U.rand(7, 8.5); o.rotation.y = Math.PI / 2; break;
      case 'lamp': x = side * 6.6; o.rotation.y = side < 0 ? Math.PI : 0; break;
      case 'sign': x = side * U.rand(7, 8.5); o.rotation.y = -side * 0.35; break;
      default: x = side * U.rand(6.8, 9.5); o.rotation.y = -side * U.rand(0.5, 1.1);
    }
    o.position.set(x, 0, -item.d);
  }

  W.reset = function (dist) {
    // shift every recycled scenery piece so the next run starts at d = 0
    for (let i = 0; i < W.treeData.length; i++) { W.treeData[i].d -= dist; placeTree(i, W.treeData[i]); }
    for (let i = 0; i < W.bermData.length; i++) { W.bermData[i].d -= dist; placeBerm(i, W.bermData[i]); }
    for (const it of W.decor) { it.d -= dist; placeDecor(it); }
    W.trees.instanceMatrix.needsUpdate = true; W.trees.instanceColor.needsUpdate = true;
    W.berms.instanceMatrix.needsUpdate = true;
    W.fxWorld.clear(); W.fxDebris.clear(); W.fxPlayer.clear(); W.fxConfetti.clear();
  };

  W.update = function (dt, dist, speed, px, time) {
    W.world.position.z = dist;
    tex.road.offset.y = (dist / 20) % 1;
    tex.snow.offset.y = (dist / 16) % 1;
    const behind = dist - C.BEHIND - 6;
    let tu = false, bu = false;
    for (let i = 0; i < W.treeData.length; i++) {
      const t = W.treeData[i];
      if (t.d < behind) { t.d += W.treeSpan; placeTree(i, t); tu = true; }
    }
    for (let i = 0; i < W.bermData.length; i++) {
      const b = W.bermData[i];
      if (b.d < behind) { b.d += W.bermSpan; placeBerm(i, b); bu = true; }
    }
    if (tu) { W.trees.instanceMatrix.needsUpdate = true; W.trees.instanceColor.needsUpdate = true; }
    if (bu) W.berms.instanceMatrix.needsUpdate = true;
    for (const it of W.decor) if (it.d < behind) { it.d += W.decorSpan; placeDecor(it); }

    // snow drifts down and streams toward the camera
    const p = W.snow.geometry.attributes.position, a = p.array;
    for (let i = 0; i < a.length; i += 3) {
      a[i + 1] -= (1.3 + (i % 7) * 0.12) * dt;
      a[i] += Math.sin(time * 0.8 + i) * 0.4 * dt;
      a[i + 2] += speed * dt * 0.8;
      if (a[i + 1] < 0) a[i + 1] += 20;
      if (a[i + 2] > 14) { a[i + 2] -= 84; a[i] = U.rand(-32, 32); }
    }
    p.needsUpdate = true;
    W.snow.position.x = px * 0.6;

    W.sun.position.set(px - 8, 16, -2);
    W.sun.target.position.set(px, 0, -12);

    W.fxWorld.update(dt); W.fxDebris.update(dt); W.fxPlayer.update(dt); W.fxConfetti.update(dt);
  };

  W.resize = function () {
    const w = innerWidth, h = innerHeight, aspect = w / h;
    W.renderer.setSize(w, h);
    W.camera.aspect = aspect;
    W.baseFov = aspect < 1.25 ? 60 + (1.25 - aspect) * 30 : 60;
    W.camera.fov = W.baseFov;
    W.camera.updateProjectionMatrix();
    W.updateParticleScale();
    W.fx2d.resize();
  };
  W.updateParticleScale = function () {
    const hpx = W.renderer.getDrawingBufferSize(new THREE.Vector2()).y;
    const s = hpx / (2 * Math.tan(THREE.MathUtils.degToRad(W.camera.fov) / 2));
    for (const f of [W.fxWorld, W.fxDebris, W.fxPlayer, W.fxConfetti]) f.mat.uniforms.scale.value = s;
  };

  // ------------------------------------------------------------ 2D speed lines
  W.fx2d = {
    lines: [], k: 0,
    init() {
      this.c = document.getElementById('fx'); this.g = this.c.getContext('2d');
      for (let i = 0; i < 46; i++) this.lines.push(this.spawn({}, true));
    },
    resize() {
      const r = Math.min(window.devicePixelRatio || 1, 2);
      this.c.width = innerWidth * r; this.c.height = innerHeight * r; this.r = r;
    },
    spawn(l, first) {
      l.a = Math.random() * Math.PI * 2;
      l.d = first ? Math.random() : U.rand(0.25, 0.45);
      l.v = U.rand(1.4, 2.6); l.len = U.rand(0.1, 0.26); l.w = U.rand(1.5, 4);
      return l;
    },
    update(dt, target) {
      this.k = U.damp(this.k, target, 6, dt);
      const { c, g } = this;
      if (this.k < 0.01) { if (this.drawn) { g.clearRect(0, 0, c.width, c.height); this.drawn = false; } return; }
      this.drawn = true;
      g.clearRect(0, 0, c.width, c.height);
      const cx = c.width / 2, cy = c.height * 0.45, R = Math.hypot(c.width, c.height) * 0.6;
      g.lineCap = 'round';
      for (const l of this.lines) {
        l.d += l.v * dt;
        if (l.d > 1.3) this.spawn(l);
        const r0 = l.d * R, r1 = (l.d + l.len) * R;
        g.strokeStyle = `rgba(230,248,255,${0.8 * this.k * Math.min(1, (l.d - 0.25) * 3)})`;
        g.lineWidth = l.w * this.r;
        g.beginPath();
        g.moveTo(cx + Math.cos(l.a) * r0, cy + Math.sin(l.a) * r0);
        g.lineTo(cx + Math.cos(l.a) * r1, cy + Math.sin(l.a) * r1);
        g.stroke();
      }
    },
  };
})(window.XR);
