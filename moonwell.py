#!/usr/bin/env python3
"""Moonwell: a tiny, persistent terminal clicker."""

from __future__ import annotations

import argparse
import curses
import json
import math
import os
import random
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Iterable


SAVE_VERSION = 1
OFFLINE_CAP_SECONDS = 8 * 60 * 60
OFFLINE_EFFICIENCY = 0.5
DAWN_THRESHOLD = 1_000_000.0
BUY_MODES: tuple[int | str, ...] = (1, 10, "max")


@dataclass(frozen=True)
class Maker:
    name: str
    icon: str
    base_cost: float
    base_rate: float
    growth: float
    unlock_at: float


MAKERS = (
    Maker("Dust mote", "·", 15.0, 0.2, 1.16, 0.0),
    Maker("Glowbug", "✧", 100.0, 1.2, 1.17, 30.0),
    Maker("Moonflower", "❀", 800.0, 7.0, 1.18, 300.0),
    Maker("Cloud whale", "≈", 7_000.0, 40.0, 1.19, 3_000.0),
    Maker("Tiny sun", "☼", 75_000.0, 225.0, 1.20, 30_000.0),
)


def format_number(value: float) -> str:
    """Format clicker-sized numbers without filling the terminal."""
    sign = "-" if value < 0 else ""
    value = abs(value)
    suffixes = ("", "K", "M", "B", "T", "Qa", "Qi", "Sx", "Sp", "Oc", "No")
    suffix_index = 0
    while value >= 1000 and suffix_index < len(suffixes) - 1:
        value /= 1000.0
        suffix_index += 1
    if suffix_index == 0:
        if value >= 100:
            text = f"{value:,.0f}"
        elif value >= 10:
            text = f"{value:,.1f}"
        else:
            text = f"{value:,.2f}"
    else:
        text = f"{value:.2f}" if value < 10 else f"{value:.1f}" if value < 100 else f"{value:.0f}"
    return f"{sign}{text}{suffixes[suffix_index]}"


@dataclass
class GameState:
    glow: float = 0.0
    lifetime_glow: float = 0.0
    dew: int = 0
    tap_level: int = 0
    makers: list[int] = field(default_factory=lambda: [0] * len(MAKERS))
    total_taps: int = 0
    stars_caught: int = 0
    last_updated: float = field(default_factory=time.time)

    @property
    def global_multiplier(self) -> float:
        return 1.0 + self.dew * 0.25

    @property
    def tap_value(self) -> float:
        return (1.75**self.tap_level) * self.global_multiplier

    @property
    def tap_upgrade_cost(self) -> float:
        return 25.0 * (2.5**self.tap_level)

    def milestone_multiplier(self, owned: int) -> float:
        return float(2 ** (owned // 25))

    def maker_rate(self, index: int) -> float:
        maker = MAKERS[index]
        owned = self.makers[index]
        return maker.base_rate * owned * self.milestone_multiplier(owned) * self.global_multiplier

    @property
    def rate(self) -> float:
        return sum(self.maker_rate(index) for index in range(len(MAKERS)))

    def earn(self, amount: float) -> None:
        if amount <= 0:
            return
        self.glow += amount
        self.lifetime_glow += amount

    def tick(self, seconds: float) -> float:
        amount = self.rate * max(0.0, seconds)
        self.earn(amount)
        return amount

    def tap(self) -> float:
        amount = self.tap_value
        self.earn(amount)
        self.total_taps += 1
        return amount

    def maker_unlocked(self, index: int) -> bool:
        return self.lifetime_glow >= MAKERS[index].unlock_at

    def bundle_cost(self, index: int, quantity: int) -> float:
        if quantity <= 0:
            return 0.0
        maker = MAKERS[index]
        owned = self.makers[index]
        first_cost = maker.base_cost * (maker.growth**owned)
        return first_cost * ((maker.growth**quantity) - 1.0) / (maker.growth - 1.0)

    def maximum_affordable(self, index: int) -> int:
        if self.bundle_cost(index, 1) > self.glow:
            return 0
        low, high = 1, 2
        while high < 1_000_000 and self.bundle_cost(index, high) <= self.glow:
            low, high = high, high * 2
        high = min(high, 1_000_000)
        while low + 1 < high:
            middle = (low + high) // 2
            if self.bundle_cost(index, middle) <= self.glow:
                low = middle
            else:
                high = middle
        return high if self.bundle_cost(index, high) <= self.glow else low

    def quantity_for_mode(self, index: int, mode: int | str) -> int:
        return self.maximum_affordable(index) if mode == "max" else int(mode)

    def buy_maker(self, index: int, mode: int | str) -> tuple[int, float]:
        if not self.maker_unlocked(index):
            return 0, 0.0
        quantity = self.quantity_for_mode(index, mode)
        if quantity <= 0:
            return 0, 0.0
        cost = self.bundle_cost(index, quantity)
        if cost > self.glow + 1e-9:
            return 0, cost
        self.glow = max(0.0, self.glow - cost)
        self.makers[index] += quantity
        return quantity, cost

    def buy_tap_upgrade(self) -> float | None:
        cost = self.tap_upgrade_cost
        if self.glow + 1e-9 < cost:
            return None
        self.glow = max(0.0, self.glow - cost)
        self.tap_level += 1
        return cost

    @property
    def dew_available(self) -> int:
        return int(math.sqrt(self.glow / DAWN_THRESHOLD))

    def greet_dawn(self) -> int:
        gained = self.dew_available
        if gained <= 0:
            return 0
        self.glow = 0.0
        self.dew += gained
        self.tap_level = 0
        self.makers = [0] * len(MAKERS)
        return gained

    def to_dict(self, now: float | None = None) -> dict[str, object]:
        return {
            "version": SAVE_VERSION,
            "glow": self.glow,
            "lifetime_glow": self.lifetime_glow,
            "dew": self.dew,
            "tap_level": self.tap_level,
            "makers": self.makers,
            "total_taps": self.total_taps,
            "stars_caught": self.stars_caught,
            "last_updated": time.time() if now is None else now,
        }

    @classmethod
    def from_dict(cls, data: dict[str, object]) -> "GameState":
        saved_makers = data.get("makers", [])
        if not isinstance(saved_makers, list):
            saved_makers = []
        makers = [max(0, int(value)) for value in saved_makers[: len(MAKERS)]]
        makers.extend([0] * (len(MAKERS) - len(makers)))
        return cls(
            glow=max(0.0, float(data.get("glow", 0.0))),
            lifetime_glow=max(0.0, float(data.get("lifetime_glow", 0.0))),
            dew=max(0, int(data.get("dew", 0))),
            tap_level=max(0, int(data.get("tap_level", 0))),
            makers=makers,
            total_taps=max(0, int(data.get("total_taps", 0))),
            stars_caught=max(0, int(data.get("stars_caught", 0))),
            last_updated=float(data.get("last_updated", time.time())),
        )


class SaveStore:
    def __init__(self, path: Path) -> None:
        self.path = path

    def load(self, now: float | None = None) -> tuple[GameState, float, str | None]:
        current_time = time.time() if now is None else now
        if not self.path.exists():
            return GameState(last_updated=current_time), 0.0, None
        try:
            raw = json.loads(self.path.read_text(encoding="utf-8"))
            if not isinstance(raw, dict):
                raise ValueError("save data is not an object")
            state = GameState.from_dict(raw)
            elapsed = min(OFFLINE_CAP_SECONDS, max(0.0, current_time - state.last_updated))
            offline_amount = state.rate * elapsed * OFFLINE_EFFICIENCY
            state.earn(offline_amount)
            state.last_updated = current_time
            return state, offline_amount, None
        except (OSError, ValueError, TypeError, json.JSONDecodeError):
            message = "The old save could not be read, so this run started fresh."
            return GameState(last_updated=current_time), 0.0, message

    def save(self, state: GameState, now: float | None = None) -> None:
        current_time = time.time() if now is None else now
        self.path.parent.mkdir(parents=True, exist_ok=True)
        temporary = self.path.with_suffix(self.path.suffix + ".tmp")
        temporary.write_text(
            json.dumps(state.to_dict(current_time), indent=2, sort_keys=True),
            encoding="utf-8",
        )
        temporary.replace(self.path)
        state.last_updated = current_time


def default_save_path() -> Path:
    data_home = os.environ.get("XDG_DATA_HOME")
    root = Path(data_home) if data_home else Path.home() / ".local" / "share"
    return root / "moonwell" / "save.json"


class MoonwellApp:
    def __init__(
        self,
        screen: "curses._CursesWindow",
        state: GameState,
        store: SaveStore | None,
        opening_message: str | None = None,
        offline_amount: float = 0.0,
    ) -> None:
        self.screen = screen
        self.state = state
        self.store = store
        self.buy_mode_index = 0
        self.random = random.Random()
        now = time.monotonic()
        self.next_star = now + self.random.uniform(18.0, 32.0)
        self.star_deadline: float | None = None
        self.confirm_dawn_until = 0.0
        self.next_autosave = now + 5.0
        if opening_message:
            self.message = opening_message
        elif offline_amount > 0:
            self.message = f"The well gathered {format_number(offline_amount)} glow while you were away."
        else:
            self.message = "The moonwell is still. Tap Space to make a little glow."
        self._configure_terminal()

    @property
    def buy_mode(self) -> int | str:
        return BUY_MODES[self.buy_mode_index]

    def _configure_terminal(self) -> None:
        self.screen.keypad(True)
        self.screen.timeout(100)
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
            curses.init_pair(5, curses.COLOR_BLUE, background)
            curses.init_pair(6, curses.COLOR_RED, background)

    def run(self) -> GameState:
        previous = time.monotonic()
        try:
            while True:
                now = time.monotonic()
                self.state.tick(min(0.5, now - previous))
                previous = now
                self._update_star(now)
                self._draw(now)

                key = self.screen.getch()
                if key in (ord("q"), ord("Q"), 27):
                    return self.state
                if key in (ord(" "), 10, 13, curses.KEY_ENTER):
                    amount = self.state.tap()
                    self.message = f"Plink! +{format_number(amount)} glow."
                elif ord("1") <= key <= ord("5"):
                    self._buy_maker(key - ord("1"))
                elif key in (ord("b"), ord("B")):
                    self.buy_mode_index = (self.buy_mode_index + 1) % len(BUY_MODES)
                    self.message = f"Buying mode set to {self._mode_label()}."
                elif key in (ord("t"), ord("T")):
                    self._buy_tap_upgrade()
                elif key in (ord("f"), ord("F")):
                    self._catch_star(now)
                elif key in (ord("d"), ord("D")):
                    self._try_dawn(now)
                elif key in (ord("s"), ord("S")):
                    self._save(show_message=True)
                elif key in (ord("?"), ord("/")):
                    self._show_help()
                    previous = time.monotonic()

                if now >= self.next_autosave:
                    self._save(show_message=False)
                    self.next_autosave = now + 5.0
        finally:
            self._save(show_message=False)

    def _update_star(self, now: float) -> None:
        if self.star_deadline is None and now >= self.next_star:
            self.star_deadline = now + 6.0
            self.message = "A falling star skims the well—press F before it fades!"
        elif self.star_deadline is not None and now > self.star_deadline:
            self.star_deadline = None
            self.next_star = now + self.random.uniform(25.0, 50.0)
            self.message = "The falling star slipped away. Another will wander by."

    def _catch_star(self, now: float) -> None:
        if self.star_deadline is None or now > self.star_deadline:
            self.message = "No falling star just now. Keep an eye on the well."
            return
        reward = max(50.0, self.state.tap_value * 25.0, self.state.rate * 45.0)
        reward *= self.random.uniform(0.9, 1.25)
        self.state.earn(reward)
        self.state.stars_caught += 1
        self.star_deadline = None
        self.next_star = now + self.random.uniform(25.0, 50.0)
        self.message = f"Star caught! It scattered {format_number(reward)} glow."

    def _buy_maker(self, index: int) -> None:
        maker = MAKERS[index]
        if not self.state.maker_unlocked(index):
            needed = maker.unlock_at - self.state.lifetime_glow
            self.message = f"{maker.name} needs {format_number(needed)} more lifetime glow to appear."
            return
        quantity, cost = self.state.buy_maker(index, self.buy_mode)
        if quantity == 0:
            requested = self.state.quantity_for_mode(index, self.buy_mode)
            wanted = max(1, requested)
            price = self.state.bundle_cost(index, wanted)
            self.message = f"Need {format_number(max(0.0, price - self.state.glow))} more glow."
            return
        noun = maker.name if quantity == 1 else f"{maker.name}s"
        self.message = f"Welcomed {quantity} {noun} for {format_number(cost)} glow."

    def _buy_tap_upgrade(self) -> None:
        cost = self.state.tap_upgrade_cost
        if self.state.buy_tap_upgrade() is None:
            self.message = f"Tap tuning needs {format_number(cost - self.state.glow)} more glow."
            return
        self.message = f"Your tap now gathers {format_number(self.state.tap_value)} glow."

    def _try_dawn(self, now: float) -> None:
        available = self.state.dew_available
        if available <= 0:
            needed = DAWN_THRESHOLD - self.state.glow
            self.message = f"Dawn is far off: gather {format_number(max(0.0, needed))} more glow."
            return
        if now > self.confirm_dawn_until:
            self.confirm_dawn_until = now + 3.0
            self.message = f"Dawn resets glow and makers for +{available} dew. Press D again to confirm."
            return
        gained = self.state.greet_dawn()
        self.confirm_dawn_until = 0.0
        self.message = f"A new dawn. +{gained} dew; all future glow is permanently brighter."
        self._save(show_message=False)

    def _save(self, show_message: bool) -> None:
        if self.store is None:
            if show_message:
                self.message = "This is a no-save run."
            return
        try:
            self.store.save(self.state)
            if show_message:
                self.message = "Progress tucked safely away."
        except OSError:
            if show_message:
                self.message = "The save could not be written, but the game can keep going."

    def _draw(self, now: float) -> None:
        self.screen.erase()
        height, width = self.screen.getmaxyx()
        required_height, required_width = 24, 72
        if height < required_height or width < required_width:
            self._center(max(1, height // 2 - 1), "Moonwell needs a little more night sky.", curses.A_BOLD)
            self._center(height // 2 + 1, f"Resize to at least {required_width}×{required_height}.", curses.A_DIM)
            self._center(height - 2, "Q quit", curses.A_DIM)
            self.screen.refresh()
            return

        top = max(1, (height - required_height) // 2)
        self._center(top, "☾  M O O N W E L L  ☽", curses.A_BOLD | self._color(1))
        self._center(top + 2, f"{format_number(self.state.glow)} glow", curses.A_BOLD | self._color(2))
        stats = (
            f"+{format_number(self.state.rate)}/sec   ·   "
            f"tap +{format_number(self.state.tap_value)}   ·   "
            f"lifetime {format_number(self.state.lifetime_glow)}   ·   dew {self.state.dew}"
        )
        self._center(top + 3, stats, curses.A_DIM)

        mode = self._mode_label()
        self._center(top + 5, f"MAKERS                                      BUY {mode}", curses.A_BOLD)
        for index, maker in enumerate(MAKERS):
            row = top + 7 + index * 2
            if not self.state.maker_unlocked(index):
                text = f"{index + 1}  ?  {maker.name:<12}  unlocks at {format_number(maker.unlock_at)} lifetime glow"
                self._center(row, text, curses.A_DIM)
                continue

            quantity = self.state.quantity_for_mode(index, self.buy_mode)
            display_quantity = max(1, quantity)
            cost = self.state.bundle_cost(index, display_quantity)
            if self.buy_mode == "max" and quantity == 0:
                cost = self.state.bundle_cost(index, 1)
            contribution = self.state.maker_rate(index)
            text = (
                f"{index + 1}  {maker.icon}  {maker.name:<12}  {self.state.makers[index]:>5} owned   "
                f"+{format_number(contribution):>8}/s   cost {format_number(cost):>8}"
            )
            style = self._color((index % 3) + 1)
            if cost > self.state.glow:
                style |= curses.A_DIM
            self._center(row, text, style)

        action_row = top + 17
        self._center(
            action_row,
            f"T  Tune tap  ·  level {self.state.tap_level}  ·  next costs {format_number(self.state.tap_upgrade_cost)}",
            self._color(3),
        )
        if self.state.dew_available:
            dawn_text = f"D  Greet the dawn  ·  reset this run for +{self.state.dew_available} permanent dew"
            dawn_style = curses.A_BOLD | self._color(4)
        else:
            dawn_text = f"D  Dawn awakens at {format_number(DAWN_THRESHOLD)} current glow"
            dawn_style = curses.A_DIM
        self._center(action_row + 1, dawn_text, dawn_style)

        if self.star_deadline is not None:
            seconds = max(0.0, self.star_deadline - now)
            star_text = f"✦ FALLING STAR · press F · {seconds:0.1f}s ✦"
            star_style = curses.A_BOLD | self._color(4)
            if int(seconds * 2) % 2 == 0:
                star_style |= curses.A_REVERSE
            self._center(action_row + 3, star_text, star_style)
        else:
            self._center(action_row + 3, self.message, self._color(4))

        self._center(
            action_row + 5,
            "Space tap   1–5 buy   B amount   T tune   F star   D dawn   ? help   Q quit",
            curses.A_DIM,
        )
        self.screen.refresh()

    def _show_help(self) -> None:
        self.screen.erase()
        height, _ = self.screen.getmaxyx()
        top = max(1, height // 2 - 8)
        lines = (
            ("MOONWELL FIELD NOTES", curses.A_BOLD | self._color(1)),
            ("", 0),
            ("Tap Space. Spend glow on makers. Makers gather glow by themselves.", 0),
            ("Every 25 of one maker doubles that maker's entire output.", 0),
            ("Falling stars appear now and then; press F quickly for a windfall.", 0),
            ("At one million current glow, Dawn trades the run for permanent dew.", 0),
            ("Each dew makes taps and every maker 25% stronger forever.", 0),
            ("", 0),
            ("B cycles buy amounts: 1, 10, and MAX.  S saves immediately.", curses.A_DIM),
            (f"Taps {self.state.total_taps}  ·  stars caught {self.state.stars_caught}", curses.A_DIM),
            ("", 0),
            ("Press any key to drift back.", curses.A_BOLD | self._color(4)),
        )
        for offset, (text, style) in enumerate(lines):
            self._center(top + offset, text, style)
        self.screen.timeout(-1)
        self.screen.refresh()
        self.screen.getch()
        self.screen.timeout(100)

    def _mode_label(self) -> str:
        return str(self.buy_mode).upper()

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
    parser = argparse.ArgumentParser(description="A cozy incremental game for your terminal.")
    saves = parser.add_mutually_exclusive_group()
    saves.add_argument("--no-save", action="store_true", help="play without loading or saving progress")
    saves.add_argument("--save-file", type=Path, help="use a custom save file")
    return parser.parse_args(argv)


def main(argv: Iterable[str] | None = None) -> int:
    args = parse_args(argv)
    store = None if args.no_save else SaveStore(args.save_file or default_save_path())
    if store is None:
        state, offline_amount, opening_message = GameState(), 0.0, None
    else:
        state, offline_amount, opening_message = store.load()

    try:
        final_state = curses.wrapper(
            lambda screen: MoonwellApp(
                screen,
                state,
                store,
                opening_message=opening_message,
                offline_amount=offline_amount,
            ).run()
        )
    except (curses.error, KeyboardInterrupt):
        if store is not None:
            try:
                store.save(state)
            except OSError:
                pass
        print("Moonwell tucked away for the night.")
        return 0

    print(
        f"Moonwell rests with {format_number(final_state.glow)} glow "
        f"and {format_number(final_state.rate)} glow/sec."
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
