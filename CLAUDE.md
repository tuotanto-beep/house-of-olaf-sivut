# CLAUDE.md

## Boba Panic (`boba-panic/`)

These rules apply to the Boba Panic game in `boba-panic/`. The rest of this
repository is the House of Olaf website (in Finnish) and is not affected by them.

### What it is

- A mobile web game called **Boba Panic**.
- Portrait orientation, one-thumb play.
- HTML5 canvas, no backend. No build step: the whole game is `boba-panic/index.html`.
- The game is not part of the published website: keep it out of `site/`.

### Game rules

- Core loop inspired by classic bar-serving arcade games.
- 4 horizontal counters.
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
- Effects use grey boxes and text only, and never delay input.

### Constraints

- All text in English: in-game text, code, comments and documentation.
- Plain grey boxes for now: no art and no sound.
- An original game: do not copy the name, characters, art, music or levels of an existing game.
