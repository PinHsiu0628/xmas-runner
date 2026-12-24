// Stretches of road that nobody measured and no AI was tuned on: node realdata/synth.js SEED -> realdata/course_synthSEED.json
// Kept from the App: the kinds of obstacle, how often each stands in a row, how far rows are apart. Drawn anew: which row
// follows which, the distance between them, every place and width. (Known kinds in new arrangements; not new kinds.)
// The measured pieces stay in the file, first, for the App's opening; use the new ones alone with manifest.js --data FILE --new 1
const fs = require('fs'), path = require('path'), { rng, seedOf } = require('../../js/courseplan.js');
const seed = +process.argv[2] || 1, D = JSON.parse(fs.readFileSync(path.join(__dirname, 'course.json'))), rnd = rng(seedOf('synth', seed)), R = (a, b) => a + rnd() * (b - a), pick = (a) => a[Math.floor(rnd() * a.length)];
const solid = new Set(['wall', 'spikes', 'fence', 'ice', 'flame', 'saw']), rows = [], items = [], gaps = [], dens = [];
for (const p of D.pieces) {
  const o = p.objects.filter(([k, , a, b]) => !(['wall', 'fence', 'ice'].includes(k) && b - a < 0.25)), S = o.filter((q) => solid.has(q[0])).sort((a, b) => a[1] - b[1]);
  let r = [];
  for (const q of S) { if (r.length && q[1] - r[0][1] > 1.5) { rows.push(r); gaps.push(q[1] - r[0][1]); r = []; } r.push(q); } if (r.length) rows.push(r);
  const it = o.filter((q) => !solid.has(q[0])); items.push(...it); dens.push(it.length / p.len);
}
const itemRate = dens.reduce((a, b) => a + b, 0) / dens.length, pieces = [], N = D.pieces.length, r2 = (v) => Math.round(v * 100) / 100;
for (let i = 0; i < N; i++) {
  const len = Math.round(R(70, 125)), objs = []; let m = R(4, 12);
  while (m < len - 3) {
    const row = pick(rows), mir = rnd() < 0.5;
    for (const [k, mm, a0, b0] of row) {
      let [a, b] = mir ? [-b0, -a0] : [a0, b0], w = (b - a) * R(0.75, 1.3), c = (a + b) / 2 + R(-0.3, 0.3);
      if (k !== 'flame' && k !== 'saw') w = Math.max(0.4, Math.min(1.85, w));
      c = Math.max(-1.13 + w / 2, Math.min(1.13 - w / 2, c)); objs.push([k, r2(m + (mm - row[0][1])), r2(c - w / 2), r2(c + w / 2)]);
    }
    m += Math.max(3.5, pick(gaps) * R(0.8, 1.25));
  }
  for (let q = 0, n = Math.round(itemRate * len * R(0.7, 1.3)); q < n; q++) { const [k, , a, b] = pick(items), w = b - a, c = R(-0.85, 0.85); objs.push([k, r2(R(3, len - 2)), r2(c - w / 2), r2(c + w / 2)]); }
  objs.sort((a, b) => a[1] - b[1]); pieces.push({ len, from: 'new' + seed, objects: objs });
}
D.pieces.push(...pieces); D.n = D.pieces.length; D.new_from = N;
const f = path.join(__dirname, `course_synth${seed}.json`); fs.writeFileSync(f, JSON.stringify(D)); console.log(f, rows.length, 'rows', gaps.length, 'gaps, median', gaps.sort((a, b) => a - b)[gaps.length >> 1], 'items/m', itemRate.toFixed(3));
