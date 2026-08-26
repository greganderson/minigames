import unittest

from glowgrid import (
    DIFFICULTIES,
    Puzzle,
    empty_grid,
    generate_grid,
    is_solved,
    press,
    solve,
)


class BoardRulesTest(unittest.TestCase):
    def test_corner_press_flips_three_cells(self):
        grid = empty_grid(4)
        press(grid, 0, 0)
        lit = {
            (row, column)
            for row in range(4)
            for column in range(4)
            if grid[row][column]
        }
        self.assertEqual(lit, {(0, 0), (0, 1), (1, 0)})

    def test_pressing_twice_restores_board(self):
        grid = empty_grid(5)
        original = [row[:] for row in grid]
        press(grid, 2, 2)
        press(grid, 2, 2)
        self.assertEqual(grid, original)

    def test_empty_board_is_solved(self):
        grid = empty_grid(5)
        self.assertTrue(is_solved(grid))
        self.assertEqual(solve(grid), [])


class GenerationTest(unittest.TestCase):
    def test_generation_is_reproducible(self):
        first = generate_grid(5, seed=8675309, minimum_solution=7)
        second = generate_grid(5, seed=8675309, minimum_solution=7)
        self.assertEqual(first, second)

    def test_generated_boards_meet_difficulty_and_are_solvable(self):
        for difficulty in DIFFICULTIES:
            for seed in range(12):
                with self.subTest(difficulty=difficulty.name, seed=seed):
                    grid = generate_grid(
                        difficulty.size,
                        seed,
                        minimum_solution=difficulty.minimum_solution,
                    )
                    solution = solve(grid)
                    self.assertIsNotNone(solution)
                    self.assertGreaterEqual(len(solution), difficulty.minimum_solution)
                    for move in solution or []:
                        press(grid, *move)
                    self.assertTrue(is_solved(grid))

    def test_solver_handles_progress_mid_puzzle(self):
        puzzle = Puzzle.create(DIFFICULTIES[1], seed=42)
        puzzle.flip((0, 0))
        puzzle.flip((3, 2))
        solution = solve(puzzle.cells)
        self.assertIsNotNone(solution)
        for move in solution or []:
            puzzle.flip(move)
        self.assertTrue(is_solved(puzzle.cells))


if __name__ == "__main__":
    unittest.main()
