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
- Customers walk along the counters toward the player.
- Tap a counter to slide a boba cup down it.
- Game over if a customer reaches the end of a counter.
- Game over if a cup slides off with no one to catch it.
- Endless mode: customer speed and spawn rate increase gradually.
- Show the score and the best score.
- Instant restart with one tap: a tap restarts at any moment after game over,
  with no delay or guard, even while the game-over effects are still playing.

### Combo

- Consecutive serves build a combo counter.
- The combo raises a score multiplier, shown on screen.
- A miss resets the combo.

### Game feel

- On a successful serve: the customer does a quick squash-and-stretch bounce,
  the points pop up as floating "+1" text, and there is a small particle burst.
- On game over: brief slow motion, screen shake, and the cup splashes.
- Haptic vibration on serve and on fail where the browser supports it.
- Effects never delay input.

### Sound

- Web Audio API only: every sound is synthesized, no audio files.
- Each consecutive successful serve plays a short "plop" one note higher on a
  major scale; a miss resets the pitch.
- A funny splat on game over.
- A simple looping background beat whose tempo rises with the difficulty.
- A mute button.
- The game must play fully without sound: muted, before the first tap, or in a
  browser without Web Audio. Nothing in the game may depend on audio.

### Difficulty

- Every value that makes the game harder lives in the one `DIFFICULTY` object
  at the top of the script: customer speed, spawn interval, cup speed, how fast
  each ramps up, when counters open, and the mascot mood thresholds. Do not
  scatter difficulty numbers elsewhere. Keep it a single object literal: the
  simulator patches it by finding `const DIFFICULTY = {`.
- Target: a new player survives 30-60 s on the first try, an experienced one
  2-3 minutes.
- Check changes with the simulator before and after:
  `node boba-panic/tools/tune.js 400` runs the real game script headless with
  two simulated players (`new` and `pro` in `tools/sim.js`) and prints the
  median survival time of each. Last tuning: new about 55 s, pro about 150 s.
  The simulated players are assumptions (reaction time, tap speed, slip rate),
  not measurements: real play-testing overrides them.
- `node boba-panic/tools/tune.js 200 '{}' '{"err":0}'` shows where the ramp
  alone ends a run for players who never slip (now about 140 s and 220 s), so
  that long runs end through pressure, not only through random slips.

### Debug overlay

- Hidden overlay with elapsed time, difficulty level, customer speed, spawn
  rate, cup speed, open counters, mood and fps.
- Open it with `#debug` in the URL, the D key, or three quick taps on the
  score. While it shows, `]` skips 15 s ahead.
- `window.__bobaPanic.snapshot()` is a read-only view of the game state used
  by the tools. It must never change the game.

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
- Sliding cups use the 4 tea colours, one per counter.
- Keep the background nearly empty so characters and cups stay readable at speed.
- Keep 60 fps on mobile. `tools/regress.js` covers behaviour; for speed, check
  frame times with Chromium's CPU throttling. The canvas is capped at 2x pixel
  density and the static background is cached for this reason.

### Testing

- `node boba-panic/tools/regress.js` (needs Playwright) plays the game in
  headless Chromium and checks the rules, counters, combo sound, haptics, mute,
  play without Web Audio and the debug overlay.

### Constraints

- All text in English: in-game text, code, comments and documentation.
- An original game: do not copy the name, characters, art, music or levels of an existing game.
