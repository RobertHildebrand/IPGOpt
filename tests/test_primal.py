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
                                         primal_search=primal, seed_equilibrium=False, callback_stats=stats)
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
            r=example().solve(method="bzr", primal_search=True, seed_equilibrium=False, objective="max_welfare")
            self.assertEqual(r.status,"limit")
            self.assertIsNone(r.profile)

    def test_callback_timeout_keeps_seed(self):
        for method in ("zr", "bzr"):
            for objective in ("max_welfare", "equilibrium"):
                with patch("ipgmodels.lazy.response", side_effect=TimeoutError):
                    result = example().solve(method=method, objective=objective)
                self.assertTrue(result.verify().is_equilibrium)
                self.assertEqual(result.status, "incumbent" if objective == "max_welfare" else "equilibrium")

    def test_seed_survives_setup_timeout(self):
        with patch("ipgmodels.lazy.separate", side_effect=TimeoutError):
            r = example().solve(method="zr", objective="max_welfare")
            self.assertEqual(r.status, "incumbent")
            self.assertTrue(r.verify().is_equilibrium)
            self.assertFalse(r.is_certified)
            cold = example().solve(method="zr", objective="max_welfare", seed_equilibrium=False)
            self.assertIsNone(cold.profile)

    def test_user_start_preserved(self):
        with patch("ipgmodels.lazy.separate", return_value=(None,False,None)) as solve:
            r = example().solve(method="bzr", start=((),()), objective="max_welfare")
            self.assertEqual(solve.call_args.args[5], ((),()))
            self.assertIsNone(r.profile)

    def test_timeout_after_accepted_candidate_without_primal_search(self):
        from ipgmodels.lazy import response

        for method in ("zr", "bzr"):
            stats = {}

            def interrupt_after_first(*args):
                if stats["verified"]:
                    raise TimeoutError
                return response(*args)

            with patch("ipgmodels.lazy.response", side_effect=interrupt_after_first):
                r = example().solve(
                    method=method, objective="max_welfare", callback_stats=stats,
                    start=((1, 2), (0, 1)), seed_equilibrium=False,
                )
            # Some solver versions may finish before another callback is needed.
            self.assertIn(r.status, ("incumbent", "optimal"))
            self.assertEqual(r.welfare, 14)
            self.assertTrue(r.verify().is_equilibrium)
            if r.best_bound is not None:
                self.assertGreaterEqual(r.best_bound, 14)
