#!/usr/bin/env python3
"""Glowgrid: an endless, gently hypnotic terminal puzzle game."""

from __future__ import annotations

import argparse
import curses
import random
import time
from dataclasses import dataclass
from typing import Iterable, Sequence


Grid = list[list[bool]]
Cell = tuple[int, int]


@dataclass(frozen=True)
class Difficulty:
    name: str
    size: int
    minimum_solution: int
    description: str
    color_pair: int


DIFFICULTIES = (
    Difficulty("Chill", 4, 4, "small and breezy", 1),
    Difficulty("Classic", 5, 7, "the just-right grid", 2),
    Difficulty("Spacious", 6, 10, "a longer little wander", 3),
)


def empty_grid(size: int) -> Grid:
    return [[False for _ in range(size)] for _ in range(size)]


def copy_grid(grid: Sequence[Sequence[bool]]) -> Grid:
    return [list(row) for row in grid]


def press(grid: Grid, row: int, column: int) -> None:
    """Flip a cell and its orthogonal neighbors in-place."""
    height = len(grid)
    width = len(grid[0]) if height else 0
    for dr, dc in ((0, 0), (-1, 0), (1, 0), (0, -1), (0, 1)):
        next_row, next_column = row + dr, column + dc
        if 0 <= next_row < height and 0 <= next_column < width:
            grid[next_row][next_column] = not grid[next_row][next_column]


def is_solved(grid: Sequence[Sequence[bool]]) -> bool:
    return not any(cell for row in grid for cell in row)


def solve(grid: Sequence[Sequence[bool]]) -> list[Cell] | None:
    """Return a shortest chasing solution, or None if the board is unsolvable.

    Once the first row of presses is selected, every later row is forced: press
    beneath each light that remains in the row above. Trying all first rows is
    tiny for Glowgrid's board sizes and lets hints work from any game state.
    """
    if not grid or not grid[0]:
        return []

    height, width = len(grid), len(grid[0])
    if any(len(row) != width for row in grid):
        raise ValueError("grid rows must all have the same width")

    best: list[Cell] | None = None
    for first_row_mask in range(1 << width):
        working = copy_grid(grid)
        moves: list[Cell] = []

        for column in range(width):
            if first_row_mask & (1 << column):
                press(working, 0, column)
                moves.append((0, column))

        for row in range(1, height):
            for column in range(width):
                if working[row - 1][column]:
                    press(working, row, column)
                    moves.append((row, column))

        if not any(working[-1]) and (best is None or len(moves) < len(best)):
            best = moves

    return best


def generate_grid(
    size: int,
    seed: int,
    minimum_solution: int = 1,
    attempts: int = 500,
) -> Grid:
    """Generate a reproducible, guaranteed-solvable board."""
    rng = random.Random(seed)
    cells = [(row, column) for row in range(size) for column in range(size)]
    fallback: Grid | None = None

    for _ in range(attempts):
        grid = empty_grid(size)
        press_count = rng.randint(max(1, size), max(size, (size * size * 2) // 3))
        for row, column in rng.sample(cells, press_count):
            press(grid, row, column)

        fallback = grid
        solution = solve(grid)
        if solution is not None and len(solution) >= minimum_solution:
            return grid

    # This is extraordinarily unlikely, but still return the last solvable
    # board rather than making startup depend on luck.
    if fallback is None:
        raise RuntimeError("could not generate a puzzle")
    return fallback


@dataclass
class Puzzle:
    difficulty: Difficulty
    seed: int
    initial: Grid
    cells: Grid

    @classmethod
    def create(cls, difficulty: Difficulty, seed: int) -> "Puzzle":
        grid = generate_grid(
            difficulty.size,
            seed,
            minimum_solution=difficulty.minimum_solution,
        )
        return cls(difficulty, seed, copy_grid(grid), copy_grid(grid))

    def flip(self, cell: Cell) -> None:
        press(self.cells, *cell)

    def reset(self) -> None:
        self.cells = copy_grid(self.initial)


@dataclass
class Session:
    solved: int = 0
    total_moves: int = 0
    best_moves: int | None = None

    def record(self, moves: int) -> None:
        self.solved += 1
        self.total_moves += moves
        self.best_moves = moves if self.best_moves is None else min(self.best_moves, moves)


class GlowgridApp:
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
        self.first_puzzle = True
        self.session = Session()
        self._configure_terminal()

    def _configure_terminal(self) -> None:
        self.screen.keypad(True)
        self.screen.timeout(200)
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
            curses.init_pair(5, curses.COLOR_WHITE, background)

    def next_seed(self) -> int:
        if self.first_puzzle:
            self.first_puzzle = False
            return self.first_seed
        return self.seed_stream.getrandbits(32)

    def run(self) -> Session:
        difficulty = self.starting_difficulty
        while True:
            if difficulty is None:
                difficulty = self.choose_difficulty()
                if difficulty is None:
                    return self.session

            puzzle = Puzzle.create(difficulty, self.next_seed())
            while True:
                outcome = self.play(puzzle)
                if outcome == "quit":
                    return self.session
                if outcome == "menu":
                    difficulty = None
                    break
                if outcome == "next":
                    break
                if outcome == "replay":
                    puzzle = Puzzle.create(difficulty, puzzle.seed)

    def choose_difficulty(self) -> Difficulty | None:
        selected = 1
        while True:
            self._draw_menu(selected)
            key = self.screen.getch()
            if key in (ord("q"), ord("Q"), 27):
                return None
            if key in (curses.KEY_UP, ord("w"), ord("W")):
                selected = (selected - 1) % len(DIFFICULTIES)
            elif key in (curses.KEY_DOWN, ord("s"), ord("S")):
                selected = (selected + 1) % len(DIFFICULTIES)
            elif ord("1") <= key <= ord("3"):
                return DIFFICULTIES[key - ord("1")]
            elif key in (10, 13, curses.KEY_ENTER, ord(" ")):
                return DIFFICULTIES[selected]

    def _draw_menu(self, selected: int) -> None:
        self.screen.erase()
        height, width = self.screen.getmaxyx()
        lines = [
            ("G L O W G R I D", curses.A_BOLD | self._color(1)),
            ("", 0),
            ("Switch off every glow. Take all the time you like.", curses.A_DIM),
            ("", 0),
        ]
        top = max(1, (height - 14) // 2)
        for offset, (line, style) in enumerate(lines):
            self._center(top + offset, line, style)

        row = top + len(lines) + 1
        for index, difficulty in enumerate(DIFFICULTIES):
            marker = "◆" if index == selected else " "
            text = (
                f" {marker}  {index + 1}. {difficulty.name:<9} "
                f"{difficulty.size}×{difficulty.size}  ·  {difficulty.description} "
            )
            style = self._color(difficulty.color_pair)
            if index == selected:
                style |= curses.A_BOLD | curses.A_REVERSE
            self._center(row + index * 2, text, style)

        self._center(row + 7, "↑/↓ choose    Enter play    Q quit", curses.A_DIM)
        if height < 16 or width < 48:
            self._center(height - 2, "A 48×16 terminal works best.", self._color(2))
        self.screen.refresh()

    def play(self, puzzle: Puzzle) -> str:
        size = puzzle.difficulty.size
        cursor: Cell = (size // 2, size // 2)
        history: list[Cell] = []
        hint: Cell | None = None
        message = "Clear the board at your own pace."
        started = time.monotonic()

        while True:
            elapsed = int(time.monotonic() - started)
            self._draw_game(puzzle, cursor, len(history), elapsed, hint, message)
            key = self.screen.getch()
            row, column = cursor

            if key in (ord("q"), ord("Q")):
                return "quit"
            if key in (ord("m"), ord("M"), 27):
                return "menu"
            if key in (ord("n"), ord("N")):
                return "next"
            if key in (curses.KEY_UP, ord("w"), ord("W"), ord("k"), ord("K")):
                cursor = ((row - 1) % size, column)
            elif key in (curses.KEY_DOWN, ord("s"), ord("S"), ord("j"), ord("J")):
                cursor = ((row + 1) % size, column)
            elif key in (curses.KEY_LEFT, ord("a"), ord("A"), ord("h")):
                # Lowercase h remains a hint when it is not being used as a
                # Vim-style direction; uppercase H is always the hint key.
                if key == ord("h"):
                    hint, message = self._hint(puzzle)
                else:
                    cursor = (row, (column - 1) % size)
            elif key in (curses.KEY_RIGHT, ord("d"), ord("D"), ord("l"), ord("L")):
                cursor = (row, (column + 1) % size)
            elif key == ord("H"):
                hint, message = self._hint(puzzle)
            elif key in (10, 13, curses.KEY_ENTER, ord(" ")):
                puzzle.flip(cursor)
                history.append(cursor)
                hint = None
                message = "Soft click. Keep going."
                if is_solved(puzzle.cells):
                    elapsed = int(time.monotonic() - started)
                    self.session.record(len(history))
                    return self._complete(puzzle, len(history), elapsed)
            elif key in (ord("u"), ord("U"), curses.KEY_BACKSPACE, 127, 8):
                if history:
                    puzzle.flip(history.pop())
                    hint = None
                    message = "Last flip undone."
                else:
                    message = "Nothing to undo yet."
            elif key in (ord("r"), ord("R")):
                puzzle.reset()
                history.clear()
                hint = None
                started = time.monotonic()
                message = "Fresh start, same puzzle."

    def _hint(self, puzzle: Puzzle) -> tuple[Cell | None, str]:
        solution = solve(puzzle.cells)
        if solution:
            return solution[0], "A quiet nudge: flip the pulsing cell."
        return None, "No hint needed—the board is already clear."

    def _draw_game(
        self,
        puzzle: Puzzle,
        cursor: Cell,
        moves: int,
        elapsed: int,
        hint: Cell | None,
        message: str,
    ) -> None:
        self.screen.erase()
        height, width = self.screen.getmaxyx()
        size = puzzle.difficulty.size
        required_height, required_width = size + 11, size * 5 + 8

        if height < required_height or width < required_width:
            self._center(max(1, height // 2 - 1), "Glowgrid needs a little more room.", curses.A_BOLD)
            self._center(height // 2 + 1, f"Resize to at least {required_width}×{required_height}.", curses.A_DIM)
            self._center(height - 2, "Q quit  ·  M menu", curses.A_DIM)
            self.screen.refresh()
            return

        top = max(1, (height - required_height) // 2)
        self._center(top, "G L O W G R I D", curses.A_BOLD | self._color(1))
        info = (
            f"{puzzle.difficulty.name}  ·  moves {moves}  ·  "
            f"time {elapsed // 60:02d}:{elapsed % 60:02d}  ·  seed {puzzle.seed}"
        )
        self._center(top + 2, info, curses.A_DIM)

        board_width = size * 5
        board_left = max(0, (width - board_width) // 2)
        board_top = top + 4
        for row in range(size):
            for column in range(size):
                active = puzzle.cells[row][column]
                glyph = "◆" if active else "·"
                style = self._color(puzzle.difficulty.color_pair)
                if active:
                    style |= curses.A_BOLD
                else:
                    style |= curses.A_DIM

                if (row, column) == cursor:
                    text = f"[{glyph}]"
                    style |= curses.A_REVERSE | curses.A_BOLD
                elif (row, column) == hint:
                    pulse = curses.A_BLINK if elapsed % 2 == 0 else curses.A_BOLD
                    text = f"<{glyph}>"
                    style = self._color(4) | pulse
                else:
                    text = f" {glyph} "
                self._add(board_top + row, board_left + column * 5 + 1, text, style)

        self._center(board_top + size + 1, message, self._color(4))
        self._center(
            board_top + size + 3,
            "Move  arrows / WASD    Flip  Space / Enter",
            curses.A_DIM,
        )
        self._center(
            board_top + size + 4,
            "Undo U    Hint H    Restart R    New N    Menu M    Quit Q",
            curses.A_DIM,
        )
        self.screen.refresh()

    def _complete(self, puzzle: Puzzle, moves: int, elapsed: int) -> str:
        while True:
            self.screen.erase()
            height, _ = self.screen.getmaxyx()
            top = max(1, height // 2 - 5)
            self._center(top, "✦  ALL QUIET  ✦", curses.A_BOLD | self._color(4))
            self._center(
                top + 2,
                f"Solved in {moves} moves and {elapsed // 60:02d}:{elapsed % 60:02d}.",
                curses.A_BOLD,
            )
            self._center(
                top + 4,
                f"Session: {self.session.solved} cleared  ·  best {self.session.best_moves} moves",
                curses.A_DIM,
            )
            self._center(top + 7, "Enter next    R replay    M menu    Q quit", curses.A_DIM)
            self.screen.refresh()
            key = self.screen.getch()
            if key in (10, 13, curses.KEY_ENTER, ord(" "), ord("n"), ord("N")):
                return "next"
            if key in (ord("r"), ord("R")):
                return "replay"
            if key in (ord("m"), ord("M"), 27):
                return "menu"
            if key in (ord("q"), ord("Q")):
                return "quit"

    def _color(self, pair: int) -> int:
        return curses.color_pair(pair) if curses.has_colors() else 0

    def _center(self, row: int, text: str, style: int = 0) -> None:
        _, width = self.screen.getmaxyx()
        column = max(0, (width - len(text)) // 2)
        self._add(row, column, text, style)

    def _add(self, row: int, column: int, text: str, style: int = 0) -> None:
        height, width = self.screen.getmaxyx()
        if not (0 <= row < height) or column >= width:
            return
        visible = text[max(0, -column) : max(0, width - max(column, 0) - 1)]
        if not visible:
            return
        try:
            self.screen.addstr(row, max(0, column), visible, style)
        except curses.error:
            pass


def parse_args(argv: Iterable[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="An endless, low-pressure Lights Out puzzle for your terminal."
    )
    parser.add_argument(
        "--difficulty",
        choices=("chill", "classic", "spacious"),
        help="skip the menu and start at this difficulty",
    )
    parser.add_argument(
        "--seed",
        type=int,
        help="replay a particular generated puzzle (shown in the game header)",
    )
    return parser.parse_args(argv)


def main(argv: Iterable[str] | None = None) -> int:
    args = parse_args(argv)
    difficulty = None
    if args.difficulty:
        difficulty = next(item for item in DIFFICULTIES if item.name.lower() == args.difficulty)

    try:
        session = curses.wrapper(
            lambda screen: GlowgridApp(screen, difficulty, args.seed).run()
        )
    except (curses.error, KeyboardInterrupt):
        print("Glowgrid closed. See you next time.")
        return 0

    if session.solved:
        noun = "puzzle" if session.solved == 1 else "puzzles"
        print(f"Nice and easy: {session.solved} {noun} cleared this session.")
    else:
        print("Glowgrid closed. See you next time.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
