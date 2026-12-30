"""Regression tests for the R16 software review."""
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import ipgopt

try:
    if ipgopt.__package__:
        from ipgopt import column_pool as pool
    else:
        import column_pool as pool
except ModuleNotFoundError as exc:
    if exc.name not in ("numpy", "ortools"):
        raise
    pool = None


class TestPotential(unittest.TestCase):
    def test_large_scale_forest(self):
        # Each additional edge multiplies the scale by 10^9. The isolated
        # player checks that each connected component gets its own root.
        n = 11
        with tempfile.TemporaryDirectory() as tmp:
            game = Path(tmp) / "chain"
            for forward, backward in [(1, 10**9), (10**9, 1), (-1, -10**9)]:
                coefficients = [
                    forward if k == i+1 and k < n-1 else
                    backward if i == k+1 and i < n-1 else 0
                    for i in range(n) for k in range(n) if i != k
                ]
                game.write_text(f"{n} 1\n" + "1 " * n + "\n0 " +
                                "1 1 " * n + " ".join(map(str, coefficients)) + "\n")
                result = ipgopt.solve(game, method="auto", seconds=1)
                self.assertEqual(result["selected"], "potential")
                self.assertEqual(ipgopt.verify(game, result["profile"])["regret"], 0)


@unittest.skipUnless(pool, "requires the combined extra")
class TestPool(unittest.TestCase):
    def test_column_limits(self):
        with tempfile.TemporaryDirectory() as tmp:
            game = Path(tmp) / "input"
            for row in ("1001 1 0 1", "1 1 -1001 1", "1 0 1 1", "1 1 1 1 0"):
                game.write_text(f"2 1\n1 1\n0 {row} 0 0\n")
                with self.assertRaises(ValueError):
                    pool.read(game)

    def test_combined_seed(self):
        original = pool.cp.CpSolver.solve
        seen = []
        def capture(solver, model):
            seen.append(solver.parameters.random_seed)
            return original(solver, model)
        with patch.object(pool.cp.CpSolver, "solve", capture):
            for args in ({}, {"seed": 41}):
                result = ipgopt.min_regret("examples/cycle.ipg", seconds=1, **args)
                self.assertEqual(result["regret"], 1)
                self.assertEqual(result["direct"], "certified")
        self.assertEqual(seen, [139, 41])
