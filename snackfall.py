#!/usr/bin/env python3
"""Snackfall: a tiny real-time catching game for the terminal."""

from __future__ import annotations

import argparse
import curses
import random
import time
from dataclasses import dataclass
from typing import Iterable


MIN_WIDTH = 50
MIN_HEIGHT = 18


@dataclass(frozen=True)
class Difficulty:
    name: str
    lives: int
    spawn_interval: float
    fall_speed: float
    hazard_bias: float
    description: str
    color_pair: int


DIFFICULTIES = (
    Difficulty("Mellow", 4, 0.88, 4.2, 0.75, "roomy basket weather", 1),
    Difficulty("Zippy", 3, 0.67, 5.3, 1.0, "the tasty middle lane", 2),
    Difficulty("Mayhem", 2, 0.48, 6.4, 1.35, "snacks with consequences", 3),
)


@dataclass(frozen=True)
class ThingType:
    name: str
    glyph: str
    points: int
    speed_multiplier: float
    color_pair: int


THING_TYPES = {
    "snack": ThingType("snack", "*", 10, 1.0, 1),
    "gold": ThingType("golden snack", "$", 35, 0.92, 2),
    "hazard": ThingType("spicy surprise", "!", 0, 1.12, 5),
    "shield": ThingType("umbrella", "+", 5, 0.88, 4),
}


@dataclass
class FallingThing:
    kind: str
    column: int
    row: float
    speed: float


class SnackfallEngine:
    """Pure game state; rendering and keyboard input live in SnackfallApp."""

    def __init__(self, width: int, height: int, difficulty: Difficulty, seed: int) -> None:
        self.difficulty = difficulty
        self.seed = seed
        self.random = random.Random(seed)
        self.width = max(MIN_WIDTH, width)
        self.height = max(MIN_HEIGHT, height)
        self.catch_row = self.height - 4
        self.player_column = self.width // 2
        self.last_direction = 1
        self.falling: list[FallingThing] = []
        self.score = 0
        self.combo = 0
        self.best_combo = 0
        self.level = 1
        self.lives = difficulty.lives
        self.shields = 0
        self.caught = 0
        self.missed = 0
        self.hazards_blocked = 0
        self.game_over = False
        self.spawn_timer = 0.45
        self.message = "The sky smells faintly of cookies."

    @property
    def combo_multiplier(self) -> int:
        return 1 + self.combo // 5

    @property
    def spawn_interval(self) -> float:
        return max(0.24, self.difficulty.spawn_interval * (0.93 ** (self.level - 1)))

    @property
    def fall_speed(self) -> float:
        return self.difficulty.fall_speed + (self.level - 1) * 0.24

    def resize(self, width: int, height: int) -> None:
        self.width = max(MIN_WIDTH, width)
        self.height = max(MIN_HEIGHT, height)
        self.catch_row = self.height - 4
        self.player_column = min(max(3, self.player_column), self.width - 4)

    def move(self, direction: int) -> None:
        if direction == 0:
            return
        self.last_direction = 1 if direction > 0 else -1
        self.player_column = min(
            self.width - 4,
            max(3, self.player_column + self.last_direction * 2),
        )

    def dash(self) -> None:
        self.player_column = min(
            self.width - 4,
            max(3, self.player_column + self.last_direction * 6),
        )

    def choose_kind(self) -> str:
        hazard_weight = min(30.0, (12.0 + self.level * 1.3) * self.difficulty.hazard_bias)
        return self.random.choices(
            ("snack", "gold", "hazard", "shield"),
            weights=(72.0, 8.0, hazard_weight, 5.0),
            k=1,
        )[0]

    def spawn_thing(
        self,
        kind: str | None = None,
        column: int | None = None,
        speed: float | None = None,
    ) -> FallingThing:
        kind = kind or self.choose_kind()
        thing_type = THING_TYPES[kind]
        column = column if column is not None else self.random.randint(2, self.width - 3)
        speed = speed if speed is not None else (
            self.fall_speed
            * thing_type.speed_multiplier
            * self.random.uniform(0.88, 1.14)
        )
        thing = FallingThing(kind, column, 3.0, speed)
        self.falling.append(thing)
        return thing

    def advance(self, seconds: float) -> None:
        if self.game_over:
            return
        seconds = max(0.0, seconds)
        survivors: list[FallingThing] = []
        for thing in self.falling:
            thing.row += thing.speed * seconds
            if thing.row >= self.catch_row:
                if abs(thing.column - self.player_column) <= 2:
                    self._catch(thing)
                else:
                    self._miss(thing)
            else:
                survivors.append(thing)
        self.falling = survivors

        old_level = self.level
        self.level = 1 + self.score // 250
        if self.level > old_level:
            self.message = f"Level {self.level}! The snack weather is picking up."

        self.spawn_timer -= seconds
        while self.spawn_timer <= 0 and not self.game_over:
            self.spawn_thing()
            jitter = self.random.uniform(0.82, 1.16)
            self.spawn_timer += self.spawn_interval * jitter

    def _catch(self, thing: FallingThing) -> None:
        thing_type = THING_TYPES[thing.kind]
        if thing.kind in ("snack", "gold"):
            self.combo += 1
            self.best_combo = max(self.best_combo, self.combo)
            points = thing_type.points * self.combo_multiplier
            self.score += points
            self.caught += 1
            self.message = f"Caught a {thing_type.name}! +{points}"
            if self.combo and self.combo % 5 == 0:
                self.message += f"  Combo ×{self.combo_multiplier}!"
            return

        if thing.kind == "shield":
            self.shields = min(3, self.shields + 1)
            self.score += thing_type.points
            self.caught += 1
            self.message = f"Umbrella ready. {self.shields} shield{'s' if self.shields != 1 else ''} tucked in."
            return

        if self.shields:
            self.shields -= 1
            self.hazards_blocked += 1
            self.message = "Pffft! An umbrella bounced the spicy surprise away."
            return

        self.lives -= 1
        self.combo = 0
        if self.lives <= 0:
            self.game_over = True
            self.message = "Too spicy! The basket has retired for the evening."
        else:
            self.message = f"Ouch—spicy surprise! {self.lives} heart{'s' if self.lives != 1 else ''} left."

    def _miss(self, thing: FallingThing) -> None:
        if thing.kind in ("snack", "gold"):
            had_combo = self.combo > 0
            self.combo = 0
            self.missed += 1
            if had_combo:
                self.message = "A snack escaped. The combo starts over."


@dataclass
class Session:
    games: int = 0
    best_score: int = 0
    best_combo: int = 0

    def record(self, engine: SnackfallEngine) -> None:
        self.games += 1
        self.best_score = max(self.best_score, engine.score)
        self.best_combo = max(self.best_combo, engine.best_combo)


class SnackfallApp:
    def __init__(
        self,
        screen: "curses._CursesWindow",
        starting_difficulty: Difficulty | None,
        seed: int | None,
    ) -> None:
        self.screen = screen
        self.starting_difficulty = starting_difficulty
        self.first_seed = seed if seed is not None else random.SystemRandom().getrandbits(32)
        self.seed_stream = random.Random(self.first_seed)
        self.first_game = True
        self.session = Session()
        self._configure_terminal()

    def _configure_terminal(self) -> None:
        self.screen.keypad(True)
        self.screen.timeout(33)
        try:
            curses.curs_set(0)
        except curses.error:
            pass
        if curses.has_colors():
            curses.start_color()
            try:
                curses.use_default_colors()
                background = -1
            except curses.error:
                background = curses.COLOR_BLACK
            curses.init_pair(1, curses.COLOR_CYAN, background)
            curses.init_pair(2, curses.COLOR_YELLOW, background)
            curses.init_pair(3, curses.COLOR_MAGENTA, background)
            curses.init_pair(4, curses.COLOR_GREEN, background)
            curses.init_pair(5, curses.COLOR_RED, background)
            curses.init_pair(6, curses.COLOR_WHITE, background)

    def next_seed(self) -> int:
        if self.first_game:
            self.first_game = False
            return self.first_seed
        return self.seed_stream.getrandbits(32)

    def run(self) -> Session:
        difficulty = self.starting_difficulty
        while True:
            if difficulty is None:
                difficulty = self.choose_difficulty()
                if difficulty is None:
                    return self.session

            height, width = self.screen.getmaxyx()
            engine = SnackfallEngine(width, height, difficulty, self.next_seed())
            ready = self._ready(engine)
            if ready == "quit":
                return self.session
            if ready == "menu":
                difficulty = None
                continue

            outcome = self.play(engine)
            if outcome == "quit":
                return self.session
            if outcome == "menu":
                difficulty = None
                continue

            self.session.record(engine)
            after = self._game_over(engine)
            if after == "quit":
                return self.session
            if after == "menu":
                difficulty = None

    def choose_difficulty(self) -> Difficulty | None:
        selected = 1
        self.screen.timeout(100)
        while True:
            self._draw_menu(selected)
            key = self.screen.getch()
            if key in (ord("q"), ord("Q"), 27):
                return None
            if key in (curses.KEY_UP, curses.KEY_LEFT, ord("w"), ord("W"), ord("a"), ord("A")):
                selected = (selected - 1) % len(DIFFICULTIES)
            elif key in (curses.KEY_DOWN, curses.KEY_RIGHT, ord("s"), ord("S"), ord("d"), ord("D")):
                selected = (selected + 1) % len(DIFFICULTIES)
            elif ord("1") <= key <= ord("3"):
                return DIFFICULTIES[key - ord("1")]
            elif key in (10, 13, curses.KEY_ENTER, ord(" ")):
                return DIFFICULTIES[selected]

    def _draw_menu(self, selected: int) -> None:
        self.screen.erase()
        height, width = self.screen.getmaxyx()
        top = max(1, (height - 16) // 2)
        self._center(top, "S N A C K F A L L", curses.A_BOLD | self._color(2))
        self._center(top + 2, "Catch treats. Dodge spice. Become basket legend.", curses.A_DIM)
        for index, difficulty in enumerate(DIFFICULTIES):
            marker = "◆" if index == selected else " "
            text = (
                f" {marker}  {index + 1}. {difficulty.name:<7}  "
                f"{difficulty.lives} hearts  ·  {difficulty.description} "
            )
            style = self._color(difficulty.color_pair)
            if index == selected:
                style |= curses.A_BOLD | curses.A_REVERSE
            self._center(top + 5 + index * 2, text, style)
        self._center(top + 12, "Arrows choose    Enter continue    Q quit", curses.A_DIM)
        if height < MIN_HEIGHT or width < MIN_WIDTH:
            self._center(height - 2, f"A {MIN_WIDTH}×{MIN_HEIGHT} terminal is needed to play.", self._color(5))
        self.screen.refresh()

    def _ready(self, engine: SnackfallEngine) -> str:
        self.screen.timeout(100)
        while True:
            self.screen.erase()
            height, width = self.screen.getmaxyx()
            top = max(1, height // 2 - 7)
            self._center(top, "S N A C K F A L L", curses.A_BOLD | self._color(2))
            self._center(top + 2, f"{engine.difficulty.name} sky  ·  seed {engine.seed}", curses.A_DIM)
            self._center(top + 4, "*  snack       $  golden snack", self._color(1))
            self._center(top + 5, "+  umbrella    !  spicy surprise", self._color(4))
            self._center(top + 7, "Catch * and $. Catch + for a shield. Do not catch !", curses.A_BOLD)
            self._center(top + 9, "Move  arrows / A D    Dash  Space    Pause  P", curses.A_DIM)
            self._center(top + 11, "Press Enter when your basket is ready.", curses.A_BOLD | self._color(4))
            self._center(top + 13, "M menu    Q quit", curses.A_DIM)
            if height < MIN_HEIGHT or width < MIN_WIDTH:
                self._center(height - 2, f"Resize to at least {MIN_WIDTH}×{MIN_HEIGHT}.", self._color(5))
            self.screen.refresh()
            key = self.screen.getch()
            if key in (ord("q"), ord("Q"), 27):
                return "quit"
            if key in (ord("m"), ord("M")):
                return "menu"
            if key in (10, 13, curses.KEY_ENTER, ord(" ")) and height >= MIN_HEIGHT and width >= MIN_WIDTH:
                self.screen.timeout(33)
                return "play"

    def play(self, engine: SnackfallEngine) -> str:
        previous = time.monotonic()
        self.screen.timeout(33)
        while not engine.game_over:
            height, width = self.screen.getmaxyx()
            now = time.monotonic()
            if height < MIN_HEIGHT or width < MIN_WIDTH:
                self._draw_too_small(height, width)
                key = self.screen.getch()
                if key in (ord("q"), ord("Q"), 27):
                    return "quit"
                if key in (ord("m"), ord("M")):
                    return "menu"
                previous = now
                continue

            engine.resize(width, height)
            engine.advance(min(0.1, now - previous))
            previous = now
            self._draw_game(engine)
            key = self.screen.getch()
            if key in (ord("q"), ord("Q"), 27):
                return "quit"
            if key in (ord("m"), ord("M")):
                return "menu"
            if key in (curses.KEY_LEFT, ord("a"), ord("A"), ord("h"), ord("H")):
                engine.move(-1)
            elif key in (curses.KEY_RIGHT, ord("d"), ord("D"), ord("l"), ord("L")):
                engine.move(1)
            elif key == ord(" "):
                engine.dash()
            elif key in (ord("p"), ord("P")):
                paused = self._pause(engine)
                if paused:
                    return paused
                previous = time.monotonic()
        return "over"

    def _draw_game(self, engine: SnackfallEngine) -> None:
        self.screen.erase()
        height, width = self.screen.getmaxyx()
        hearts = "♥" * engine.lives + "·" * (engine.difficulty.lives - engine.lives)
        status = (
            f"Score {engine.score}   Hearts {hearts}   Combo {engine.combo} "
            f"(×{engine.combo_multiplier})   Level {engine.level}   Shields {engine.shields}"
        )
        self._center(0, status, curses.A_BOLD)
        self._center(1, "S N A C K F A L L", self._color(2) | curses.A_BOLD)

        top = 2
        floor = engine.catch_row + 1
        self._add(top, 0, "┌" + "─" * (width - 2) + "┐", curses.A_DIM)
        for row in range(top + 1, floor):
            self._add(row, 0, "│", curses.A_DIM)
            self._add(row, width - 1, "│", curses.A_DIM)
        self._add(floor, 0, "└" + "─" * (width - 2) + "┘", curses.A_DIM)

        for thing in engine.falling:
            row = min(engine.catch_row, max(top + 1, int(round(thing.row))))
            thing_type = THING_TYPES[thing.kind]
            style = self._color(thing_type.color_pair) | curses.A_BOLD
            if thing.kind == "gold":
                style |= curses.A_BLINK
            self._add(row, thing.column, thing_type.glyph, style)

        basket = "{___}" if engine.shields else "\\___/"
        basket_style = self._color(4 if engine.shields else 1) | curses.A_BOLD
        self._add(engine.catch_row, engine.player_column - 2, basket, basket_style)
        self._center(height - 2, engine.message, self._color(4))
        self._center(height - 1, "Move A/D or arrows   Space dash   P pause   M menu   Q quit", curses.A_DIM)
        self.screen.refresh()

    def _pause(self, engine: SnackfallEngine) -> str | None:
        self.screen.timeout(-1)
        while True:
            self._draw_game(engine)
            height, _ = self.screen.getmaxyx()
            self._center(height // 2 - 1, " P A U S E D ", curses.A_REVERSE | curses.A_BOLD)
            self._center(height // 2 + 1, "P or Space resume    M menu    Q quit", curses.A_BOLD)
            self.screen.refresh()
            key = self.screen.getch()
            if key in (ord("p"), ord("P"), ord(" ")):
                self.screen.timeout(33)
                return None
            if key in (ord("m"), ord("M")):
                self.screen.timeout(33)
                return "menu"
            if key in (ord("q"), ord("Q"), 27):
                self.screen.timeout(33)
                return "quit"

    def _game_over(self, engine: SnackfallEngine) -> str:
        self.screen.timeout(100)
        while True:
            self.screen.erase()
            height, _ = self.screen.getmaxyx()
            top = max(1, height // 2 - 6)
            self._center(top, "THE BASKET IS FULL", curses.A_BOLD | self._color(2))
            self._center(top + 2, f"Score {engine.score}  ·  level {engine.level}", curses.A_BOLD)
            self._center(
                top + 3,
                f"Treats caught {engine.caught}  ·  best combo {engine.best_combo}  ·  spice blocked {engine.hazards_blocked}",
                curses.A_DIM,
            )
            self._center(
                top + 5,
                f"Session best: {self.session.best_score} points  ·  combo {self.session.best_combo}",
                self._color(4),
            )
            self._center(top + 8, "Enter play again    M menu    Q quit", curses.A_DIM)
            self.screen.refresh()
            key = self.screen.getch()
            if key in (10, 13, curses.KEY_ENTER, ord(" ")):
                return "again"
            if key in (ord("m"), ord("M")):
                return "menu"
            if key in (ord("q"), ord("Q"), 27):
                return "quit"

    def _draw_too_small(self, height: int, width: int) -> None:
        self.screen.erase()
        self._center(max(1, height // 2 - 1), "The snack cloud needs more sky.", curses.A_BOLD)
        self._center(height // 2 + 1, f"Resize to at least {MIN_WIDTH}×{MIN_HEIGHT}.", curses.A_DIM)
        self._center(height - 2, "M menu  ·  Q quit", curses.A_DIM)
        self.screen.refresh()

    def _color(self, pair: int) -> int:
        return curses.color_pair(pair) if curses.has_colors() else 0

    def _center(self, row: int, text: str, style: int = 0) -> None:
        _, width = self.screen.getmaxyx()
        self._add(row, max(0, (width - len(text)) // 2), text, style)

    def _add(self, row: int, column: int, text: str, style: int = 0) -> None:
        height, width = self.screen.getmaxyx()
        if not (0 <= row < height) or column >= width:
            return
        start = max(0, -column)
        available = max(0, width - max(0, column))
        # Writing the lower-right cell can make some curses implementations
        # report an error after a successful draw. Only reserve that one cell.
        if row == height - 1:
            available = max(0, available - 1)
        visible = text[start : start + available]
        if not visible:
            return
        try:
            self.screen.addstr(row, max(0, column), visible, style)
        except curses.error:
            pass


def parse_args(argv: Iterable[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Catch snacks and dodge spice in your terminal.")
    parser.add_argument(
        "--difficulty",
        choices=("mellow", "zippy", "mayhem"),
        help="skip the menu and start with this sky",
    )
    parser.add_argument("--seed", type=int, help="use a repeatable sequence of falling snacks")
    return parser.parse_args(argv)


def main(argv: Iterable[str] | None = None) -> int:
    args = parse_args(argv)
    difficulty = None
    if args.difficulty:
        difficulty = next(item for item in DIFFICULTIES if item.name.lower() == args.difficulty)
    try:
        session = curses.wrapper(
            lambda screen: SnackfallApp(screen, difficulty, args.seed).run()
        )
    except (curses.error, KeyboardInterrupt):
        print("Snackfall closed. The basket is safe.")
        return 0

    if session.games:
        print(f"Basket parked. Session best: {session.best_score} points, combo {session.best_combo}.")
    else:
        print("Snackfall closed. The basket is safe.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
