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
    const cup = all.filter((r) => r.why === 'cup').length;
    const four = all.filter((r) => r.open === 4).length;
    console.log(profile.padEnd(4), 'median', q(t, 0.5).toFixed(0) + 's', ' p25', q(t, 0.25).toFixed(0), ' p75', q(t, 0.75).toFixed(0),
      ' | died by cup', Math.round(100 * cup / all.length) + '%', ' reached 4 counters', Math.round(100 * four / all.length) + '%',
      ' median score', q(all.map((r) => r.score).sort((a, b) => a - b), 0.5));
  }
})();
