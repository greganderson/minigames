import unittest

from boolsmith import (
    DIFFICULTIES,
    Expression,
    Puzzle,
    RunState,
    assignments,
    signature,
)


class ExpressionTest(unittest.TestCase):
    def test_boolean_operators(self):
        a = Expression.variable("A")
        b = Expression.variable("B")
        values = {"A": True, "B": False}
        self.assertFalse(Expression.binary("and", a, b).evaluate(values))
        self.assertTrue(Expression.binary("or", a, b).evaluate(values))
        self.assertTrue(Expression.binary("xor", a, b).evaluate(values))
        self.assertFalse(Expression.negate(a).evaluate(values))

    def test_render_obeys_precedence(self):
        a = Expression.variable("A")
        b = Expression.variable("B")
        c = Expression.variable("C")
        expression = Expression.binary(
            "and",
            Expression.binary("or", a, b),
            Expression.negate(c),
        )
        self.assertEqual(expression.render(), "(A ∨ B) ∧ ¬C")

    def test_assignments_are_binary_counting_order(self):
        rows = assignments(("A", "B"))
        self.assertEqual(
            rows,
            [
                {"A": False, "B": False},
                {"A": False, "B": True},
                {"A": True, "B": False},
                {"A": True, "B": True},
            ],
        )

    def test_xor_signature(self):
        expression = Expression.binary(
            "xor", Expression.variable("A"), Expression.variable("B")
        )
        self.assertEqual(signature(expression, ("A", "B")), (False, True, True, False))


class GenerationTest(unittest.TestCase):
    def test_puzzles_are_reproducible(self):
        first = Puzzle.create(DIFFICULTIES[1], seed=8675309)
        second = Puzzle.create(DIFFICULTIES[1], seed=8675309)
        self.assertEqual(first, second)

    def test_exactly_one_candidate_matches(self):
        for difficulty in DIFFICULTIES:
            expected_variables = set("ABCD"[: difficulty.variable_count])
            for seed in range(75):
                with self.subTest(difficulty=difficulty.name, seed=seed):
                    puzzle = Puzzle.create(difficulty, seed)
                    matches = [
                        index
                        for index in range(4)
                        if puzzle.candidate_signature(index) == puzzle.target
                    ]
                    self.assertEqual(matches, [puzzle.correct_index])
                    self.assertTrue(
                        all(expression.variables == expected_variables for expression in puzzle.candidates)
                    )

    def test_wrong_candidates_have_counterexamples(self):
        puzzle = Puzzle.create(DIFFICULTIES[2], seed=42)
        for index in range(4):
            example = puzzle.counterexample(index)
            if index == puzzle.correct_index:
                self.assertIsNone(example)
            else:
                self.assertIsNotNone(example)
                values, actual, expected = example or ({}, False, False)
                self.assertNotEqual(actual, expected)
                self.assertEqual(
                    puzzle.candidates[index].evaluate(values),
                    actual,
                )


class ScoringTest(unittest.TestCase):
    def test_every_third_streak_step_increases_multiplier(self):
        run = RunState.create(DIFFICULTIES[0])
        self.assertEqual(run.answer(True), 100)
        self.assertEqual(run.answer(True), 100)
        self.assertEqual(run.answer(True), 200)
        self.assertEqual(run.score, 400)
        self.assertEqual(run.best_streak, 3)

    def test_wrong_answer_costs_life_and_resets_streak(self):
        run = RunState.create(DIFFICULTIES[1])
        run.answer(True)
        lives = run.lives
        self.assertEqual(run.answer(False), 0)
        self.assertEqual(run.lives, lives - 1)
        self.assertEqual(run.streak, 0)


if __name__ == "__main__":
    unittest.main()
