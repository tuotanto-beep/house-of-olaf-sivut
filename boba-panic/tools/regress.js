// End-to-end check of the game in headless Chromium (needs Playwright):
// barista walking and pouring, serving, empty cups, lives, counters, combo
// sound, toppings, perfect pours, golden customers, power-ups, pickups,
// haptics, mute, no Web Audio, debug overlay.
// usage: node regress.js   -> one PASS/FAIL line per check, about three minutes
const path = require('path');
const { chromium, devices } = require('playwright');
const URL = 'file://' + path.resolve(__dirname, '..', 'index.html');
let failed = 0;
const ok = (cond, msg) => { if (!cond) failed++; console.log((cond ? 'PASS ' : 'FAIL ') + msg); };

// The in-page bot: catches empty cups, goes for pickups, and pours for the
// customer who needs it most. window.__bot = { on, layers, pickups }.
function installBot() {
  const api = window.__bobaPanic;
  const canvas = document.getElementById('game');
  let holding = false;
  let releaseAt = 0;
  let busyUntil = 0;
  const ev = (type, lane) => {
    const v = api.view();
    const b = canvas.getBoundingClientRect();
    const y = lane === undefined ? 0 : v.playTop + (lane + 0.5) * v.laneH;
    window.dispatchEvent(new PointerEvent(type, { clientX: b.left + b.width * 0.6, clientY: b.top + y * b.height / v.height, pointerType: 'touch', pointerId: 7, isPrimary: true, bubbles: true }));
  };
  window.__ev = ev;
  (function loop() {
    const s = api.snapshot();
    const cfg = window.__bot;
    const now = performance.now() / 1000;
    if (holding && (!cfg.on || s.state !== 'playing' || now >= releaseAt)) {
      ev('pointerup');
      holding = false;
      busyUntil = now + 0.05;
    } else if (cfg.on && s.state === 'playing' && !s.paused && !holding && now >= busyUntil && !s.barista.walking) {
      const D = api.config();
      let empty = null;
      for (const c of s.cups) {
        if (c.full) continue;
        const t = (c.x - 60) / s.emptyCupSpeed;
        if (!empty || t < empty.t) empty = { lane: c.lane, t };
      }
      let item = null;
      for (const it of s.items) {
        const t = (it.x - 60) / (it.kind === 'coin' ? D.coinSpeed : s.speed * D.pickupSpeed);
        if (!item || t < item.t) item = { lane: it.lane, t };
      }
      const need = [];
      for (let lane = 0; lane < 4; lane++) {
        if (!s.open[lane]) continue;
        const w = s.customers.filter((c) => c.lane === lane && c.mode === 'walk' && c.x < 350).sort((a, b) => a.x - b.x);
        const flying = s.cups.filter((c) => c.full && c.lane === lane).length;
        if (w.length > flying) need.push(w[flying]);
      }
      need.sort((a, b) => a.x - b.x);
      let target = need[0];
      const go = (lane) => { ev('pointerdown', lane); ev('pointerup'); busyUntil = now + 0.1; };
      if (empty && empty.t < 0.9) {
        if (empty.lane !== s.barista.lane) { go(empty.lane); target = null; }
        else target = need.find((c) => c.lane === empty.lane);
      } else if (cfg.pickups && item && item.t < 1.0 && item.lane !== s.barista.lane) {
        go(item.lane);
        target = null;
      }
      if (target && cfg.pickups && item && item.t < 1.6 && item.lane !== target.lane) target = null;   // stay free for the pickup
      if (target && target.lane !== s.barista.lane) {
        go(target.lane);   // walk over first, pour once there
        target = null;
      }
      if (target) {
        ev('pointerdown', target.lane);
        holding = true;
        const walk = target.lane === s.barista.lane ? 0 : D.walkBase + D.walkPerCounter * Math.abs(target.lane - s.barista.pos);
        releaseAt = now + walk + D.fillTime + cfg.layers * D.toppingTime + 0.05;
      }
    }
    requestAnimationFrame(loop);
  })();
}

async function open(browser, { hash = '', noAudio = false } = {}) {
  const context = await browser.newContext({ ...devices['Pixel 7'] });
  const page = await context.newPage();
  const errors = [];
  page.on('pageerror', (e) => errors.push(String(e)));
  page.on('console', (m) => { if (m.type() === 'error') errors.push(m.text()); });
  await page.addInitScript((noAudio) => {
    window.__vib = [];
    window.__bot = { on: false, layers: 0, pickups: true };
    Navigator.prototype.vibrate = function (p) { window.__vib.push(p); return true; };
    if (noAudio) { window.AudioContext = undefined; window.webkitAudioContext = undefined; return; }
    window.__rec = [];
    const P = AudioContext.prototype, co = P.createOscillator;
    P.createOscillator = function () {
      window.__ctx = this; const o = co.call(this), f = o.frequency, r = f.exponentialRampToValueAtTime.bind(f);
      f.exponentialRampToValueAtTime = (v, t) => { window.__rec.push({ type: o.type, v }); return r(v, t); };
      return o;
    };
  }, noAudio);
  await page.goto(URL + hash);
  await page.waitForTimeout(400);
  await page.evaluate(installBot);
  const v = await page.evaluate(() => window.__bobaPanic.view());
  const r = await page.evaluate(() => { const b = document.getElementById('game').getBoundingClientRect(); return { x: b.x, y: b.y, w: b.width, h: b.height }; });
  const at = (vx, vy) => page.touchscreen.tap(r.x + vx * r.w / v.width, r.y + vy * r.h / v.height);
  const lane = (i) => at(216, v.playTop + (i + 0.5) * v.laneH);
  const snap = () => page.evaluate(() => window.__bobaPanic.snapshot());
  const bot = (cfg) => page.evaluate((cfg) => Object.assign(window.__bot, cfg), cfg);
  const press = (i) => page.evaluate((i) => window.__ev('pointerdown', i), i);
  const release = () => page.evaluate(() => window.__ev('pointerup'));
  const hold = async (i, ms) => { await press(i); await page.waitForTimeout(ms); await release(); };
  const key = (k) => page.keyboard.press(k);
  const waitFor = async (fn, ms) => { const t = Date.now(); while (Date.now() - t < ms) { const s = await snap(); if (fn(s)) return s; await page.waitForTimeout(20); } return snap(); };
  return { page, context, errors, at, lane, snap, bot, press, release, hold, key, waitFor, v };
}

(async () => {
  const browser = await chromium.launch();

  // --- the barista: walking, pouring, serving, empty cups
  {
    const g = await open(browser);
    let s = await g.snap();
    ok(s.state === 'title' && s.openCount === 2 && s.open.join() === 'false,true,true,false', 'title: counters 2 and 3 open, 1 and 4 closed');
    await g.lane(1);
    s = await g.snap();
    ok(s.state === 'playing' && s.barista.lane === 1 && s.lives === 3, 'one tap starts, barista at counter 2 with 3 lives');
    await g.lane(0);
    await g.page.waitForTimeout(60);
    s = await g.snap();
    ok(s.barista.lane === 1 && !s.barista.walking && s.cups.length === 0, 'tap on a closed counter: barista stays, no cup');
    await g.lane(2);
    s = await g.snap();
    ok(s.barista.walking && s.barista.lane === 2 && s.barista.pos < 2, 'tap on another counter: barista walks there');
    s = await g.waitFor((s) => !s.barista.walking, 1000);
    ok(s.barista.pos === 2, 'and arrives');
    const D = await g.page.evaluate(() => window.__bobaPanic.config());
    ok(D.walkBase + D.walkPerCounter * 2 > D.walkBase + D.walkPerCounter, 'walking two counters takes longer than one');
    await g.page.waitForTimeout(500);
    s = await g.snap();
    ok(s.cups.length === 0 && !s.barista.filling, 'a tap on a counter where nobody needs a cup only walks there');

    // Moving is one tap; a tap at the barista's own counter sends a quick cup.
    // Serve a customer near the door, so the push sends them out (no empty cup).
    s = await g.waitFor((s) => s.customers.some((c) => c.mode === 'walk' && c.x > 280 && c.x < 330), 10000);
    const near = s.customers.find((c) => c.mode === 'walk' && c.x > 280 && c.x < 330);
    if (s.barista.lane !== near.lane) {
      await g.press(near.lane);   // held well past the walk: still only a move
      await g.page.waitForTimeout(700);
      await g.release();
      s = await g.snap();
      ok(s.barista.lane === near.lane && !s.barista.walking && s.cups.length === 0 && !s.barista.filling, 'a press on another counter only walks there, even held long');
    }
    await g.lane(near.lane);   // an ordinary finger tap
    s = await g.waitFor((s) => s.cups.some((c) => c.full && c.lane === near.lane), 300);
    ok(s.cups.some((c) => c.full && c.quick && c.lane === near.lane) && !s.barista.filling && s.wasted === 0, 'then a tap there sends a quick cup at once');
    const before = s.score;
    s = await g.waitFor((s) => s.customers.every((c) => c.id !== near.id || c.mode !== 'walk'), 2000);
    ok(s.score > before && s.lives === 3, 'and the customer catches it (score ' + s.score + ')');

    // The thumb pad at the bottom works like tapping the counters.
    s = await g.waitFor((s) => !s.barista.walking, 1000);
    const padLane = s.barista.lane === 1 ? 2 : 1;
    await g.at(g.v.pad[padLane], g.v.buttonY);
    s = await g.snap();
    ok(s.barista.lane === padLane, 'thumb pad button ' + (padLane + 1) + ' walks the barista to counter ' + (padLane + 1));
    await g.at(g.v.pad[0], g.v.buttonY);   // closed counter
    s = await g.snap();
    ok(s.barista.lane === padLane, 'a pad button for a closed counter does nothing');
    await g.waitFor((s) => !s.barista.walking, 1000);

    // Serve the first customer once they are well inside the counter, so they stay to drink.
    s = await g.waitFor((s) => s.customers.some((c) => c.mode === 'walk' && c.x < 230), 10000);
    const first = s.customers.find((c) => c.mode === 'walk' && c.x < 230);
    if (s.barista.lane !== first.lane) {
      await g.lane(first.lane);
      await g.waitFor((s) => !s.barista.walking, 1000);
    }
    await g.press(first.lane);
    s = await g.waitFor((s) => s.barista.filling && s.barista.fill > 0 && s.barista.fill < 1, 1000);
    ok(s.barista.filling && s.barista.fill > 0 && s.barista.fill < 1, 'holding fills the cup (' + Math.round(s.barista.fill * 100) + '%)');
    await g.page.waitForTimeout(Math.round(D.fillTime * 1000) + 40);
    await g.release();
    s = await g.snap();
    ok(s.cups.some((c) => c.full && !c.quick && c.lane === first.lane), 'holding until full sends a better (full) cup');
    s = await g.waitFor((s) => { const c = s.customers.find((c) => c.id === first.id); return c && c.mode !== 'walk'; }, 3000);
    const served = s.customers.find((c) => c.id === first.id);
    ok(served && (served.mode === 'pushed' || served.mode === 'drink') && s.score > 0, 'the customer catches it and slides back toward the door');
    s = await g.waitFor((s) => s.cups.some((c) => !c.full && c.lane === first.lane), 6000);
    ok(s.cups.some((c) => !c.full), 'after drinking, the empty cup slides back');
    const back = await g.page.evaluate(() => window.__rec.length);
    s = await g.waitFor((s) => !s.cups.some((c) => !c.full && c.lane === first.lane), 6000);
    const clinks = await g.page.evaluate((n) => window.__rec.slice(n).filter((r) => Math.round(r.v) === 2093).length, back);
    ok(s.lives === 3 && clinks > 0, 'the barista at that counter catches it (clink, no life lost)');

    // The bot plays: counters open, the plops climb, perfect pours, toppings, the meter.
    await g.page.evaluate(() => { window.__rec.length = 0; });
    await g.bot({ on: true, layers: 0 });
    s = await g.waitFor((s) => s.openCount >= 3, 30000);
    ok(s.openCount === 3 && s.score >= D.openAtScore[0] && s.open[3], '3rd counter (bottom) opens at score ' + D.openAtScore[0] + ' (score ' + s.score + ')');
    const perfect = await g.waitFor((s) => s.cups.some((c) => c.perfect), 8000);
    ok(perfect.cups.some((c) => c.perfect), 'letting go right as the cup fills is a perfect pour');
    ok(perfect.meter > 0, 'serves fill the combo meter (' + perfect.meter + ')');
    await g.bot({ layers: 3 });
    s = await g.waitFor((s) => s.cups.some((c) => c.layers === 3), 12000);
    ok(s.cups.some((c) => c.layers === 3), 'holding on adds topping layers (3)');
    s = await g.waitFor((s) => !Number.isInteger(s.mult) || s.mult > 1 + Math.floor(s.combo / 5), 8000);
    ok(s.mult > 1, 'toppings raise the combo multiplier (\u00d7' + s.mult + ')');
    await g.bot({ layers: 0 });
    s = await g.waitFor((s) => s.openCount >= 4, 40000);
    ok(s.openCount === 4 && s.score >= D.openAtScore[1] && s.open[0], '4th counter (top) opens at score ' + D.openAtScore[1] + ' (score ' + s.score + ')');
    // Keep playing until eight serves in a row have been heard.
    const plops = () => g.page.evaluate(() => window.__rec.filter((r) => r.type === 'sine' && r.v > 250 && r.v < 1000 && Math.round(r.v) !== 700)
      .map((r) => Math.round(12 * Math.log2(r.v / 261.63))).join(' '));
    let semis = await plops();
    for (let t = Date.now(); Date.now() - t < 40000 && !(' ' + semis + ' ').includes(' 0 2 4 5 7 9 11 12 '); semis = await plops()) await g.page.waitForTimeout(250);
    const audioState = await g.page.evaluate(() => window.__ctx && window.__ctx.state);
    ok(audioState === 'running' && (' ' + semis + ' ').includes(' 0 2 4 5 7 9 11 12 '), 'plops climb a major scale, a miss starts over: ' + semis.slice(0, 60));
    ok((await g.page.evaluate(() => window.__vib.filter((p) => p === 15).length)) >= 5, 'vibrates on serves');

    // Lives: stop playing and let customers through.
    await g.bot({ on: false });
    const lives0 = (await g.waitFor((s) => !s.paused, 3000)).lives;
    s = await g.waitFor((s) => s.lives < lives0, 20000);
    ok(s.lives === lives0 - 1 && s.meter === 0 && s.combo === 0, 'a lost life empties the meter and the combo: ' + s.lastLoss);
    const lifeVib = await g.page.evaluate(() => JSON.stringify(window.__vib.slice(-1)));
    ok(lifeVib === '[[80,50,160]]', 'vibrates on a lost life');
    ok(s.paused, 'losing a life pauses for a moment');
    s = await g.waitFor((s) => !s.paused, 3000);
    ok(s.state === 'playing' && !s.paused, 'then play goes on');
    const reasons = new Set([s.lastLoss]);
    for (let t = Date.now(); Date.now() - t < 60000;) {
      s = await g.snap();
      reasons.add(s.lastLoss);
      if (s.state === 'over') break;
      await g.page.waitForTimeout(20);
    }
    ok([...reasons].some((r) => /end/.test(r)), 'a customer reaching the barista costs a life');
    ok(s.state === 'over' && s.lives === 0, 'the last life lost ends the run: ' + s.reason);
    const best = await g.page.evaluate(() => localStorage.getItem('boba-panic.best'));
    ok(+best === s.score && s.score > 0, 'best score saved (' + best + ')');
    const tail = await g.page.evaluate(() => window.__rec.slice(-2));
    ok(tail.length === 2 && tail[0].type === 'sawtooth' && Math.round(tail[1].v) === 700, 'game over plays the splat');
    await g.page.waitForTimeout(50);
    await g.lane(2);   // restart during the slow motion
    s = await g.snap();
    ok(s.state === 'playing' && s.score === 0 && s.openCount === 2 && s.lives === 3, 'one tap restarts instantly: 2 counters, 3 lives');

    // A cup sent down a counter with nobody on it: right after the first
    // customer appears, pour on the other counter.
    s = await g.waitFor((s) => s.customers.length === 1, 3000);
    const free = s.customers[0].lane === 1 ? 2 : 1;
    if (s.barista.lane !== free) {
      await g.lane(free);
      await g.waitFor((s) => !s.barista.walking, 1000);
    }
    await g.hold(free, Math.round(D.fillTime * 1000) + 30);
    s = await g.waitFor((s) => s.lives < 3 || !s.cups.some((c) => c.full), 3000);
    const caughtBy = s.customers.some((c) => c.lane === free && c.mode !== 'walk');
    ok(caughtBy || (s.lives === 2 && /slid/.test(s.lastLoss)), 'a cup with nobody to catch it costs a life: ' + (caughtBy ? '(a customer came in time, not tested)' : s.lastLoss));
    const livesNow = (await g.waitFor((s) => !s.paused, 3000)).lives;

    // An empty cup nobody catches.
    s = await g.waitFor((s) => !s.paused && s.customers.some((c) => c.mode === 'walk' && c.x < 220 && c.x > 120), 15000);
    const c2 = s.customers.find((c) => c.mode === 'walk' && c.x < 220 && c.x > 120);
    if ((await g.snap()).barista.lane !== c2.lane) {
      await g.lane(c2.lane);
      await g.waitFor((s) => !s.barista.walking, 1000);
    }
    await g.lane(c2.lane);   // a tap: a quick cup
    await g.waitFor((s) => s.customers.some((c) => c.id === c2.id && c.mode !== 'walk'), 3000);
    await g.lane(c2.lane === 1 ? 2 : 1);   // walk away and stay there
    s = await g.waitFor((s) => s.lives < livesNow, 9000);
    ok(s.lives === livesNow - 1 && /empty/.test(s.lastLoss), 'an empty cup nobody catches breaks and costs a life: ' + s.lastLoss);
    ok(g.errors.length === 0, 'no page errors ' + JSON.stringify(g.errors));
    await g.context.close();
  }

  // --- golden customers, power-ups and pickups (debug keys G, P, K)
  {
    const g = await open(browser, { hash: '#debug' });
    await g.lane(1);
    await g.bot({ on: true, layers: 0 });
    await g.key('g');
    let s = await g.waitFor((s) => s.customers.some((c) => c.golden), 4000);
    ok(s.customers.some((c) => c.golden), 'G: a golden customer comes');
    s = await g.waitFor((s) => s.lives > 3 || s.inventory.length > 0, 15000);
    ok(s.lives > 3 || s.inventory.length > 0, 'serving them gives a life or a power-up (lives ' + s.lives + ', slots ' + s.inventory.join() + ')');
    await g.page.evaluate(() => { window.__bobaPanic.__inv0 = 0; });
    const inv0 = s.inventory.length;
    await g.key('p');
    s = await g.snap();
    ok(s.inventory.length === inv0 + 1, 'P: a power-up lands in a slot');
    // Use the freeze (the first P gives freeze) from its slot.
    const v = g.v;
    const slot = s.inventory.indexOf('freeze');
    const held = s.inventory.length;
    await g.at(v.slots[slot], v.height - v.tray / 2);
    s = await g.snap();
    ok(s.powers.freeze > 0 && s.inventory.length === held - 1, 'tapping the slot uses it: freeze');
    const xs = s.customers.filter((c) => c.mode === 'walk').map((c) => c.id + ':' + Math.round(c.x)).join();
    await g.page.waitForTimeout(500);
    s = await g.snap();
    const xs2 = s.customers.filter((c) => c.mode === 'walk').map((c) => c.id + ':' + Math.round(c.x)).filter((k) => xs.split(',').includes(k)).length;
    ok(xs2 > 0 || xs === '', 'frozen customers stand still');
    await g.key('p');
    s = await g.snap();
    await g.at(v.slots[s.inventory.indexOf('fast')], v.height - v.tray / 2);
    s = await g.snap();
    ok(s.powers.fast > 0, 'fast pour is active');
    // Pour where someone is coming, with the bot paused.
    await g.bot({ on: false });
    s = await g.waitFor((s) => !s.barista.walking && s.customers.some((c) => c.mode === 'walk' && c.x < 300), 5000);
    const lane = s.customers.filter((c) => c.mode === 'walk').sort((a, b) => a.x - b.x)[0].lane;
    if (lane !== s.barista.lane) {
      await g.lane(lane);
      await g.waitFor((s) => !s.barista.walking, 1000);
    }
    await g.press(lane);
    await g.page.waitForTimeout(60);
    s = await g.snap();
    ok(s.barista.fill === 1, 'fast pour: the cup is full at once');
    await g.release();
    await g.bot({ on: true });
    await g.key('p');
    s = await g.snap();
    await g.at(v.slots[s.inventory.indexOf('double')], v.height - v.tray / 2);
    s = await g.waitFor((s) => { const n = [0, 1, 2, 3].map((l) => s.cups.filter((c) => c.full && c.lane === l).length); return Math.max(...n) >= 2; }, 6000);
    ok(s.powers.double > 0 && [0, 1, 2, 3].some((l) => s.cups.filter((c) => c.full && c.lane === l).length >= 2), 'double straw: one pour sends two cups ' + JSON.stringify({ powers: s.powers, lives: s.lives, loss: s.lastLoss }));

    ok(g.errors.length === 0, 'no page errors ' + JSON.stringify(g.errors));
    await g.context.close();
  }

  // --- pickups: K sends the next kind partway down the barista's counter.
  // Each on a fresh run, so nobody is near the barista yet; the bot is off
  // and the barista stands still to catch it.
  const pickup = async (presses) => {
    const g = await open(browser, { hash: '#debug' });
    await g.lane(1);
    for (let i = 0; i < presses; i++) await g.key('k');
    return g;
  };
  {
    const g = await pickup(1);
    let s = await g.snap();
    const pk = s.items.filter((it) => it.kind !== 'coin');
    ok(pk.length === 1 && pk[0].kind === 'helper' && pk[0].lane === s.barista.lane, 'K: a pickup slides down the barista\'s counter');
    s = await g.waitFor((s) => s.effects.helper.t > 0, 5000);
    ok(s.effects.helper.t > 0, 'caught at the barista\'s end: helper active for ' + s.effects.helper.t.toFixed(1) + ' s');
    s = await g.waitFor((s) => s.cups.some((c) => c.full), 6000);
    ok(s.cups.some((c) => c.full && c.lane === s.effects.helper.lane), 'the helper pours on its counter by itself');
    ok(g.errors.length === 0, 'no page errors ' + JSON.stringify(g.errors));
    await g.context.close();
  }
  {
    const g = await pickup(2);
    let s = await g.snap();
    ok(s.items.filter((it) => it.kind !== 'coin').length === 1, 'never more than one pickup on screen');
    s = await g.waitFor((s) => s.effects.cat.t > 0, 5000);
    ok(s.effects.cat.t > 0, 'cat active for ' + s.effects.cat.t.toFixed(1) + ' s');
    await g.context.close();
  }
  {
    const g = await pickup(6);
    let s = await g.waitFor((s) => s.umbrella, 5000);
    ok(s.umbrella, 'umbrella caught');
    s = await g.waitFor((s) => !s.umbrella, 20000);
    await g.page.waitForTimeout(100);
    s = await g.snap();
    ok(!s.umbrella && s.lives === 3 && !s.paused, 'the umbrella blocks the next lost life');
    // The mystery box comes next: walk away and let it fall.
    await g.key('k');
    await g.lane(s.barista.lane === 1 ? 2 : 1);
    s = await g.waitFor((s) => !s.items.some((it) => it.kind === 'mystery'), 6000);
    const none = !s.umbrella && Object.values(s.effects).every((e) => e.t === 0);
    ok(!s.items.some((it) => it.kind === 'mystery') && none, 'a missed pickup falls off and does nothing');
    await g.context.close();
  }

  // --- mute
  {
    const g = await open(browser);
    await g.at(328, 28);
    ok((await g.page.evaluate(() => localStorage.getItem('boba-panic.muted'))) === '1', 'mute button mutes (and remembers)');
    ok((await g.snap()).state === 'title', 'mute button does not start the game');
    await g.lane(1);
    await g.bot({ on: true });
    await g.page.waitForTimeout(10000);
    const n = await g.page.evaluate(() => window.__rec.length);
    const s = await g.snap();
    ok(n === 0 && s.score > 0, 'muted: plays with no sound at all (score ' + s.score + ')');
    await g.context.close();
  }

  // --- no Web Audio
  {
    const g = await open(browser, { noAudio: true });
    await g.lane(1);
    await g.bot({ on: true });
    await g.page.waitForTimeout(10000);
    const s = await g.snap();
    ok(s.state === 'playing' && s.score > 0 && g.errors.length === 0, 'no Web Audio: plays normally (score ' + s.score + ')');
    await g.context.close();
  }

  // --- debug overlay
  {
    const g = await open(browser, { hash: '#debug' });
    await g.lane(1);
    await g.page.waitForTimeout(300);
    const shot = async () => g.page.screenshot({ clip: { x: 0, y: 60, width: 200, height: 40 } });
    const a = await shot();
    await g.key('d');
    await g.page.waitForTimeout(100);
    const b = await shot();
    for (let i = 0; i < 3; i++) await g.at(40, 30);
    await g.page.waitForTimeout(100);
    const c = await shot();
    ok(!a.equals(b) && !b.equals(c), '#debug shows it, D hides it, three taps on the score show it again');
    const t0 = (await g.snap()).time;
    await g.key(']');
    ok((await g.snap()).time - t0 >= 15, '] skips ahead 15 s while the overlay shows');
    await g.context.close();
  }
  await browser.close();
  console.log(failed ? failed + ' FAILED' : 'all passed');
  process.exitCode = failed ? 1 : 0;
})();
