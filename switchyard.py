#!/usr/bin/env python3
"""Switchyard: generated lever-and-signal puzzles for the terminal."""

from __future__ import annotations

import argparse
import curses
import random
import time
from dataclasses import dataclass
from typing import Iterable, Sequence


Bits = list[bool]
Matrix = list[list[bool]]


@dataclass(frozen=True)
class Difficulty:
    name: str
    size: int
    minimum_solution: int
    maximum_solution: int
    description: str
    color_pair: int


DIFFICULTIES = (
    Difficulty("Calm", 4, 2, 3, "four levers, short routes", 1),
    Difficulty("Busy", 6, 3, 5, "a proper little signal box", 2),
    Difficulty("Tangled", 8, 4, 7, "eight wonderfully crossed wires", 3),
)


def matrix_rank(matrix: Sequence[Sequence[bool]]) -> int:
    """Return matrix rank over GF(2)."""
    if not matrix:
        return 0
    rows = [[int(value) for value in row] for row in matrix]
    width = len(rows[0])
    if any(len(row) != width for row in rows):
        raise ValueError("matrix rows must have equal length")

    rank = 0
    for column in range(width):
        pivot = next((row for row in range(rank, len(rows)) if rows[row][column]), None)
        if pivot is None:
            continue
        rows[rank], rows[pivot] = rows[pivot], rows[rank]
        for row in range(len(rows)):
            if row != rank and rows[row][column]:
                rows[row] = [left ^ right for left, right in zip(rows[row], rows[rank])]
        rank += 1
        if rank == len(rows):
            break
    return rank


def solve_levers(matrix: Sequence[Sequence[bool]], delta: Sequence[bool]) -> Bits | None:
    """Solve matrix × lever_states = delta over GF(2)."""
    if not matrix:
        return [] if not any(delta) else None
    row_count = len(matrix)
    column_count = len(matrix[0])
    if len(delta) != row_count or any(len(row) != column_count for row in matrix):
        raise ValueError("matrix and signal vector dimensions do not match")

    rows = [
        [int(value) for value in matrix[row]] + [int(delta[row])]
        for row in range(row_count)
    ]
    pivot_columns: list[int] = []
    pivot_row = 0

    for column in range(column_count):
        pivot = next(
            (row for row in range(pivot_row, row_count) if rows[row][column]),
            None,
        )
        if pivot is None:
            continue
        rows[pivot_row], rows[pivot] = rows[pivot], rows[pivot_row]
        for row in range(row_count):
            if row != pivot_row and rows[row][column]:
                rows[row] = [left ^ right for left, right in zip(rows[row], rows[pivot_row])]
        pivot_columns.append(column)
        pivot_row += 1
        if pivot_row == row_count:
            break

    for row in range(pivot_row, row_count):
        if not any(rows[row][:column_count]) and rows[row][column_count]:
            return None

    solution = [False] * column_count
    for row, column in enumerate(pivot_columns):
        solution[column] = bool(rows[row][column_count])
    return solution


def apply_levers(
    base_signals: Sequence[bool],
    matrix: Sequence[Sequence[bool]],
    lever_states: Sequence[bool],
) -> Bits:
    if len(matrix) != len(base_signals):
        raise ValueError("one matrix row is required per signal")
    if any(len(row) != len(lever_states) for row in matrix):
        raise ValueError("one matrix column is required per lever")
    return [
        bool(base_signals[signal])
        ^ bool(
            sum(
                matrix[signal][lever] and lever_states[lever]
                for lever in range(len(lever_states))
            )
            % 2
        )
        for signal in range(len(base_signals))
    ]


def generate_matrix(size: int, rng: random.Random, attempts: int = 5000) -> Matrix:
    """Generate a full-rank wiring matrix with visibly overlapping routes."""
    for _ in range(attempts):
        matrix = [[False] * size for _ in range(size)]
        for lever in range(size):
            link_count = rng.randint(2, min(4, size))
            for signal in rng.sample(range(size), link_count):
                matrix[signal][lever] = True
        if matrix_rank(matrix) == size:
            return matrix

    # A deterministic invertible fallback. Random generation reaches full rank
    # quickly, but puzzle startup should never depend on probability.
    return [[row == column for column in range(size)] for row in range(size)]


@dataclass
class Puzzle:
    difficulty: Difficulty
    seed: int
    matrix: Matrix
    base_signals: Bits
    target_signals: Bits
    solution: Bits
    levers: Bits

    @classmethod
    def create(cls, difficulty: Difficulty, seed: int) -> "Puzzle":
        rng = random.Random(seed)
        matrix = generate_matrix(difficulty.size, rng)
        base_signals = [bool(rng.getrandbits(1)) for _ in range(difficulty.size)]
        solution_count = rng.randint(
            difficulty.minimum_solution,
            min(difficulty.maximum_solution, difficulty.size),
        )
        selected = set(rng.sample(range(difficulty.size), solution_count))
        solution = [lever in selected for lever in range(difficulty.size)]
        target_signals = apply_levers(base_signals, matrix, solution)
        return cls(
            difficulty=difficulty,
            seed=seed,
            matrix=matrix,
            base_signals=base_signals,
            target_signals=target_signals,
            solution=solution,
            levers=[False] * difficulty.size,
        )

    @property
    def signals(self) -> Bits:
        return apply_levers(self.base_signals, self.matrix, self.levers)

    @property
    def solved(self) -> bool:
        return self.signals == self.target_signals

    def flip(self, lever: int) -> None:
        self.levers[lever] = not self.levers[lever]

    def reset(self) -> None:
        self.levers = [False] * self.difficulty.size

    def affected_signals(self, lever: int) -> list[int]:
        return [signal for signal, row in enumerate(self.matrix) if row[lever]]

    def useful_flips(self) -> Bits | None:
        current = self.signals
        delta = [current[index] ^ self.target_signals[index] for index in range(len(current))]
        return solve_levers(self.matrix, delta)


@dataclass
class Session:
    solved: int = 0
    best_moves: int | None = None

    def record(self, moves: int) -> None:
        self.solved += 1
        self.best_moves = moves if self.best_moves is None else min(self.best_moves, moves)


class SwitchyardApp:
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
            curses.init_pair(5, curses.COLOR_RED, background)
            curses.init_pair(6, curses.COLOR_WHITE, background)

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
            if key in (curses.KEY_UP, ord("w"), ord("W"), curses.KEY_LEFT, ord("a"), ord("A")):
                selected = (selected - 1) % len(DIFFICULTIES)
            elif key in (curses.KEY_DOWN, ord("s"), ord("S"), curses.KEY_RIGHT, ord("d"), ord("D")):
                selected = (selected + 1) % len(DIFFICULTIES)
            elif ord("1") <= key <= ord("3"):
                return DIFFICULTIES[key - ord("1")]
            elif key in (10, 13, curses.KEY_ENTER, ord(" ")):
                return DIFFICULTIES[selected]

    def _draw_menu(self, selected: int) -> None:
        self.screen.erase()
        height, width = self.screen.getmaxyx()
        top = max(1, (height - 15) // 2)
        self._center(top, "S W I T C H Y A R D", curses.A_BOLD | self._color(2))
        self._center(top + 2, "Set the levers. Match the requested signals. Clear the line.", curses.A_DIM)
        for index, difficulty in enumerate(DIFFICULTIES):
            marker = "◆" if index == selected else " "
            text = (
                f" {marker}  {index + 1}. {difficulty.name:<8}  "
                f"{difficulty.size} levers  ·  {difficulty.description} "
            )
            style = self._color(difficulty.color_pair)
            if index == selected:
                style |= curses.A_BOLD | curses.A_REVERSE
            self._center(top + 5 + index * 2, text, style)
        self._center(top + 12, "Arrows choose    Enter begin    Q quit", curses.A_DIM)
        if height < 17 or width < 60:
            self._center(height - 2, "A 60×17 terminal works best for the menu.", self._color(2))
        self.screen.refresh()

    def play(self, puzzle: Puzzle) -> str:
        selected = 0
        history: list[int] = []
        hint: int | None = None
        message = "Read the routes, then throw whichever levers feel right."
        started = time.monotonic()

        while True:
            elapsed = int(time.monotonic() - started)
            self._draw_game(puzzle, selected, history, hint, message, elapsed)
            key = self.screen.getch()

            if key in (ord("q"), ord("Q")):
                return "quit"
            if key in (ord("m"), ord("M"), 27):
                return "menu"
            if key in (ord("n"), ord("N")):
                return "next"
            if key in (curses.KEY_LEFT, ord("a"), ord("A")):
                selected = (selected - 1) % puzzle.difficulty.size
            elif key in (curses.KEY_RIGHT, ord("d"), ord("D"), ord("l"), ord("L")):
                selected = (selected + 1) % puzzle.difficulty.size
            elif ord("1") <= key < ord("1") + puzzle.difficulty.size:
                selected = key - ord("1")
                hint = None
                self._throw_lever(puzzle, selected, history)
                message = self._lever_message(puzzle, selected)
                if puzzle.solved:
                    return self._finish(puzzle, len(history), int(time.monotonic() - started))
            elif key in (10, 13, curses.KEY_ENTER, ord(" ")):
                hint = None
                self._throw_lever(puzzle, selected, history)
                message = self._lever_message(puzzle, selected)
                if puzzle.solved:
                    return self._finish(puzzle, len(history), int(time.monotonic() - started))
            elif key in (ord("u"), ord("U"), curses.KEY_BACKSPACE, 127, 8):
                if history:
                    selected = history.pop()
                    puzzle.flip(selected)
                    hint = None
                    message = f"Lever {selected + 1}'s last throw was undone."
                else:
                    message = "No lever throws to undo."
            elif key in (ord("r"), ord("R")):
                puzzle.reset()
                history.clear()
                hint = None
                started = time.monotonic()
                message = "All levers returned upright. Same requested signal."
            elif key in (ord("h"), ord("H")):
                useful = puzzle.useful_flips()
                hint = next((index for index, needed in enumerate(useful or []) if needed), None)
                if hint is None:
                    message = "The line is already clear."
                else:
                    selected = hint
                    message = f"The signal clerk taps lever {hint + 1}."

    def _throw_lever(self, puzzle: Puzzle, lever: int, history: list[int]) -> None:
        puzzle.flip(lever)
        history.append(lever)

    def _lever_message(self, puzzle: Puzzle, lever: int) -> str:
        state = "down" if puzzle.levers[lever] else "up"
        affected = " ".join(self._signal_name(signal) for signal in puzzle.affected_signals(lever))
        return f"Lever {lever + 1} thrown {state}; signals {affected} changed."

    def _draw_game(
        self,
        puzzle: Puzzle,
        selected: int,
        history: list[int],
        hint: int | None,
        message: str,
        elapsed: int,
    ) -> None:
        self.screen.erase()
        height, width = self.screen.getmaxyx()
        required_height, required_width = 24, 76
        if height < required_height or width < required_width:
            self._center(max(1, height // 2 - 1), "Switchyard needs a wider signal box.", curses.A_BOLD)
            self._center(height // 2 + 1, f"Resize to at least {required_width}×{required_height}.", curses.A_DIM)
            self._center(height - 2, "Q quit  ·  M menu", curses.A_DIM)
            self.screen.refresh()
            return

        top = max(0, (height - required_height) // 2)
        self._center(top, "S W I T C H Y A R D", curses.A_BOLD | self._color(2))
        info = (
            f"{puzzle.difficulty.name}  ·  throws {len(history)}  ·  "
            f"time {elapsed // 60:02d}:{elapsed % 60:02d}  ·  seed {puzzle.seed}"
        )
        self._center(top + 2, info, curses.A_DIM)
        self._center(top + 4, "SIGNAL BOARD", curses.A_BOLD)
        self._draw_signal_row(top + 5, puzzle.difficulty.size, "", [self._signal_name(i) for i in range(puzzle.difficulty.size)], 0)
        current = puzzle.signals
        self._draw_signal_row(top + 6, puzzle.difficulty.size, "NOW", ["●" if bit else "○" for bit in current], self._color(2))
        self._draw_signal_row(top + 7, puzzle.difficulty.size, "GOAL", ["●" if bit else "○" for bit in puzzle.target_signals], self._color(1))
        matches = [current[index] == puzzle.target_signals[index] for index in range(puzzle.difficulty.size)]
        self._draw_match_row(top + 8, puzzle.difficulty.size, matches)

        self._center(top + 10, "LEVER RACK", curses.A_BOLD)
        rack_width = puzzle.difficulty.size * 7
        rack_left = (width - rack_width) // 2
        for lever in range(puzzle.difficulty.size):
            handle = "╲" if puzzle.levers[lever] else "│"
            text = f"[{lever + 1}{handle}]" if lever == selected else f" {lever + 1}{handle} "
            style = self._color(puzzle.difficulty.color_pair)
            if lever == selected:
                style |= curses.A_REVERSE | curses.A_BOLD
            elif lever == hint:
                style = self._color(4) | curses.A_BOLD | curses.A_BLINK
            elif puzzle.levers[lever]:
                style |= curses.A_BOLD
            else:
                style |= curses.A_DIM
            self._add(top + 11, rack_left + lever * 7 + 1, text, style)

        selected_routes = " ".join(
            self._signal_name(signal) for signal in puzzle.affected_signals(selected)
        )
        position = "DOWN" if puzzle.levers[selected] else "UP"
        self._center(
            top + 12,
            f"Selected lever {selected + 1} is {position}  ·  route: {selected_routes}",
            self._color(4),
        )

        self._center(top + 14, "VISIBLE WIRING", curses.A_BOLD)
        for line, first in enumerate(range(0, puzzle.difficulty.size, 2)):
            entries = []
            for lever in range(first, min(first + 2, puzzle.difficulty.size)):
                routes = " ".join(
                    self._signal_name(signal) for signal in puzzle.affected_signals(lever)
                )
                entries.append(f"{lever + 1} → {routes}")
            self._center(top + 15 + line, "        ".join(f"{entry:<22}" for entry in entries), curses.A_DIM)

        self._center(top + 19, message, self._color(4))
        self._center(top + 21, "Select  arrows / A D    Throw  Space / Enter or number key", curses.A_DIM)
        self._center(top + 22, "Undo U    Hint H    Reset R    New N    Menu M    Quit Q", curses.A_DIM)
        self.screen.refresh()

    def _draw_signal_row(
        self,
        row: int,
        size: int,
        prefix: str,
        values: Sequence[str],
        style: int,
    ) -> None:
        _, width = self.screen.getmaxyx()
        signal_width = size * 5
        left = (width - signal_width) // 2
        if prefix:
            self._add(row, left - 7, f"{prefix:>5}", curses.A_DIM)
        for index, value in enumerate(values):
            self._add(row, left + index * 5 + 2, value, style)

    def _draw_match_row(self, row: int, size: int, matches: Sequence[bool]) -> None:
        _, width = self.screen.getmaxyx()
        left = (width - size * 5) // 2
        self._add(row, left - 7, "MATCH", curses.A_DIM)
        for index, matches_target in enumerate(matches):
            glyph = "✓" if matches_target else "×"
            style = self._color(4 if matches_target else 5) | curses.A_BOLD
            self._add(row, left + index * 5 + 2, glyph, style)

    def _finish(self, puzzle: Puzzle, moves: int, elapsed: int) -> str:
        self.session.record(moves)
        par = sum(puzzle.solution)
        while True:
            self.screen.erase()
            height, _ = self.screen.getmaxyx()
            top = max(1, height // 2 - 5)
            self._center(top, "◆  LINE CLEAR  ◆", curses.A_BOLD | self._color(4))
            self._center(
                top + 2,
                f"Signals matched in {moves} throws and {elapsed // 60:02d}:{elapsed % 60:02d}.",
                curses.A_BOLD,
            )
            comparison = "perfect routing" if moves == par else f"shortest route: {par} throws"
            self._center(top + 3, comparison, curses.A_DIM)
            self._center(
                top + 5,
                f"Session: {self.session.solved} lines cleared  ·  best {self.session.best_moves} throws",
                curses.A_DIM,
            )
            self._center(top + 8, "Enter next    R replay    M menu    Q quit", curses.A_DIM)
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

    @staticmethod
    def _signal_name(signal: int) -> str:
        return chr(ord("A") + signal)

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
        available = max(0, width - max(0, column) - 1)
        visible = text[start : start + available]
        if not visible:
            return
        try:
            self.screen.addstr(row, max(0, column), visible, style)
        except curses.error:
            pass


def parse_args(argv: Iterable[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Generated lever-routing puzzles for your terminal."
    )
    parser.add_argument(
        "--difficulty",
        choices=("calm", "busy", "tangled"),
        help="skip the menu and start at this difficulty",
    )
    parser.add_argument(
        "--seed",
        type=int,
        help="replay a particular puzzle (the seed is shown in the header)",
    )
    return parser.parse_args(argv)


def main(argv: Iterable[str] | None = None) -> int:
    args = parse_args(argv)
    difficulty = None
    if args.difficulty:
        difficulty = next(item for item in DIFFICULTIES if item.name.lower() == args.difficulty)
    try:
        session = curses.wrapper(
            lambda screen: SwitchyardApp(screen, difficulty, args.seed).run()
        )
    except (curses.error, KeyboardInterrupt):
        print("Switchyard closed. The signals can wait.")
        return 0

    if session.solved:
        noun = "line" if session.solved == 1 else "lines"
        print(f"Shift over: {session.solved} {noun} cleared.")
    else:
        print("Switchyard closed. The signals can wait.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
