// The courses of a test, made beforehand and written down: node realdata/manifest.js NAME --seed0 43000 --games 60
//   [--cap UNITS] [--first 921] [--pool 1_2_3] [--vary 1] [--sq 0.9_1.1] [--cfg T_SHIELD:4.8,...] [--data course_synth1.json --new 1]   -> realdata/manifests/NAME/<game>.json, index.json (hashes)
// Every version then plays the same files (&manifest=NAME); the page reports the hash of what it was given and of what it built.
const fs = require('fs'), path = require('path'), { plan } = require('../../js/courseplan.js');
const a = process.argv.slice(2), name = a[0], arg = (k, d) => { const i = a.indexOf('--' + k); return i < 0 ? d : a[i + 1]; };
const raw = fs.readFileSync(path.join(__dirname, arg('data', 'course.json'))), DATA = JSON.parse(raw), dir = path.join(__dirname, 'manifests', name); fs.mkdirSync(dir, { recursive: true });
const C = { LEN: Math.max(11000, +arg('cap', 0) + 400) }; for (const kv of arg('cfg', '').split(',').filter(Boolean)) { const [k, v] = kv.split(':'); C[k] = +v; }
const seed0 = +arg('seed0', 1), n = +arg('games', 40), index = { name, seed0, games: n, args: a.slice(1).join(' '), course_json: require('crypto').createHash('md5').update(raw).digest('hex'), hash: {} };
for (let g = 1; g <= n; g++) {
  const m = plan(DATA, { seed: seed0, game: g, vary: +arg('vary', 1), open: +arg('open', 0), first: arg('first', '').split('_'), sq: arg('sq', '') ? arg('sq', '').split('_').map(Number) : undefined, pool: +arg('new', 0) ? Array.from({ length: DATA.n - DATA.new_from }, (_, i) => DATA.new_from + i) : arg('pool', '').split('_').filter(Boolean).map(Number), C });
  fs.writeFileSync(path.join(dir, g + '.json'), JSON.stringify(m)); index.hash[g] = m.hash;
}
fs.writeFileSync(path.join(dir, 'index.json'), JSON.stringify(index, null, 1)); console.log(name, n, 'courses', index.hash[1], index.hash[n]);
