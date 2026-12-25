// Roads for the simulator: node roads.js SEED GAME LENGTH_M [course file] -> the plan of courseplan.js (measured App pieces joined at random) as JSON.
const fs = require('fs'), path = require('path'), R = path.join(__dirname, '..'); const X = require(R + '/js/courseplan.js');
const [seed, a, b, len, file] = [+process.argv[2], +process.argv[3], +process.argv[4], +process.argv[5], (process.argv[6] || 'course.json').replace('exact-', '')], exact = (process.argv[6] || '').startsWith('exact-');      // exact-: every piece as measured, nothing stretched
const D = JSON.parse(fs.readFileSync(R + '/bot/realdata/' + file)), K = D.units_per_m, U = D.units_per_u, dir = path.join(__dirname, 'runs/roads', `${exact ? 'exact-' : ''}${file.replace('.json', '')}-${seed}`); fs.mkdirSync(dir, { recursive: true });
for (let g = a; g < b; g++) { const p = X.plan(D, { seed, game: g, vary: exact ? 0 : 1, open: 1, first: [], pool: [], C: { PX: 5.4, PH: .5, SPEED: 26, RUSH_MUL: 1.5, T_SHIELD: 4.8, RUNUP: 800 * K, LEN: len * K } });
  const o = []; for (const q of p.pieces) for (const z of q.objs) { const s = +(z.d / K).toFixed(2), f = (v) => +(v / U).toFixed(3);
    if (z.k === 'wall' || z.k === 'ice') o.push([z.k, s, f(z.x - z.w / 2), f(z.x + z.w / 2)]); else if (z.k === 'spikes' || z.k === 'fence') o.push([z.k, s, f(z.a), f(z.b)]);
    else if (z.k === 'flame') o.push([z.k, s, f(z.x)]); else if (z.k === 'saw') o.push([z.k, s, f(z.x0), f(z.v)]); else o.push([z.k, s, f(z.x)]); }
  fs.writeFileSync(`${dir}/${g}.json`, JSON.stringify(o)); }
