import unittest

from snackfall import DIFFICULTIES, FallingThing, SnackfallEngine


def engine_for_test() -> SnackfallEngine:
    engine = SnackfallEngine(60, 24, DIFFICULTIES[1], seed=123)
    engine.spawn_timer = 999.0
    return engine


def drop_on_basket(engine: SnackfallEngine, kind: str) -> None:
    engine.falling.append(
        FallingThing(kind, engine.player_column, engine.catch_row - 0.5, 10.0)
    )
    engine.advance(0.1)


class MovementTest(unittest.TestCase):
    def test_movement_and_dash_stay_inside_walls(self):
        engine = engine_for_test()
        for _ in range(100):
            engine.move(-1)
        self.assertEqual(engine.player_column, 3)
        engine.dash()
        self.assertEqual(engine.player_column, 3)
        for _ in range(100):
            engine.move(1)
        self.assertEqual(engine.player_column, engine.width - 4)


class CatchingTest(unittest.TestCase):
    def test_snack_scores_and_builds_combo(self):
        engine = engine_for_test()
        drop_on_basket(engine, "snack")
        self.assertEqual(engine.score, 10)
        self.assertEqual(engine.combo, 1)
        self.assertEqual(engine.caught, 1)

    def test_fifth_combo_catch_uses_double_multiplier(self):
        engine = engine_for_test()
        engine.combo = 4
        drop_on_basket(engine, "snack")
        self.assertEqual(engine.combo, 5)
        self.assertEqual(engine.score, 20)
        self.assertEqual(engine.combo_multiplier, 2)

    def test_golden_snack_is_more_valuable(self):
        engine = engine_for_test()
        drop_on_basket(engine, "gold")
        self.assertEqual(engine.score, 35)

    def test_shield_blocks_one_hazard(self):
        engine = engine_for_test()
        drop_on_basket(engine, "shield")
        lives = engine.lives
        self.assertEqual(engine.shields, 1)
        drop_on_basket(engine, "hazard")
        self.assertEqual(engine.lives, lives)
        self.assertEqual(engine.shields, 0)
        self.assertEqual(engine.hazards_blocked, 1)

    def test_unshielded_hazard_costs_a_life_and_combo(self):
        engine = engine_for_test()
        engine.combo = 7
        drop_on_basket(engine, "hazard")
        self.assertEqual(engine.lives, engine.difficulty.lives - 1)
        self.assertEqual(engine.combo, 0)

    def test_missing_snack_breaks_combo(self):
        engine = engine_for_test()
        engine.combo = 6
        engine.falling.append(FallingThing("snack", 2, engine.catch_row - 0.5, 10.0))
        engine.advance(0.1)
        self.assertEqual(engine.combo, 0)
        self.assertEqual(engine.missed, 1)

    def test_losing_last_life_ends_game(self):
        engine = engine_for_test()
        engine.lives = 1
        drop_on_basket(engine, "hazard")
        self.assertTrue(engine.game_over)
        self.assertEqual(engine.lives, 0)


class ProgressionTest(unittest.TestCase):
    def test_level_increases_every_250_points(self):
        engine = engine_for_test()
        original_interval = engine.spawn_interval
        engine.score = 500
        engine.advance(0.0)
        self.assertEqual(engine.level, 3)
        self.assertLess(engine.spawn_interval, original_interval)
        self.assertGreater(engine.fall_speed, engine.difficulty.fall_speed)

    def test_seeded_spawns_are_reproducible(self):
        first = engine_for_test()
        second = engine_for_test()
        first.spawn_thing()
        second.spawn_thing()
        self.assertEqual(first.falling, second.falling)


if __name__ == "__main__":
    unittest.main()
