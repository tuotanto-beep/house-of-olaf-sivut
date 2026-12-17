// Headless Boba Panic: runs the real game script from ../index.html with
// stubbed browser APIs and a simulated player, and prints one JSON result
// per run: how long it lasted, the score, counters open, what cost the lives,
// and how often it poured perfect, topped, wasted and used power-ups.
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

// The simulated players are assumptions, not measurements.
const PROFILES = {
  // emptyMiss: chance an empty cup coming back is only noticed late.
  // collect: chance the player goes for a pickup or coin when there is time.
  // full: chance the player holds for a full cup (more points) when there is time.
  // A first-time player: slow to notice, serves in the order noticed, holds
  // a bit long, rarely tries toppings, slips now and then (more under pressure).
  new: { full: 0.25, collect: 0.4, emptyMiss: 0.3, react: 0.7, reactSd: 0.2, gap: 0.3, aim: 0.15, holdSd: 0.09, err: 0.05, stress: 0.3, lanes: 0.25, toppings: 0.15, margin: 0.35, urgent: false },
  // Someone who has played a lot: quick, most urgent first, times the
  // release well, adds toppings when there is time, rare slips.
  pro: { full: 0.9, collect: 0.9, emptyMiss: 0.02, react: 0.3, reactSd: 0.08, gap: 0.12, aim: 0.04, holdSd: 0.03, err: 0.004, stress: 0.25, lanes: 0.15, toppings: 0.8, margin: 0.2, urgent: true },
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
  const fire = (type, x, y) => {
    const ev = { pointerType: 'touch', pointerId: 1, button: 0, clientX: x, clientY: y, preventDefault: noop };
    for (const fn of listeners[type] || []) fn(ev);
  };
  const laneY = (lane) => view.playTop + (lane + 0.5) * view.laneH;
  const down = (lane) => fire('pointerdown', 216, laneY(lane));
  const up = () => fire('pointerup', 216, 0);
  const useSlot = (i) => { fire('pointerdown', view.slots[i], view.height - view.tray / 2); fire('pointerup', view.slots[i], 0); };

  let now = 0;
  let rt = 0;   // real seconds
  const frame = () => { now += 1000 / 60; rt += 1 / 60; const cb = rafCb; rafCb = null; cb(now); };
  frame();
  down(1); up();   // start

  const cfg = game.config();
  const BAR_X = 66;
  const noticed = new Map();   // id -> real time it is noticed
  const stats = { serves: 0, perfect: 0, layers: 0, wasted: 0, powers: 0, pickups: 0, quick: 0, lossAt: [], lost: { walk: 0, cup: 0, empty: 0 } };
  const wants = new Map();   // item id -> whether the player goes for it
  let seenItems = new Set();
  let busyUntil = 0;
  let releaseAt = -1;
  let tapped = false;
  let lives = cfg.lives;

  const noticedAt = (key, late) => {
    if (!noticed.has(key)) noticed.set(key, rt + Math.max(0.1, profile.react + gauss() * profile.reactSd) * (late && Math.random() < profile.emptyMiss ? 4 : 1));
    return noticed.get(key);
  };

  while (true) {
    frame();
    const s = game.snapshot();
    if (s.lives < lives) {
      const r = s.lastLoss;
      stats.lost[r.includes('empty') ? 'empty' : r.includes('slid') ? 'cup' : 'walk']++;
      stats.lossAt.push(Math.round(s.time));
    }
    lives = s.lives;
    if (s.state !== 'playing') {
      return Object.assign({ t: s.time, score: s.score, open: s.openCount }, stats);
    }
    if (s.time > cap) return Object.assign({ t: cap, score: s.score, open: s.openCount, cap: true }, stats);

    // Holding a cup: let go when planned.
    if (releaseAt >= 0) {
      if (rt >= releaseAt) {
        const b = s.barista;
        if (!(b.filling && b.fill >= 1)) {
          if (cfg.quickCup && (tapped || b.fill >= cfg.wasteFrom)) { stats.serves++; stats.quick++; }
          else if (!cfg.quickCup && b.fill >= cfg.wasteFrom) stats.wasted++;
        }
        if (b.filling && b.fill >= 1) {
          stats.serves++;
          stats.layers += b.layers;
          if (b.stageT <= cfg.perfectWindow) stats.perfect++;
        }
        up();
        releaseAt = -1;
        busyUntil = rt + profile.gap * (0.8 + Math.random() * 0.4);
      }
      continue;
    }
    // Count caught pickups (an item that vanished at the barista's end while the barista stood there).
    const ids = new Set(s.items.map((it) => it.id));
    for (const id of seenItems) if (!ids.has(id) && wants.get(id) === 'caught?') stats.pickups++;
    seenItems = ids;
    for (const it of s.items) if (it.kind !== 'coin' && it.x < BAR_X + 4 && s.barista.lane === it.lane && !s.barista.walking) wants.set(it.id, 'caught?');

    if (rt < busyUntil || s.paused) continue;
    if (s.barista.walking) continue;

    const speed = s.speed;
    const walkers = s.customers.filter((c) => c.mode === 'walk' && c.x < 352 && rt >= noticedAt('c' + c.id));
    const walkTime = (lane) => cfg.walkBase + cfg.walkPerCounter * Math.abs(lane - s.barista.pos);

    // Power-ups: use one when it gets busy.
    if (s.inventory.length && walkers.length >= (profile.urgent ? 3 : 2)) {
      useSlot(0);
      stats.powers++;
      busyUntil = rt + profile.gap;
      continue;
    }

    // Which counters still need a cup: walking customers not already covered by a cup in flight.
    const need = [];
    for (let lane = 0; lane < 4; lane++) {
      if (!s.open[lane]) continue;
      const w = walkers.filter((c) => c.lane === lane).sort((a, b) => a.x - b.x);
      const flying = s.cups.filter((c) => c.full && c.lane === lane).length;
      if (w.length > flying) need.push(w[flying]);
    }

    // The empty cup that comes back first (once noticed).
    let empty = null;
    for (const e of s.cups) {
      if (e.full || rt < noticedAt('e' + e.id, true)) continue;
      // The last moment to be there: arrival, plus the teeter on the edge.
      const tArrive = (e.x - (BAR_X - 6)) / s.emptyCupSpeed + cfg.emptyTeeter - e.teeter;
      if (!empty || tArrive < empty.tArrive) empty = { lane: e.lane, tArrive };
    }

    const fill = cfg.fillTime;
    let target = null;
    if (need.length) {
      target = profile.urgent
        ? need.reduce((a, b) => ((b.x - BAR_X) / (b.golden ? speed * cfg.goldenSpeed : speed) < (a.x - BAR_X) / (a.golden ? speed * cfg.goldenSpeed : speed) ? b : a))
        : need.reduce((a, b) => (noticedAt('c' + b.id) < noticedAt('c' + a.id) ? b : a));
    }

    // Go and wait for an empty cup when it would arrive before a serve elsewhere is done.
    if (empty && (!target || target.lane !== empty.lane)) {
      const serveCost = target ? walkTime(target.lane) + fill + profile.aim + cfg.walkBase + cfg.walkPerCounter * Math.abs(target.lane - empty.lane) : 0;
      if (!target || empty.tArrive < serveCost + profile.margin + profile.gap) {
        if (s.barista.lane !== empty.lane) {
          down(empty.lane);
          up();
        }
        busyUntil = rt + Math.min(empty.tArrive + 0.05, 0.25);
        // Serve this counter meanwhile, if someone is coming on it.
        const here = need.find((c) => c.lane === empty.lane);
        if (!here || s.barista.lane !== empty.lane) continue;
        target = here;
      }
    }
    // A pickup or coin on its way: go and catch it when nothing is more urgent.
    let item = null;
    for (const it of s.items) {
      if (rt < noticedAt('i' + it.id)) continue;
      if (!wants.has(it.id)) wants.set(it.id, Math.random() < profile.collect);
      if (!wants.get(it.id)) continue;
      const v = it.kind === 'coin' ? cfg.coinSpeed : speed * cfg.pickupSpeed;
      const tArrive = (it.x - (BAR_X - 6)) / v;
      if (!item || tArrive < item.tArrive) item = { lane: it.lane, tArrive };
    }
    if (item && item.tArrive < 1.2 && s.barista.lane !== item.lane) {
      const slack = target ? (target.x - BAR_X) / speed : 9;
      const emptySoon = empty && empty.lane !== item.lane && empty.tArrive < item.tArrive + 1;
      if (slack > item.tArrive + 1.5 && !emptySoon) {
        down(item.lane);
        up();
        busyUntil = rt + Math.min(item.tArrive + 0.05, 0.4);
        continue;
      }
    }
    if (!target) continue;

    // A full cup (more points) when there is time and the player likes to;
    // toppings on top of that when there is more slack, and always the one asked for.
    const slack = (target.x - BAR_X) / speed;
    const busyEmpty = empty && empty.tArrive < fill + 0.6;
    // An experienced player only takes the time when nobody else is waiting.
    const calm = !profile.urgent || (need.length <= 1 && (!empty || empty.tArrive > 2.5));
    const full = !cfg.quickCup || (calm && Math.random() < profile.full && slack > walkTime(target.lane) + fill + 1 && !busyEmpty);
    let layers = 0;
    if (full && Math.random() < profile.toppings) {
      if (target.want !== null && target.want !== undefined) layers = target.want + 1;
      else if (slack > 3) layers = 1;
      if (slack < walkTime(target.lane) + fill + layers * cfg.toppingTime + 1) layers = 0;
      if (empty && empty.tArrive < fill + layers * cfg.toppingTime + 0.6) layers = 0;
    }

    let lane = target.lane;
    const pErr = profile.err * (1 + profile.stress * (need.length - 1)) * (1 + profile.lanes * (s.openCount - 2));
    if (Math.random() < pErr) {
      const others = [];
      s.open.forEach((o, i) => { if (o && i !== lane) others.push(i); });
      lane = others[Math.floor(Math.random() * others.length)];
    }
    if (lane !== s.barista.lane && !cfg.sendOnArrival) {
      // Walk over first (one tap), then pour once there.
      down(lane);
      up();
      busyUntil = rt + profile.gap * 0.5;
      continue;
    }
    down(lane);
    tapped = !full && (lane === s.barista.lane || cfg.sendOnArrival);
    if (tapped) {
      releaseAt = rt + 0.08;   // a tap: a quick cup (on arrival, if the barista has to walk)
    } else if (!full) {
      // Walk over holding, then let go as soon as it counts as a pour.
      releaseAt = rt + walkTime(lane) + cfg.wasteFrom * fill + 0.06 + Math.abs(gauss()) * profile.holdSd;
    } else {
      const hold = fill + layers * cfg.toppingTime + profile.aim + gauss() * profile.holdSd;
      releaseAt = rt + walkTime(lane) + Math.max(0.03, hold) + 1 / 60;
    }
  }
}

const [profileName, runsArg, overrideArg] = process.argv.slice(2);
const profile = Object.assign({}, PROFILES[profileName], JSON.parse(process.argv[5] || '{}'));
const override = overrideArg ? JSON.parse(overrideArg) : {};
const out = [];
for (let i = 0; i < +runsArg; i++) out.push(run(profile, override, 900));
console.log(JSON.stringify(out));
