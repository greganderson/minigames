import json
import tempfile
import unittest
from pathlib import Path

from moonwell import (
    DAWN_THRESHOLD,
    GameState,
    MAKERS,
    OFFLINE_CAP_SECONDS,
    OFFLINE_EFFICIENCY,
    SaveStore,
    format_number,
)


class EconomyTest(unittest.TestCase):
    def test_tap_earns_glow_and_tracks_taps(self):
        state = GameState()
        amount = state.tap()
        self.assertEqual(amount, 1.0)
        self.assertEqual(state.glow, 1.0)
        self.assertEqual(state.lifetime_glow, 1.0)
        self.assertEqual(state.total_taps, 1)

    def test_maker_purchase_and_passive_tick(self):
        state = GameState(glow=100.0, lifetime_glow=100.0)
        quantity, cost = state.buy_maker(0, 1)
        self.assertEqual(quantity, 1)
        self.assertAlmostEqual(cost, MAKERS[0].base_cost)
        before = state.glow
        earned = state.tick(10.0)
        self.assertAlmostEqual(earned, MAKERS[0].base_rate * 10.0)
        self.assertAlmostEqual(state.glow, before + earned)

    def test_ten_item_bundle_matches_individual_costs(self):
        state = GameState(glow=1_000_000.0, lifetime_glow=1_000_000.0)
        bundle = state.bundle_cost(1, 10)
        individual_total = 0.0
        for _ in range(10):
            individual_total += state.bundle_cost(1, 1)
            state.makers[1] += 1
        self.assertAlmostEqual(bundle, individual_total)

    def test_max_buy_never_overspends(self):
        state = GameState(glow=12_345.0, lifetime_glow=12_345.0)
        quantity = state.maximum_affordable(2)
        self.assertGreater(quantity, 0)
        self.assertLessEqual(state.bundle_cost(2, quantity), state.glow)
        self.assertGreater(state.bundle_cost(2, quantity + 1), state.glow)
        bought, _ = state.buy_maker(2, "max")
        self.assertEqual(bought, quantity)
        self.assertGreaterEqual(state.glow, 0.0)

    def test_milestones_double_a_makers_whole_output(self):
        state = GameState(makers=[24, 0, 0, 0, 0])
        rate_at_24 = state.rate
        state.makers[0] = 25
        rate_at_25 = state.rate
        self.assertAlmostEqual(rate_at_25, MAKERS[0].base_rate * 25 * 2)
        self.assertGreater(rate_at_25, rate_at_24 * 2)

    def test_dawn_resets_run_and_grants_permanent_dew(self):
        state = GameState(
            glow=4 * DAWN_THRESHOLD,
            lifetime_glow=4 * DAWN_THRESHOLD,
            tap_level=4,
            makers=[12, 8, 3, 1, 0],
        )
        gained = state.greet_dawn()
        self.assertEqual(gained, 2)
        self.assertEqual(state.dew, 2)
        self.assertEqual(state.glow, 0.0)
        self.assertEqual(state.makers, [0] * len(MAKERS))
        self.assertEqual(state.tap_level, 0)
        self.assertEqual(state.global_multiplier, 1.5)


class SaveTest(unittest.TestCase):
    def test_save_round_trip(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "save.json"
            store = SaveStore(path)
            original = GameState(
                glow=321.5,
                lifetime_glow=654.0,
                dew=2,
                tap_level=3,
                makers=[4, 3, 2, 1, 0],
                total_taps=77,
                stars_caught=5,
            )
            store.save(original, now=1000.0)
            loaded, offline, error = store.load(now=1000.0)
            self.assertIsNone(error)
            self.assertEqual(offline, 0.0)
            self.assertEqual(loaded.to_dict(now=1000.0), original.to_dict(now=1000.0))

    def test_offline_progress_is_capped_and_half_speed(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "save.json"
            store = SaveStore(path)
            state = GameState(makers=[10, 0, 0, 0, 0])
            store.save(state, now=100.0)
            loaded, offline, error = store.load(now=100.0 + OFFLINE_CAP_SECONDS * 2)
            expected = state.rate * OFFLINE_CAP_SECONDS * OFFLINE_EFFICIENCY
            self.assertIsNone(error)
            self.assertAlmostEqual(offline, expected)
            self.assertAlmostEqual(loaded.glow, expected)

    def test_bad_save_starts_fresh(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "save.json"
            path.write_text("not json", encoding="utf-8")
            state, offline, error = SaveStore(path).load(now=1000.0)
            self.assertEqual(state.glow, 0.0)
            self.assertEqual(offline, 0.0)
            self.assertIsNotNone(error)

    def test_save_is_json(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "save.json"
            SaveStore(path).save(GameState(), now=123.0)
            self.assertEqual(json.loads(path.read_text())["version"], 1)


class FormattingTest(unittest.TestCase):
    def test_compact_number_suffixes(self):
        self.assertEqual(format_number(1_500), "1.50K")
        self.assertEqual(format_number(2_000_000), "2.00M")
        self.assertEqual(format_number(0), "0.00")


if __name__ == "__main__":
    unittest.main()
