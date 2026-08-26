#!/usr/bin/env python3
"""Boolsmith: generated Boolean algebra challenges for the terminal."""

from __future__ import annotations

import argparse
import curses
import itertools
import random
from dataclasses import dataclass
from typing import Iterable, Mapping, Sequence


VARIABLE_NAMES = ("A", "B", "C", "D")
MIN_WIDTH = 72
MIN_HEIGHT = 23


@dataclass(frozen=True)
class Difficulty:
    name: str
    variable_count: int
    expression_depth: int
    lives: int
    hints: int
    base_points: int
    description: str
    color_pair: int


DIFFICULTIES = (
    Difficulty("Apprentice", 2, 2, 5, 3, 100, "two inputs and friendly forms", 1),
    Difficulty("Logician", 3, 3, 4, 3, 180, "three inputs with crossed terms", 2),
    Difficulty("Oracle", 4, 3, 3, 2, 300, "four-input truth-table duels", 3),
)


PRECEDENCE = {"or": 1, "xor": 2, "and": 3, "not": 4, "var": 5}
SYMBOLS = {"or": "∨", "xor": "⊕", "and": "∧"}


@dataclass(frozen=True)
class Expression:
    op: str
    name: str | None = None
    left: "Expression | None" = None
    right: "Expression | None" = None

    @classmethod
    def variable(cls, name: str) -> "Expression":
        return cls("var", name=name)

    @classmethod
    def negate(cls, child: "Expression") -> "Expression":
        return cls("not", left=child)

    @classmethod
    def binary(cls, op: str, left: "Expression", right: "Expression") -> "Expression":
        if op not in SYMBOLS:
            raise ValueError(f"unknown binary operator: {op}")
        return cls(op, left=left, right=right)

    @property
    def variables(self) -> frozenset[str]:
        if self.op == "var":
            return frozenset((self.name,)) if self.name else frozenset()
        found = self.left.variables if self.left else frozenset()
        if self.right:
            found = found | self.right.variables
        return found

    def evaluate(self, values: Mapping[str, bool]) -> bool:
        if self.op == "var":
            if self.name is None:
                raise ValueError("variable expression has no name")
            return bool(values[self.name])
        if self.left is None:
            raise ValueError(f"{self.op} expression has no left operand")
        if self.op == "not":
            return not self.left.evaluate(values)
        if self.right is None:
            raise ValueError(f"{self.op} expression has no right operand")
        left = self.left.evaluate(values)
        right = self.right.evaluate(values)
        if self.op == "and":
            return left and right
        if self.op == "or":
            return left or right
        if self.op == "xor":
            return left != right
        raise ValueError(f"unknown operator: {self.op}")

    def render(self, parent_precedence: int = 0) -> str:
        if self.op == "var":
            return self.name or "?"
        precedence = PRECEDENCE[self.op]
        if self.left is None:
            return "?"
        if self.op == "not":
            child = self.left.render(precedence)
            text = f"¬{child}"
        else:
            if self.right is None:
                return "?"
            left = self.left.render(precedence)
            right = self.right.render(precedence)
            text = f"{left} {SYMBOLS[self.op]} {right}"
        return f"({text})" if precedence < parent_precedence else text


def assignments(variable_names: Sequence[str]) -> list[dict[str, bool]]:
    return [
        dict(zip(variable_names, values))
        for values in itertools.product((False, True), repeat=len(variable_names))
    ]


def signature(expression: Expression, variable_names: Sequence[str]) -> tuple[bool, ...]:
    return tuple(expression.evaluate(values) for values in assignments(variable_names))


def random_expression(
    rng: random.Random,
    variable_names: Sequence[str],
    depth: int,
    root: bool = True,
) -> Expression:
    if depth <= 0 or (not root and depth > 1 and rng.random() < 0.10):
        return Expression.variable(rng.choice(variable_names))
    if not root and rng.random() < 0.20:
        return Expression.negate(
            random_expression(rng, variable_names, depth - 1, root=False)
        )

    op = rng.choice(("and", "or", "xor"))
    left = random_expression(rng, variable_names, depth - 1, root=False)
    right = random_expression(rng, variable_names, depth - 1, root=False)
    for _ in range(3):
        if right != left:
            break
        right = random_expression(rng, variable_names, depth - 1, root=False)
    return Expression.binary(op, left, right)


@dataclass(frozen=True)
class Puzzle:
    difficulty: Difficulty
    seed: int
    variable_names: tuple[str, ...]
    target: tuple[bool, ...]
    candidates: tuple[Expression, ...]
    correct_index: int

    @classmethod
    def create(cls, difficulty: Difficulty, seed: int) -> "Puzzle":
        rng = random.Random(seed)
        names = VARIABLE_NAMES[: difficulty.variable_count]
        required_variables = frozenset(names)
        candidates: list[Expression] = []
        seen_signatures: set[tuple[bool, ...]] = set()

        for _ in range(10_000):
            expression = random_expression(
                rng,
                names,
                difficulty.expression_depth,
            )
            rendered = expression.render()
            result = signature(expression, names)
            if expression.variables != required_variables:
                continue
            if len(rendered) > 62 or all(result) or not any(result):
                continue
            if result in seen_signatures:
                continue
            candidates.append(expression)
            seen_signatures.add(result)
            if len(candidates) == 4:
                break

        if len(candidates) != 4:
            raise RuntimeError("could not generate four distinct Boolean expressions")

        correct_expression = candidates[0]
        target = signature(correct_expression, names)
        rng.shuffle(candidates)
        correct_index = next(
            index for index, expression in enumerate(candidates) if expression is correct_expression
        )
        return cls(
            difficulty=difficulty,
            seed=seed,
            variable_names=tuple(names),
            target=target,
            candidates=tuple(candidates),
            correct_index=correct_index,
        )

    def candidate_signature(self, index: int) -> tuple[bool, ...]:
        return signature(self.candidates[index], self.variable_names)

    def counterexample(self, index: int) -> tuple[dict[str, bool], bool, bool] | None:
        candidate_results = self.candidate_signature(index)
        for row, (actual, expected) in enumerate(zip(candidate_results, self.target)):
            if actual != expected:
                return assignments(self.variable_names)[row], actual, expected
        return None


@dataclass
class RunState:
    difficulty: Difficulty
    lives: int
    hints: int
    score: int = 0
    streak: int = 0
    best_streak: int = 0
    answered: int = 0
    correct: int = 0

    @classmethod
    def create(cls, difficulty: Difficulty) -> "RunState":
        return cls(difficulty, difficulty.lives, difficulty.hints)

    def answer(self, correct: bool) -> int:
        self.answered += 1
        if not correct:
            self.lives -= 1
            self.streak = 0
            return 0
        self.correct += 1
        self.streak += 1
        self.best_streak = max(self.best_streak, self.streak)
        multiplier = 1 + self.streak // 3
        points = self.difficulty.base_points * multiplier
        self.score += points
        return points


@dataclass
class Session:
    runs: int = 0
    best_score: int = 0
    best_streak: int = 0

    def record(self, run: RunState) -> None:
        if not run.answered:
            return
        self.runs += 1
        self.best_score = max(self.best_score, run.score)
        self.best_streak = max(self.best_streak, run.best_streak)


class BoolsmithApp:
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
        self.screen.timeout(150)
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
            outcome = self._play_run(difficulty)
            if outcome == "quit":
                return self.session
            if outcome == "menu":
                difficulty = None

    def choose_difficulty(self) -> Difficulty | None:
        selected = 1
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
        self._center(top, "B O O L S M I T H", curses.A_BOLD | self._color(1))
        self._center(top + 2, "One truth table. Four expressions. Find its twin.", curses.A_DIM)
        for index, difficulty in enumerate(DIFFICULTIES):
            marker = "◆" if index == selected else " "
            text = (
                f" {marker}  {index + 1}. {difficulty.name:<10}  "
                f"{difficulty.variable_count} variables  ·  {difficulty.description} "
            )
            style = self._color(difficulty.color_pair)
            if index == selected:
                style |= curses.A_BOLD | curses.A_REVERSE
            self._center(top + 5 + index * 2, text, style)
        self._center(top + 12, "Arrows choose    Enter begin    Q quit", curses.A_DIM)
        if height < 17 or width < 60:
            self._center(height - 2, "A 60×17 terminal works best for the menu.", self._color(5))
        self.screen.refresh()

    def _play_run(self, difficulty: Difficulty) -> str:
        run = RunState.create(difficulty)
        while run.lives > 0:
            puzzle = Puzzle.create(difficulty, self.next_seed())
            result = self._ask_question(puzzle, run)
            if isinstance(result, str):
                self.session.record(run)
                return result

            chosen = result
            is_correct = chosen == puzzle.correct_index
            points = run.answer(is_correct)
            review = self._review(puzzle, run, chosen, is_correct, points)
            if review:
                self.session.record(run)
                return review

        self.session.record(run)
        return self._game_over(run)

    def _ask_question(self, puzzle: Puzzle, run: RunState) -> int | str:
        selected = 0
        eliminated: set[int] = set()
        message = "Choose the expression whose output column matches every row."
        while True:
            self._draw_puzzle(puzzle, run, selected, eliminated, message)
            key = self.screen.getch()
            if key in (ord("q"), ord("Q"), 27):
                return "quit"
            if key in (ord("m"), ord("M")):
                return "menu"
            if key in (curses.KEY_UP, ord("w"), ord("W"), ord("k"), ord("K")):
                selected = self._next_available(selected, -1, eliminated)
            elif key in (curses.KEY_DOWN, ord("s"), ord("S"), ord("j"), ord("J")):
                selected = self._next_available(selected, 1, eliminated)
            elif ord("1") <= key <= ord("4"):
                candidate = key - ord("1")
                if candidate in eliminated:
                    message = "That expression has already cooled into slag."
                else:
                    return candidate
            elif key in (10, 13, curses.KEY_ENTER, ord(" ")):
                if selected not in eliminated:
                    return selected
            elif key in (ord("h"), ord("H")):
                wrong = [
                    index
                    for index in range(4)
                    if index != puzzle.correct_index and index not in eliminated
                ]
                if run.hints <= 0:
                    message = "No quenches remain this run."
                elif not wrong:
                    message = "Only the matching expression remains."
                else:
                    removed = wrong[-1]
                    eliminated.add(removed)
                    run.hints -= 1
                    if selected == removed:
                        selected = self._next_available(selected, 1, eliminated)
                    message = f"Expression {removed + 1} cannot match; it has been quenched."

    @staticmethod
    def _next_available(current: int, direction: int, eliminated: set[int]) -> int:
        candidate = current
        for _ in range(4):
            candidate = (candidate + direction) % 4
            if candidate not in eliminated:
                return candidate
        return current

    def _review(
        self,
        puzzle: Puzzle,
        run: RunState,
        chosen: int,
        is_correct: bool,
        points: int,
    ) -> str | None:
        if is_correct:
            message = f"Equivalent on every row. +{points} points!"
        else:
            example = puzzle.counterexample(chosen)
            if example is None:
                message = "Those expressions were unexpectedly equivalent."
            else:
                values, actual, expected = example
                inputs = ", ".join(f"{name}={int(value)}" for name, value in values.items())
                message = (
                    f"Counterexample: {inputs} gives {int(actual)}, "
                    f"but the target needs {int(expected)}."
                )

        while True:
            self._draw_puzzle(
                puzzle,
                run,
                chosen,
                set(),
                message,
                answered=True,
                chosen=chosen,
            )
            key = self.screen.getch()
            if key in (ord("q"), ord("Q"), 27):
                return "quit"
            if key in (ord("m"), ord("M")):
                return "menu"
            if key in (10, 13, curses.KEY_ENTER, ord(" ")):
                return None

    def _draw_puzzle(
        self,
        puzzle: Puzzle,
        run: RunState,
        selected: int,
        eliminated: set[int],
        message: str,
        answered: bool = False,
        chosen: int | None = None,
    ) -> None:
        self.screen.erase()
        height, width = self.screen.getmaxyx()
        if height < MIN_HEIGHT or width < MIN_WIDTH:
            self._center(max(1, height // 2 - 1), "Boolsmith needs a broader workbench.", curses.A_BOLD)
            self._center(height // 2 + 1, f"Resize to at least {MIN_WIDTH}×{MIN_HEIGHT}.", curses.A_DIM)
            self._center(height - 2, "M menu  ·  Q quit", curses.A_DIM)
            self.screen.refresh()
            return

        top = max(0, (height - MIN_HEIGHT) // 2)
        hearts = "♥" * run.lives + "·" * (run.difficulty.lives - run.lives)
        self._center(top, "B O O L S M I T H", curses.A_BOLD | self._color(1))
        status = (
            f"Score {run.score}  ·  Hearts {hearts}  ·  Streak {run.streak}  ·  "
            f"Hints {run.hints}  ·  seed {puzzle.seed}"
        )
        self._center(top + 1, status, curses.A_DIM)
        self._center(top + 3, "TARGET TRUTH TABLE", curses.A_BOLD)

        table_lines = self._truth_table_lines(puzzle)
        for offset, line in enumerate(table_lines):
            style = curses.A_BOLD if offset == 0 else self._color(2)
            self._center(top + 4 + offset, line, style)

        options_top = top + 14
        self._center(options_top, "CANDIDATE EXPRESSIONS", curses.A_BOLD)
        for index, expression in enumerate(puzzle.candidates):
            text = f" {index + 1}.  {expression.render()} "
            style = self._color(puzzle.difficulty.color_pair)
            if index in eliminated:
                text = f" {index + 1}.  — quenched — "
                style = curses.A_DIM
            elif answered and index == puzzle.correct_index:
                style = self._color(4) | curses.A_BOLD
                text = f"✓{text}"
            elif answered and index == chosen:
                style = self._color(5) | curses.A_BOLD
                text = f"×{text}"
            elif index == selected:
                style |= curses.A_REVERSE | curses.A_BOLD
            self._center(options_top + 1 + index, text, style)

        self._center(top + 19, message, self._color(4 if answered and chosen == puzzle.correct_index else 2))
        if answered:
            controls = "Enter next truth table    M menu    Q quit"
        else:
            controls = "1–4 answer   ↑/↓ select   H eliminate one   M menu   Q quit"
        self._center(top + 21, controls, curses.A_DIM)
        self.screen.refresh()

    def _truth_table_lines(self, puzzle: Puzzle) -> list[str]:
        rows = assignments(puzzle.variable_names)

        def block(start: int, stop: int) -> list[str]:
            header = " ".join(puzzle.variable_names) + " │ OUT"
            lines = [header]
            for index in range(start, stop):
                values = " ".join(str(int(rows[index][name])) for name in puzzle.variable_names)
                lines.append(f"{values} │  {int(puzzle.target[index])}")
            return lines

        if len(rows) <= 8:
            return block(0, len(rows))
        left, right = block(0, 8), block(8, 16)
        width = max(len(line) for line in left)
        return [f"{first:<{width}}        {second}" for first, second in zip(left, right)]

    def _game_over(self, run: RunState) -> str:
        while True:
            self.screen.erase()
            height, _ = self.screen.getmaxyx()
            top = max(1, height // 2 - 6)
            self._center(top, "THE FORGE COOLS", curses.A_BOLD | self._color(2))
            self._center(top + 2, f"Score {run.score}  ·  {run.correct}/{run.answered} matched", curses.A_BOLD)
            self._center(top + 3, f"Best streak this run: {run.best_streak}", curses.A_DIM)
            self._center(
                top + 5,
                f"Session best: {self.session.best_score} points  ·  streak {self.session.best_streak}",
                self._color(4),
            )
            self._center(top + 8, "Enter forge again    M menu    Q quit", curses.A_DIM)
            self.screen.refresh()
            key = self.screen.getch()
            if key in (10, 13, curses.KEY_ENTER, ord(" ")):
                return "again"
            if key in (ord("m"), ord("M")):
                return "menu"
            if key in (ord("q"), ord("Q"), 27):
                return "quit"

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
        description="Match generated truth tables to Boolean expressions."
    )
    parser.add_argument(
        "--difficulty",
        choices=("apprentice", "logician", "oracle"),
        help="skip the menu and start at this difficulty",
    )
    parser.add_argument("--seed", type=int, help="replay a particular first puzzle")
    return parser.parse_args(argv)


def main(argv: Iterable[str] | None = None) -> int:
    args = parse_args(argv)
    difficulty = None
    if args.difficulty:
        difficulty = next(item for item in DIFFICULTIES if item.name.lower() == args.difficulty)
    try:
        session = curses.wrapper(
            lambda screen: BoolsmithApp(screen, difficulty, args.seed).run()
        )
    except (curses.error, KeyboardInterrupt):
        print("Boolsmith closed. The truth tables will keep.")
        return 0

    if session.runs:
        print(f"Forge closed. Session best: {session.best_score} points, streak {session.best_streak}.")
    else:
        print("Boolsmith closed. The truth tables will keep.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
