import random
import unittest

from switchyard import (
    DIFFICULTIES,
    Puzzle,
    apply_levers,
    generate_matrix,
    matrix_rank,
    solve_levers,
)


class LinearSystemTest(unittest.TestCase):
    def test_identity_rank(self):
        identity = [
            [True, False, False],
            [False, True, False],
            [False, False, True],
        ]
        self.assertEqual(matrix_rank(identity), 3)

    def test_solver_finds_expected_levers(self):
        matrix = [
            [True, True, False],
            [False, True, True],
            [True, True, True],
        ]
        expected = [True, False, True]
        delta = apply_levers([False, False, False], matrix, expected)
        self.assertEqual(solve_levers(matrix, delta), expected)

    def test_generated_wiring_is_full_rank(self):
        for size in (4, 6, 8):
            for seed in range(50):
                with self.subTest(size=size, seed=seed):
                    matrix = generate_matrix(size, random.Random(seed))
                    self.assertEqual(matrix_rank(matrix), size)
                    self.assertTrue(
                        all(
                            sum(matrix[signal][lever] for signal in range(size)) >= 2
                            for lever in range(size)
                        )
                    )


class PuzzleGenerationTest(unittest.TestCase):
    def test_puzzles_are_reproducible(self):
        first = Puzzle.create(DIFFICULTIES[1], seed=314159)
        second = Puzzle.create(DIFFICULTIES[1], seed=314159)
        self.assertEqual(first.matrix, second.matrix)
        self.assertEqual(first.base_signals, second.base_signals)
        self.assertEqual(first.target_signals, second.target_signals)
        self.assertEqual(first.solution, second.solution)

    def test_generated_solution_is_unique_and_in_difficulty_range(self):
        for difficulty in DIFFICULTIES:
            for seed in range(50):
                with self.subTest(difficulty=difficulty.name, seed=seed):
                    puzzle = Puzzle.create(difficulty, seed)
                    delta = [
                        puzzle.base_signals[index] ^ puzzle.target_signals[index]
                        for index in range(difficulty.size)
                    ]
                    solved = solve_levers(puzzle.matrix, delta)
                    self.assertEqual(solved, puzzle.solution)
                    self.assertGreaterEqual(sum(solved or []), difficulty.minimum_solution)
                    self.assertLessEqual(sum(solved or []), difficulty.maximum_solution)

    def test_hint_solution_works_from_mid_puzzle(self):
        puzzle = Puzzle.create(DIFFICULTIES[2], seed=42)
        puzzle.flip(0)
        puzzle.flip(3)
        puzzle.flip(7)
        useful = puzzle.useful_flips()
        self.assertIsNotNone(useful)
        for lever, needed in enumerate(useful or []):
            if needed:
                puzzle.flip(lever)
        self.assertTrue(puzzle.solved)

    def test_flipping_same_lever_twice_restores_signals(self):
        puzzle = Puzzle.create(DIFFICULTIES[0], seed=7)
        original = puzzle.signals
        puzzle.flip(2)
        puzzle.flip(2)
        self.assertEqual(puzzle.signals, original)


if __name__ == "__main__":
    unittest.main()
