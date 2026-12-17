# CLAUDE.md

## Boba Panic (`boba-panic/`)

These rules apply to the Boba Panic game in `boba-panic/`. The rest of this
repository is the House of Olaf website (in Finnish) and is not affected by them.

### What it is

- A mobile web game called **Boba Panic**.
- Portrait orientation, one-thumb play.
- HTML5 canvas, no backend. No build step: the whole game is `boba-panic/index.html`.
- The game is not part of the published website: keep it out of `site/`.
- Developer tools (not part of the game) are in `boba-panic/tools/`.

### Game rules

- Core loop inspired by classic bar-serving arcade games.
- 4 horizontal counters. A run starts with 2 open; the 3rd and 4th open as
  the score grows. Taps on a closed counter do nothing.
- The barista (the mascot) stands at the end of one counter at a time and can
  only serve that counter. Tapping another counter walks the barista there:
  a short, visible walk, longer for counters further away.
- Moving and serving are separate. A tap on another counter always only
  walks the barista there, one tap, never a drink (even if held). Then a tap
  at the barista's own counter sends a quick cup at once (open, half full).
  Holding there fills the cup (shown filling up): let go once it is full for a
  better boba with a dome lid, worth more points; keep holding for toppings.
  The longer serve is optional, the quick send must always stay: without it
  the game is too hard. Letting go before full sends a quick cup; nothing is
  wasted. Config switches: `quickCup` off makes letting go early waste the cup;
  `sendOnArrival` on makes a tap on another counter also send a cup on arrival
  (the user did not want that).
- Thumb pad: buttons at the bottom, one per counter, work exactly like
  tapping the counters, so the thumb can stay low and not hide the customers.
- Customers walk along the counters toward the barista. A served customer
  slides back toward the door while drinking. Pushed out of the door, they
  leave happily for bonus points (and sometimes a coin). Otherwise they finish,
  send the empty cup sliding back and walk forward again.
- Empty cups must be caught: the barista must be at that counter's end, or
  walk past it, while the cup teeters on the edge (with a countdown ring);
  otherwise it breaks. Catching them was too hard in play-testing, so the
  teeter is long.
- 3 lives, shown as cup icons. A life is lost when a customer reaches the
  barista's end, a full cup slides off with nobody to catch it, or an empty cup
  breaks. Losing a life clears the counters after a short pause; losing the
  last one ends the run.
- Endless mode: customer speed and spawn rate increase gradually.
- Show the score and the best score.
- Instant restart with one tap: a tap restarts at any moment after game over,
  with no delay or guard, even while the game-over effects are still playing.

### Combo and risk-reward

- Consecutive serves build a combo counter; the combo raises a score
  multiplier, shown on screen. Any mistake (a lost life, a wasted cup) resets
  the combo, the topping bonus and the combo meter.
- Full cups score `fullBonus` times a quick cup and fill the meter more.
- Toppings: holding on after the cup is full adds layers (pearls, then jelly,
  then cream). Each layer served adds to the multiplier until the next mistake.
- Some customers want a topping, shown in a speech bubble: a cup whose top
  layer matches scores double.
- Perfect pour: letting go within a short window after the cup fills (or a
  layer lands) flashes the cup and plays a special sound.
- Combo meter (bottom tray): fills with serves, more for perfect and topped
  ones. A full meter gives a life, up to a maximum (points at the maximum).
- Golden customers: rare, glowing, faster; serving one gives a life or a
  random power-up.
- Power-ups wait in slots in the bottom tray and are used by tapping them:
  freeze (customers stop, nobody new comes), fast pour (instant fills), double
  straw (every pour sends two cups). Extra cups nobody needed cost nothing.
- Pickups slide down a counter toward the barista, faster than customers walk.
  Caught only by standing at that counter's end; a missed one falls off with no
  penalty. At most one on screen, none at the start, more likely as the
  difficulty rises. They glow and spin. Kinds: helper barista (pours and
  catches empties on its counter), cat (catches empties on its counter),
  musician (customers on its counter walk slower), star straw (every pour is
  perfect), magnet (coins and empties from any counter come to the barista),
  umbrella (blocks the next lost life), mystery box (a random pickup, or now
  and then a short speed-up instead).
- Coins: tips left by customers pushed out of the door; they slide back and
  are caught like pickups, for points.
- Active power-ups and pickups show just above the bottom tray as icons with
  a ring that shrinks with the time left.

### Game feel

- On a successful serve: the customer does a quick squash-and-stretch bounce,
  the points pop up as floating "+N" text, and there is a small particle burst.
- On a lost life and on game over: slow motion, screen shake, the cup splashes.
- Haptic vibration on serve and on fail where the browser supports it.
- Effects never delay input.

### Sound

- Web Audio API only: every sound is synthesized, no audio files.
- Each consecutive successful serve plays a short "plop" one note higher on a
  major scale; a miss resets the pitch.
- A funny splat when a life is lost and on game over.
- Small sounds for a caught empty cup, topping layers, a perfect pour and a
  life or power-up gained.
- A simple looping background beat whose tempo rises with the difficulty.
- A mute button.
- The game must play fully without sound: muted, before the first tap, or in a
  browser without Web Audio. Nothing in the game may depend on audio.

### Difficulty

- Every value that makes the game harder (or easier) lives in the one
  `DIFFICULTY` object at the top of the script: customer speed, spawn
  interval, cup speeds, drinking time, fill, topping and walking times, push
  back, lives, how fast each ramps up, when counters open, the mascot mood
  thresholds, and every chance and value of the risk-reward features
  (toppings, wishes, perfect window, meter, golden customers, power-ups,
  pickups, coins). Do not scatter these numbers elsewhere. Keep it a single
  object literal: the simulator patches it by finding `const DIFFICULTY = {`.
- Target: a new player survives 30-60 s on the first try, an experienced one
  2-3 minutes.
- Check changes with the simulator before and after:
  `node boba-panic/tools/tune.js 400` runs the real game script headless with
  two simulated players (`new` and `pro` in `tools/sim.js`) and prints the
  median survival time of each, what cost their lives and how much they used
  the risk-reward features. Last tuning: new about 105 s, pro about 225 s.
  These are above the target on purpose: real play-testing found the game
  too hard twice (new 60 s with every cup held, then new 95 s with
  hard-to-catch empties), so the simulated new player is much better than a
  real first-time player. The simulated pro only holds for full cups and
  toppings when nobody else is waiting.
  The simulated players are assumptions (reaction time, hold timing, slip
  rate, how often they miss a returning cup), not measurements: real
  play-testing overrides them.
- `node boba-panic/tools/tune.js 200 '{}' '{"err":0,"emptyMiss":0}'` shows where
  the ramp alone ends a run for players who never slip, so that long runs end
  through pressure, not only through random slips.

### Debug overlay

- Hidden overlay with elapsed time, difficulty level, customer speed, spawn
  rate, cup and empty-cup speed, drinking and serving timings, the barista's
  state, open counters, what is on the counters, lives, meter, multiplier,
  active power-ups and pickups, mood and fps.
- Open it with `#debug` in the URL, the D key, or three quick taps on the
  score. While it shows: `]` skips 15 s ahead, G makes the next customer
  golden, P adds a power-up, K sends the next kind of pickup partway down the
  barista's counter.
- `window.__bobaPanic.snapshot()` is a read-only view of the game state used
  by the tools, and `config()` a copy of `DIFFICULTY`. Neither may change the
  game.

### Art

- SVG drawn in code, no image files and no sprite sheets. Each pose is a small
  SVG built by a function, rasterized once per screen size; all motion is done
  with canvas transforms: squash-and-stretch, bounce, wobble.
- Style: cute, flat, round shapes, thick dark brown outlines (#4A2C1A, 3px),
  big eyes with a white highlight, pink cheeks.
- Palette: milk tea #E8B98A, taro #B79AE0, matcha #8FD18A, strawberry #F58FB0,
  cream #FFF3DC, background #FFF8EC.
- Mascot: a chubby boba cup with a dome lid, pink rim, green straw, tapioca
  pearls at the bottom and tiny stick arms. It stands at the serving end and has
  4 moods tied to the game state: calm (start), worried (mid difficulty), panic
  (high difficulty: wide white eyes, arms up, sweat drops, slight wobble) and
  game over (X eyes, tilted, spilled tea puddle).
- The mascot follows the reference design `boba-panic/design/mascot-moods-v2.svg`
  (clear cup with a visible tea level, light pink dome #FFE3EC, straw #7BC47F,
  curved stick arms, blue sweat drops #8AD0F0; panic leans left, game over leans
  right and the tea level drops). The code draws it in the design's own
  coordinates and scales it to the game, widening outlines to stay 3 px.
- Customers: 6 round animal heads (frog, bunny, panda, cat, pig, koala), each
  with 3 expressions: waiting, impatient (near the end of the counter) and
  happy (when served).
- Sliding cups use the 4 tea colours, one per counter; empty cups are white.
  Toppings, wish bubbles, power-up and pickup icons are small SVGs too.
- Keep the background nearly empty so characters and cups stay readable at speed.
- Keep 60 fps on mobile. `tools/regress.js` covers behaviour; for speed, check
  frame times with Chromium's CPU throttling. The canvas is capped at 2x pixel
  density and the static background is cached for this reason.

### Testing

- `node boba-panic/tools/regress.js` (needs Playwright) plays the game in
  headless Chromium and checks the barista, serving, empty cups, lives,
  counters, combo sound, toppings, perfect pours, golden customers, power-ups,
  pickups, haptics, mute, play without Web Audio and the debug overlay.

### Constraints

- All text in English: in-game text, code, comments and documentation.
- An original game: do not copy the name, characters, art, music or levels of an existing game.
