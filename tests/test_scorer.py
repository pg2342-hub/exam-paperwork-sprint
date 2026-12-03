import unittest

from scorer import score


class Scorer(unittest.TestCase):
    def setUp(self):
        self.rows = score.load()

    def test_hours(self):
        w1 = next(r for r in self.rows if r["id"] == "W1")
        self.assertEqual(w1["hours_per_year"], round(6 * 60 * 250 * 52 * 0.6 / 60))

    def test_risk_gate_excludes(self):
        for name, w in score.PRESETS.items():
            ranked = score.score(self.rows, w)
            w9 = next(r for r in ranked if r["id"] == "W9")
            self.assertIsNone(w9["score"], name)
            self.assertEqual(ranked[-1]["id"], "W9")

    def test_ranks_are_dense(self):
        ranked = [r for r in score.score(self.rows, score.PRESETS["balanced"]) if r["score"] is not None]
        self.assertEqual([r["rank"] for r in ranked], list(range(1, len(ranked) + 1)))

    def test_weights_change_order(self):
        a = [r["id"] for r in score.score(self.rows, score.PRESETS["balanced"])]
        b = [r["id"] for r in score.score(self.rows, score.PRESETS["quick_wins"])]
        self.assertNotEqual(a, b)


if __name__ == "__main__":
    unittest.main()
