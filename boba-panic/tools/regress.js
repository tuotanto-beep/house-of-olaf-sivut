// End-to-end check of the game in headless Chromium (needs Playwright):
// rules, counters, combo sound, haptics, mute, no Web Audio, debug overlay.
// usage: node regress.js   -> one PASS/FAIL line per check, about a minute
const path = require('path');
const { chromium, devices } = require('playwright');
const URL = 'file://' + path.resolve(__dirname, '..', 'index.html');
const ok = (cond, msg) => console.log((cond ? 'PASS ' : 'FAIL ') + msg);

async function open(browser, { hash = '', noAudio = false } = {}) {
  const context = await browser.newContext({ ...devices['Pixel 7'] });
  const page = await context.newPage();
  const errors = [];
  page.on('pageerror', (e) => errors.push(String(e)));
  page.on('console', (m) => { if (m.type() === 'error') errors.push(m.text()); });
  await page.addInitScript((noAudio) => {
    window.__vib = [];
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
  const v = await page.evaluate(() => window.__bobaPanic.view());
  const r = await page.evaluate(() => { const b = document.getElementById('game').getBoundingClientRect(); return { x: b.x, y: b.y, w: b.width, h: b.height }; });
  const at = (vx, vy) => page.touchscreen.tap(r.x + vx * r.w / v.width, r.y + vy * r.h / v.height);
  const lane = (i) => at(216, v.playTop + (i + 0.5) * v.laneH);
  const snap = () => page.evaluate(() => window.__bobaPanic.snapshot());
  // In-page bot: serves every customer once it is on screen; can be paused.
  const bot = (on) => page.evaluate((on) => {
    window.__botOn = on;
    if (window.__botStarted) return;
    window.__botStarted = true;
    const sent = new Set();
    const c = document.getElementById('game');
    (function loop() {
      const s = window.__bobaPanic.snapshot();
      if (window.__botOn && s.state === 'playing') {
        for (const k of s.customers) if (!sent.has(k.id) && k.x < 200) {
          sent.add(k.id);
          const v = window.__bobaPanic.view(), b = c.getBoundingClientRect();
          window.dispatchEvent(new PointerEvent('pointerdown', { clientX: b.left + b.width * 0.6, clientY: b.top + (v.playTop + (k.lane + 0.5) * v.laneH) * b.height / v.height, pointerType: 'touch' }));
        }
      }
      requestAnimationFrame(loop);
    })();
  }, on);
  const waitFor = async (fn, ms) => { const t = Date.now(); while (Date.now() - t < ms) { const s = await snap(); if (fn(s)) return s; await page.waitForTimeout(25); } return snap(); };
  return { page, context, errors, at, lane, snap, bot, waitFor, v };
}

(async () => {
  const browser = await chromium.launch();

  // --- core rules, counters, combo, sound, restart
  {
    const g = await open(browser);
    let s = await g.snap();
    ok(s.state === 'title' && s.openCount === 2 && s.open.join() === 'false,true,true,false', 'title: counters 2 and 3 open, 1 and 4 closed');
    await g.lane(1);
    s = await g.snap();
    ok(s.state === 'playing', 'one tap starts');
    await g.lane(0);   // closed counter
    await g.page.waitForTimeout(100);
    s = await g.snap();
    ok(s.state === 'playing' && s.cups.length === 0, 'tap on a closed counter throws nothing and does not end the run');
    await g.bot(true);
    s = await g.waitFor((s) => s.openCount >= 3, 40000);
    ok(s.openCount === 3 && s.score >= 10 && s.open[3], '3rd counter (bottom) opens at score 10 (score ' + s.score + ')');
    s = await g.waitFor((s) => s.openCount >= 4, 60000);
    ok(s.openCount === 4 && s.score >= 40 && s.open[0], '4th counter (top) opens at score 40 (score ' + s.score + ')');
    const rec = await g.page.evaluate(() => ({ rec: window.__rec, state: window.__ctx && window.__ctx.state }));
    const semis = rec.rec.filter((r) => r.type === 'sine' && r.v > 250).map((r) => Math.round(12 * Math.log2(r.v / 261.63)));
    ok(rec.state === 'running' && semis.slice(0, 8).join() === '0,2,4,5,7,9,11,12', 'plops climb a major scale: ' + semis.slice(0, 10).join(' '));
    ok((await g.page.evaluate(() => window.__vib.filter((p) => p === 15).length)) >= 10, 'vibrates on serves');
    await g.bot(false);
    s = await g.waitFor((s) => s.state === 'over', 20000);
    ok(s.state === 'over' && /end/.test(s.reason), 'customer reaching the end ends the run: ' + s.reason);
    const best = await g.page.evaluate(() => localStorage.getItem('boba-panic.best'));
    ok(+best === s.score && s.score > 0, 'best score saved (' + best + ')');
    ok((await g.page.evaluate(() => JSON.stringify(window.__vib.slice(-1)))) === '[[80,50,160]]', 'vibrates on fail');
    await g.page.waitForTimeout(50);
    await g.lane(2);   // restart during slow motion
    s = await g.snap();
    ok(s.state === 'playing' && s.score === 0 && s.openCount === 2, 'one tap restarts instantly, back to 2 counters');
    // Right after a customer appears, the next one is ~2 s away: throw into the other counter.
    const now = await g.waitFor((s) => s.customers.length === 1, 3000);
    const empty = [1, 2].find((i) => !now.customers.some((c) => c.lane === i));
    await g.lane(empty);   // a counter with nobody on it: the cup slides off
    s = await g.waitFor((s) => s.state === 'over', 3000);
    ok(s.state === 'over' && /cup/.test(s.reason), 'a cup with nobody to catch it ends the run: ' + s.reason);
    const tail = await g.page.evaluate(() => window.__rec.slice(-2));
    const pitch = tail.filter((r) => r.type === 'sawtooth').length;
    ok(pitch === 1 && Math.round(tail[1].v) === 700, 'game over plays the splat');
    ok(g.errors.length === 0, 'no page errors ' + JSON.stringify(g.errors));
    await g.context.close();
  }

  // --- mute
  {
    const g = await open(browser);
    await g.at(252, 28);
    ok((await g.page.evaluate(() => localStorage.getItem('boba-panic.muted'))) === '1', 'mute button mutes (and remembers)');
    ok((await g.snap()).state === 'title', 'mute button does not start the game');
    await g.lane(1);
    await g.bot(true);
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
    await g.bot(true);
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
    await g.page.keyboard.press('d');
    await g.page.waitForTimeout(100);
    const b = await shot();
    for (let i = 0; i < 3; i++) await g.at(40, 30);
    await g.page.waitForTimeout(100);
    const c = await shot();
    ok(!a.equals(b) && !b.equals(c), '#debug shows it, D hides it, three taps on the score show it again');
    const t0 = (await g.snap()).time;
    await g.page.keyboard.press(']');
    ok((await g.snap()).time - t0 >= 15, '] skips ahead 15 s while the overlay shows');
    await g.context.close();
  }
  await browser.close();
})();
