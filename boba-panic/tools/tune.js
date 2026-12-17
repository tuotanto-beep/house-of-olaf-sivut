// Survival statistics for both simulated players.
// usage: node tune.js [runs] [difficultyOverrideJSON] [profileOverrideJSON]
//   node tune.js 400
//   node tune.js 400 '{"spawnInterval":{"end":0.7}}'
//   node tune.js 200 '{}' '{"err":0}'      (players who never slip: where the ramp alone ends a run)
const { execFile } = require('child_process');
const runs = +process.argv[2] || 200;
const ov = process.argv[3] || '{}';
const pov = process.argv[4] || '{}';
const q = (a, p) => a[Math.min(a.length - 1, Math.floor(p * a.length))];
function batch(profile, n) {
  return new Promise((res, rej) => execFile('node', [__dirname + '/sim.js', profile, String(n), ov, pov], { maxBuffer: 1 << 26 }, (e, out) => (e ? rej(e) : res(JSON.parse(out)))));
}
(async () => {
  for (const profile of ['new', 'pro']) {
    const parts = await Promise.all([0, 1, 2, 3].map(() => batch(profile, Math.ceil(runs / 4))));
    const all = parts.flat();
    const t = all.map((r) => r.t).sort((a, b) => a - b);
    const sum = (f) => all.reduce((a, r) => a + f(r), 0);
    const lost = sum((r) => r.lost.walk + r.lost.cup + r.lost.empty) || 1;
    const serves = sum((r) => r.serves) || 1;
    const pct = (n, d) => Math.round(100 * n / d) + '%';
    console.log(profile.padEnd(4), 'median', q(t, 0.5).toFixed(0) + 's', ' p25', q(t, 0.25).toFixed(0), ' p75', q(t, 0.75).toFixed(0),
      ' | median score', q(all.map((r) => r.score).sort((a, b) => a - b), 0.5),
      ' 4 counters', pct(all.filter((r) => r.open === 4).length, all.length));
    console.log('     lives lost per run', (lost / all.length).toFixed(1), ' by walk', pct(sum((r) => r.lost.walk), lost),
      ' cup', pct(sum((r) => r.lost.cup), lost), ' empty', pct(sum((r) => r.lost.empty), lost),
      ' | perfect', pct(sum((r) => r.perfect), serves), ' layers/serve', (sum((r) => r.layers) / serves).toFixed(2),
      ' wasted/run', (sum((r) => r.wasted) / all.length).toFixed(1), ' power-ups/run', (sum((r) => r.powers) / all.length).toFixed(1),
      ' pickups/run', (sum((r) => r.pickups) / all.length).toFixed(1),
      ' quick cups', pct(sum((r) => r.quick || 0), serves));
  }
})();
