// Headless Boba Panic: runs the real game script from ../index.html with
// stubbed browser APIs and a simulated player, and prints one JSON result
// per run: how long it lasted, the score, counters open and what ended it.
//
// usage: node sim.js <new|pro> <runs> [difficultyOverrideJSON] [profileOverrideJSON]
// Most of the time you want tune.js, which runs both profiles in parallel.
const fs = require('fs');
const path = require('path');
const vm = require('vm');

const html = fs.readFileSync(path.join(__dirname, '..', 'index.html'), 'utf8');
let src = html.split('<script>')[1].split('</script>')[0];
// Let the simulator override difficulty values without touching the game.
const at = src.indexOf('const DIFFICULTY = {');
const end = src.indexOf('\n  };\n', at) + 5;
src = src.slice(0, end) + '\n  (function merge(a, b) { for (const k in b) { if (b[k] && typeof b[k] === "object" && !Array.isArray(b[k])) merge(a[k], b[k]); else a[k] = b[k]; } })(DIFFICULTY, window.__override || {});\n' + src.slice(end);
const script = new vm.Script(src);

const PROFILES = {
  // A first-time player: slow to notice, serves in the order noticed,
  // mis-taps now and then, more under pressure.
  new: { react: 0.65, reactSd: 0.2, gap: 0.42, switch: 0.15, err: 0.02, stress: 0.35, lanes: 0.25, urgent: false },
  // Someone who has played a lot: quick, serves the most urgent first, rare slips.
  pro: { react: 0.35, reactSd: 0.08, gap: 0.2, switch: 0.06, err: 0.004, stress: 0.25, lanes: 0.15, urgent: true },
};

function gauss() { let u = 0, v = 0; while (!u) u = Math.random(); while (!v) v = Math.random(); return Math.sqrt(-2 * Math.log(u)) * Math.cos(2 * Math.PI * v); }

function run(profile, override, cap) {
  const noop = () => {};
  const ctx = new Proxy({}, { get: (t, k) => (k in t ? t[k] : noop), set: (t, k, v) => { t[k] = v; return true; } });
  ctx.measureText = () => ({ width: 0 });
  const listeners = {};
  let rafCb = null;
  const canvas = { width: 0, height: 0, style: {}, getContext: () => ctx, getBoundingClientRect: () => ({ left: 0, top: 0, width: 360, height: 640 }) };
  const sandbox = {
    __override: override,
    Math, Object, Array, Number, String, JSON, Map, Set, Promise, Infinity, NaN, isFinite, parseInt, encodeURIComponent,
    document: {
      getElementById: (id) => (id === 'game' ? canvas : { clientWidth: 360, clientHeight: 640 }),
      createElement: () => ({ width: 0, height: 0, getContext: () => ctx }),
      addEventListener: noop,
    },
    location: { hash: '' },
    navigator: {},
    localStorage: { getItem: () => null, setItem: noop },
    performance: { now: () => 0 },
    Image: function () {},
    matchMedia: () => ({ matches: false }),
    addEventListener: (type, fn) => { (listeners[type] = listeners[type] || []).push(fn); },
    requestAnimationFrame: (cb) => { rafCb = cb; },
    devicePixelRatio: 1,
  };
  sandbox.window = sandbox;
  vm.createContext(sandbox);
  script.runInContext(sandbox);
  const game = sandbox.__bobaPanic;
  const view = game.view();
  const tap = (lane) => {
    const ev = { pointerType: 'touch', button: 0, clientX: 216, clientY: view.playTop + (lane + 0.5) * view.laneH, preventDefault: noop };
    for (const fn of listeners.pointerdown) fn(ev);
  };

  let now = 0;
  const frame = () => { now += 1000 / 60; const cb = rafCb; rafCb = null; cb(now); };
  frame();
  tap(1);   // start
  const known = new Map();
  let nextReady = 0;
  let lastLane = -1;
  while (true) {
    frame();
    const s = game.snapshot();
    if (s.state !== 'playing') return { t: s.time, score: s.score, open: s.openCount, why: s.reason.startsWith('A cup') ? 'cup' : 'walk' };
    if (s.time > cap) return { t: cap, score: s.score, open: s.openCount, cap: true };
    const t = s.time;
    const present = new Set();
    for (const c of s.customers) {
      present.add(c.id);
      if (c.x > 352) continue;   // not on screen yet
      let k = known.get(c.id);
      if (!k) { k = { noticeAt: t + Math.max(0.12, profile.react + gauss() * profile.reactSd), doneAt: -1 }; known.set(c.id, k); }
      // A customer the player thought was served is still walking: notice again.
      if (k.doneAt >= 0 && t > k.doneAt + (c.x - 66) / s.cupSpeed + profile.react) k.doneAt = -1;
    }
    for (const id of known.keys()) if (!present.has(id)) known.delete(id);
    if (t < nextReady) continue;
    const pending = s.customers.filter((c) => { const k = known.get(c.id); return k && k.doneAt < 0 && t >= k.noticeAt; });
    if (!pending.length) continue;
    const target = profile.urgent
      ? pending.reduce((a, b) => (b.x < a.x ? b : a))
      : pending.reduce((a, b) => (known.get(b.id).noticeAt < known.get(a.id).noticeAt ? b : a));
    let lane = target.lane;
    const pErr = profile.err * (1 + profile.stress * (pending.length - 1)) * (1 + profile.lanes * (s.openCount - 2));
    if (Math.random() < pErr) {
      const others = [];
      s.open.forEach((o, i) => { if (o && i !== lane) others.push(i); });
      lane = others[Math.floor(Math.random() * others.length)];
    } else {
      known.get(target.id).doneAt = t;
    }
    tap(lane);
    nextReady = t + profile.gap * (0.8 + Math.random() * 0.45) + (lane !== lastLane ? profile.switch : 0);
    lastLane = lane;
  }
}

const [profileName, runsArg, overrideArg] = process.argv.slice(2);
const profile = Object.assign({}, PROFILES[profileName], JSON.parse(process.argv[5] || '{}'));
const override = overrideArg ? JSON.parse(overrideArg) : {};
const out = [];
for (let i = 0; i < +runsArg; i++) out.push(run(profile, override, 600));
console.log(JSON.stringify(out));
