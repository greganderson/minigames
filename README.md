# Tiny Terminal Games

A collection of small terminal games.

Two dependency-free games for a quiet terminal break:

- **Glowgrid** — endlessly generated Lights Out puzzles.
- **Moonwell** — a cozy clicker about filling a moonlit well.
- **Switchyard** — generated signal-routing puzzles with satisfyingly chunky levers.
- **Snackfall** — a real-time snack-catching arcade game.
- **Boolsmith** — match truth tables with Boolean expressions.

## Boolsmith

Study a generated truth table and choose which of four expressions produces the
same output. Expressions use `¬` (NOT), `∧` (AND), `∨` (OR), and `⊕` (XOR).
Wrong answers include a concrete counterexample so you can see exactly why they
failed.

```sh
./boolsmith.py
```

| Key | Action |
| --- | --- |
| 1–4 | Choose an expression |
| Up/down or W/S | Move between expressions |
| Enter | Submit the selected expression |
| H | Eliminate one wrong expression |
| M | Return to the difficulty menu |
| Q or Escape | Quit |

## Snackfall

Slide a basket beneath falling treats, build combos, grab golden snacks and
umbrellas, and avoid the spicy surprises. The sky gets faster every 250 points.

```sh
./snackfall.py
```

| Key | Action |
| --- | --- |
| Left/right or A/D | Move the basket |
| Space | Dash in the last direction moved |
| P | Pause or resume |
| M | Return to the difficulty menu |
| Q or Escape | Quit |

The falling items are `*` snacks, `$` golden snacks, `+` umbrellas, and `!`
hazards. Umbrellas shield you from one hazard each.

## Moonwell

Tap for glow, spend it on automatic glow-makers, catch occasional falling stars,
and eventually greet the dawn to trade a run for permanent bonuses. Progress is
saved automatically, including up to eight hours of half-speed offline production.

```sh
./moonwell.py
```

Moonwell saves to `~/.local/share/moonwell/save.json` by default. Use `--no-save`
for an ephemeral run, or `--save-file PATH` to choose another location.

| Key | Action |
| --- | --- |
| Space or Enter | Gather glow |
| 1–5 | Buy a glow-maker |
| B | Cycle buy amount through 1, 10, and maximum |
| T | Improve tap strength |
| F | Catch a falling star while one is visible |
| D | Greet the dawn once it becomes available |
| S | Save immediately |
| ? | Show help |
| Q or Escape | Save and quit |

## Switchyard

You are alone in a tiny rail signal box. Each lever flips a visible group of
signal lamps; throw the right combination until the current signal board matches
the requested one. Every generated wiring layout has exactly one solution.

```sh
./switchyard.py
```

Replay a particular board using the seed displayed while playing:

```sh
./switchyard.py --difficulty tangled --seed 314159
```

| Key | Action |
| --- | --- |
| Left/right or A/D | Select a lever |
| Space or Enter | Throw the selected lever |
| 1–8 | Throw that numbered lever directly |
| U or Backspace | Undo the last throw |
| H | Highlight one useful lever |
| R | Reset all levers |
| N | Generate a new puzzle |
| M or Escape | Return to the difficulty menu |
| Q | Quit |

## Glowgrid

Glowgrid is a small, endless terminal puzzle. Flip a tile and it also flips its
neighbors. Turn every glowing tile off, enjoy the tiny victory, and roll straight
into another generated puzzle.

Every board is generated from valid moves, so every puzzle is solvable. There are
no timers to beat, lives to lose, dependencies to install, or save files to manage.

### Play

Python 3.10 or newer is recommended.

```sh
python3 glowgrid.py
```

You can jump directly into a difficulty or replay a seed shown in the game header:

```sh
python3 glowgrid.py --difficulty classic
python3 glowgrid.py --difficulty classic --seed 8675309
```

### Controls

| Key | Action |
| --- | --- |
| Arrow keys or WASD | Move the cursor |
| Space or Enter | Flip a tile and its neighbors |
| U or Backspace | Undo the last flip |
| H | Highlight one useful next move |
| R | Restart the current puzzle |
| N | Generate a new puzzle |
| M or Escape | Return to the difficulty menu |
| Q | Quit |

The cursor wraps around the edges, which makes one-handed play a little easier.

## Tests

```sh
python3 -m unittest discover -s tests -v
```
