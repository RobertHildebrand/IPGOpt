"""Callback ablations. Compare the full solution, not the callback's report."""
import random
import unittest
from unittest.mock import patch
from ipgmodels import available, KnapsackGame
from test_public import example, cycle


class CallbackOptions(unittest.TestCase):
    def test_scope(self):
        with self.assertRaisesRegex(ValueError, "explicit"):
            example().solve(method="auto", primal_search=True)
        with self.assertRaisesRegex(ValueError, "pure equilibrium"):
            example().solve(method="bzr", objective="min_regret", primal_search=True)
        with self.assertRaises(TypeError):
            example().solve(method="zr", callback_stats=[])


@unittest.skipUnless("gurobi" in available(), "requires Gurobi")
class Primal(unittest.TestCase):
    def test_offers_and_rows(self):
        for method in ("zr", "bzr"):
            for primal in (True, False):
                stats = {}
                result = example().solve(objective="max_welfare", method=method,
                                         primal_search=primal, callback_stats=stats)
                self.assertEqual((result.status, result.welfare), ("optimal", 14))
                self.assertTrue(result.verify().is_equilibrium)
                self.assertEqual(stats["offers"] > 0, primal)
                self.assertEqual(stats["trajectory_rows"] > 0, method == "bzr")
                self.assertGreater(stats["rejected"], 0)

    def test_cycle(self):
        for method in ("zr", "bzr"):
            stats = {}
            r = cycle().solve(method=method, primal_search=True, callback_stats=stats)
            self.assertTrue(r.proves_nonexistence)
            self.assertEqual(stats["offers"], 0)
            self.assertIsNone(stats["first_verified_at"])

    def test_random(self):
        rng = random.Random(2912)
        for n in [2, 3]:
            for _ in range(8):
                g = KnapsackGame((2,)*n, ((1,1,2),)*n,
                    tuple(tuple(rng.randint(-3,5) for _ in range(3)) for i in range(n)),
                    tuple(tuple(tuple(rng.randint(-6,6) if i!=k else 0 for _ in range(3))
                                for k in range(n)) for i in range(n)))
                exact = g.solve(method="exact", objective="max_welfare")
                for method in ("zr","bzr","zr_exchange","bzr_exchange"):
                    r = g.solve(method=method, primal_search=True, objective="max_welfare",
                                start=tuple(() for _ in range(n)))
                    self.assertEqual((r.status,r.welfare),(exact.status,exact.welfare))
                    if r.profile is not None:
                        self.assertTrue(r.verify().is_equilibrium)

    def test_timeout_is_not_a_proof(self):
        with patch("ipgmodels.lazy.response", side_effect=TimeoutError):
            r=example().solve(method="bzr", primal_search=True, objective="max_welfare")
            self.assertEqual(r.status,"limit")
            self.assertIsNone(r.profile)
