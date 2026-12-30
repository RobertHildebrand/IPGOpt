import json
import unittest
from unittest.mock import patch

from ipgmodels.engine import Result
from test_public import example, cycle


class AgenticTests(unittest.TestCase):
    def test_advisor_after_verification(self):
        history = []

        def advise(ctx):
            json.dumps(ctx)
            history.append(ctx)
            if ctx["history"]:
                self.assertEqual(ctx["history"][0]["regret"], "0")
                self.assertNotIn("brd", ctx["actions"])
                return "exact"
            return "brd"

        game = example()
        r = game.solve(method="agentic", objective="max_welfare", advisor=advise)
        self.assertEqual(r.status, "optimal")
        self.assertEqual(r.verify().welfare, 14)
        self.assertEqual(len(history), 2)
        self.assertEqual([s["method"] for s in r.trace], ["brd", "exact"])
        self.assertLess(history[1]["remaining_seconds"], history[0]["remaining_seconds"])

    @patch("ipgmodels.advisor.OllamaAdvisor.__call__", new=lambda self,c: "brd")
    def test_cycle(self):
        r = cycle().solve(method="agentic", backend="enumerate")
        self.assertTrue(r.proves_nonexistence)
        self.assertIsNone(r.profile)
        self.assertEqual(r.trace[0]["status"], "limit")

    def test_guardrails(self):
        with self.assertRaises(ValueError):
            example().solve(advisor=lambda c: "brd")
        with self.assertRaises(ValueError):
            example().solve(method="agentic", objective="min_regret")

        def bad(ctx):
            ctx["actions"].append("unregistered")
            return "unregistered"

        with self.assertRaisesRegex(ValueError, "offered"):
            example().solve(method="agentic", advisor=bad)

    def test_timeout(self):
        g = example()
        found = g.solve(method="brd")
        limit = Result("limit", "max_welfare", "deletion", "", 0, None, g)
        with patch("ipgmodels.agentic.solve_game", side_effect=[found, limit]) as run:
            r = g.solve(method="agentic", objective="max_welfare",
                        advisor=lambda c: "deletion" if c["history"] else "brd")
        self.assertEqual(run.call_args.kwargs["start"], found.profile)
        self.assertEqual(r.status, "incumbent")
        self.assertFalse(r.is_certified)
        self.assertIsNone(r.best_bound)
        self.assertTrue(r.verify().is_equilibrium)

    def test_expired(self):
        r = cycle().solve(method="agentic", seconds=1e-12)
        self.assertEqual(r.status, "limit")
        self.assertFalse(r.proves_nonexistence)

    def test_auto_unchanged(self):
        self.assertEqual(example().solve().trace, ())

    @patch("ipgmodels.advisor.OllamaAdvisor.__call__", new=lambda self,c: "exact")
    def test_all_strict_two_by_two_response_maps(self):
        # Independently list mutual best responses using the two truth tables.
        from itertools import product
        import ipgopt as ipg
        for a, b, c, d in product(range(2), repeat=4):
            g = ipg.Game()
            first, second = g.add_player("P"), g.add_player("Q")
            x, y = first.add_var(), second.add_var()
            first.maximize((2*a-1)*x + 2*(b-a)*x*y)
            second.maximize((2*c-1)*y + 2*(d-c)*x*y)
            scores = [(2*a-1)*i + (2*c-1)*j + 2*(b-a+d-c)*i*j
                      for i, j in product(range(2), repeat=2)
                      if i == (a, b)[j] and j == (c, d)[i]]
            r = g.solve(method="agentic", objective="max_welfare", backend="enumerate")
            if scores:
                self.assertEqual(r.status, "optimal")
                self.assertEqual(r.verify().welfare, max(scores))
            else:
                self.assertTrue(r.proves_nonexistence)

    def test_offline_and_local_model(self):
        g = example()
        with patch("ipgmodels.advisor.OllamaAdvisor.__call__", return_value="brd") as call:
            offline = g.solve(method="adaptive", objective="max_welfare")
            call.assert_not_called()
            guided = g.solve(method="agentic")
            call.assert_called_once()
        self.assertEqual(offline.trace[0]["method"], "deletion")
        self.assertEqual(offline.verify().welfare, 14)
        self.assertEqual(guided.trace[0]["source"], "ollama")
        self.assertEqual(guided.trace[0]["method"], "brd")
        self.assertTrue(guided.verify().is_equilibrium)

    def test_local_timeout(self):
        with patch("ipgmodels.advisor.OllamaAdvisor.__call__", side_effect=TimeoutError):
            r = example().solve(method="agentic", objective="max_welfare")
        self.assertEqual(r.trace[0]["source"], "fallback-TimeoutError")
        self.assertEqual(r.verify().welfare, 14)

    def test_adaptive_cycle(self):
        r = cycle().solve(method="adaptive", backend="enumerate")
        self.assertEqual([s["method"] for s in r.trace], ["brd","exact"])
        self.assertTrue(r.proves_nonexistence)
