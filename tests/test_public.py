from itertools import product
import random, unittest
import ipgopt as ipg
from ipgmodels import available
from ipgmodels.special import potential


def example():
    g = ipg.Game()
    a, b = g.add_player("Alice"), g.add_player("Bob")
    x = a.add_vars(3)
    y = b.add_vars(3)
    a.add_constraint(2 * x[0] + x[1] + 3 * x[2] <= 4)
    b.add_constraint(ipg.xsum(y) <= 2)
    a.maximize(5 * x[0] + 3 * x[1] + 4 * x[2] - 2 * x[0] * y[0])
    b.maximize(4 * y[0] + 6 * y[1] + 2 * y[2] - 3 * x[1] * y[1])
    return g


def cycle():
    g = ipg.Game()
    a, b = g.add_player("A"), g.add_player("B")
    x, y = a.add_var(), b.add_var()
    a.maximize(x + y - 2 * x * y)
    b.minimize(x + y - 2 * x * y)
    return g


class TestAPI(unittest.TestCase):
    def test_model(self):
        g = example()
        self.assertEqual(g.analyze()["family"], "knapsack")
        for m in ["weighted_core", "open_core", "guard20", "component_core", "adaptive_open", "adaptive_potential", "approx_core", "brd", "core", "auto", "exact"]:
            r = ipg.solve(g, method=m)
            self.assertTrue(r.verify().is_equilibrium)
            self.assertEqual(ipg.verify(g, r.profile).regret, 0)
        for m in ["deletion", "exact", "auto"]:
            r = g.solve(objective="max_welfare", method=m)
            self.assertEqual((r.best_bound, r.welfare, r.is_certified), (14, 14, True))
        self.assertEqual(g.solve(objective="min_regret").regret, 0)

    def test_no_equilibrium(self):
        g = cycle()
        self.assertFalse(g.solve(max_sweeps=2).is_certified)
        for objective in ("equilibrium", "max_welfare", "min_regret"):
            r = g.solve(objective=objective, method="exact")
            self.assertTrue(r.proves_nonexistence)
            self.assertFalse(r.is_equilibrium)
            if objective == "min_regret":
                self.assertEqual(r.regret, 1)
            else:
                self.assertIsNone(r.profile)

    def test_constraints(self):
        g = ipg.Game()
        a, b = g.add_player("x"), g.add_player("y")
        x, y = a.add_vars(2), b.add_vars(2)
        a.add_constraint(sum(x) == 1)
        a.add_constraint(x[0] >= 0)
        b.add_constraint(sum(y) <= 1)
        a.minimize(0.5 * x[0] + x[1] * y[0])
        b.maximize(3 * y[1] + 2 * y[0] * x[1])
        self.assertEqual(g.analyze()["family"], "binary")
        r = g.solve(method="exact", objective="max_welfare")
        self.assertTrue(r.verify().is_equilibrium)
        for row in (x[0] + y[1] <= 2, x[0] * x[1] <= 1):
            with self.assertRaises(ValueError):
                a.add_constraint(row)
        with self.assertRaises(ValueError):
            g.verify(((), ()))
        with self.assertRaises(ValueError):
            g.solve(method="core")
        with self.assertRaises(ValueError):
            g.solve(method="brd", objective="max_welfare")
        with self.assertRaises(ValueError):
            g.solve(seconds=0)
        self.assertFalse(g.solve(seconds=1e-12, method="exact").is_certified)
        with self.assertRaises(ValueError):
            a.maximize(ipg.Game().add_player("C").add_var())
        with self.assertRaises(ValueError):
            a.maximize(x[0] * x[1] * y[1])

    def test_templates(self):
        k = ipg.KnapsackGame(
            (1, 1), ((1,), (1,)), ((1,), (1,)), (((0,), (-2,)), ((-2,), (0,)))
        )
        self.assertEqual(ipg.solve(k).method, "weighted-core")
        self.assertEqual(k.solve(objective="max_welfare").welfare, 1)
        for backend in ["enumerate", *available()]:
            self.assertTrue(
                example().solve(method="brd", backend=backend).verify().is_equilibrium
            )

    def test_groups(self):
        rng = random.Random(172)
        for _ in range(40):
            a = rng.randrange(2, 10)
            costs = tuple((rng.randint(1, 5), rng.randint(0, 2)) for _ in range(3))
            g = ipg.CournotGame(a, costs)

            def profit(q, i):
                c, d = costs[i]
                return q[i] * (a - sum(q) - c - d * q[i])

            best = max(
                sum(profit(q, i) for i in range(3))
                for q in product(range(a + 1), repeat=3)
                if all(
                    profit(q, i) >= profit(q[:i] + (v,) + q[i + 1 :], i)
                    for i in range(3)
                    for v in range(a + 1)
                )
            )
            self.assertEqual(g.solve(objective="max_welfare").welfare, best)
            self.assertTrue(g.solve().verify().is_equilibrium)

    def test_special(self):
        rng = random.Random(197)
        for _ in range(24):
            g = ipg.AssignmentGame(
                tuple(
                    {
                        j: rng.randint(-2, 4)
                        for j in range(3)
                        if j == 0 or rng.randrange(2)
                    }
                    for _ in range(4)
                ),
                tuple((rng.randint(0, 3), rng.randint(0, 2)) for j in range(3)),
            )
            r = g.solve(objective="min_potential")
            self.assertEqual(
                r.best_bound,
                min(potential(g, tuple((j,) for j in y)) for y in product(*g.offers)),
            )
            h = ipg.RoutingGame(
                3,
                3,
                tuple(
                    (u, v, rng.randint(0, 3), rng.randint(0, 2))
                    for u, v in [(0, 1), (1, 2), (2, 3), (0, 2), (1, 3)]
                ),
            )
            r = h.solve(objective="min_potential")
            self.assertEqual(
                r.best_bound,
                min(
                    potential(h, y)
                    for y in product([(0, 1, 2), (0, 4), (3, 2)], repeat=3)
                ),
            )
            f = ipg.InspectionGame(
                (0, 0, 1, 1),
                (1, 1),
                tuple(
                    (rng.randint(0, 3), rng.randint(0, 3), rng.randint(1, 8))
                    for _ in range(6)
                ),
            )
            self.assertEqual(
                f.solve(objective="max_welfare").welfare,
                f.solve(method="exact", objective="max_welfare").welfare,
            )

    @unittest.skipUnless("gurobi" in available(), "optional Gurobi")
    def test_lazy(self):
        games = [
            example(),
            cycle(),
            ipg.InspectionGame(
                (0, 0, 1, 1),
                (1, 1),
                ((0, 2, 7), (1, 3, 9), (0, 0, 3), (3, 1, 4), (2, 3, 5)),
            ),
            ipg.RoutingGame(2, 1, ((0, 1, 1, 2), (0, 1, 2, 1))),
            ipg.AssignmentGame(({0: 2, 1: 4}, {0: 1, 1: 3}), ((1, 1), (1, 3))),
        ]
        for g in games:
            for objective in ["max_welfare", "min_regret", "equilibrium"]:
                ref = g.solve(method="exact", objective=objective)
                for m in ["zr", "bzr"]:
                    r = g.solve(method=m, objective=objective)
                    self.assertEqual(
                        (r.status, r.best_bound), (ref.status, ref.best_bound)
                    )

    def test_multiple_constraints_and_fractional_effects(self):
        # Here the two buyers share different pairs of indices.
        from fractions import Fraction

        g = ipg.Game()
        a, b = g.add_player("A"), g.add_player("B")
        x, y = a.add_vars(3), b.add_vars(2)
        a.add_constraint(sum(x) >= 1)
        a.add_constraint(x[0] + 2 * x[2] <= 2)
        a.add_constraint(x[1] - x[0] <= 0)
        b.add_constraint(sum(y) == 1)
        a.maximize(Fraction(1, 3) * x[0] + 2 * x[2] * y[0] - x[0] * x[1] + y[1])
        b.maximize(-x[2] * y[0] + 2 * y[1])
        answer = g.solve(method="exact", objective="max_welfare")
        self.assertEqual(answer.welfare, Fraction(10, 3))
        for backend in available():
            self.assertEqual(answer.verify(backend=backend).regret, 0)
        if "gurobi" in available():
            self.assertEqual(
                g.solve(method="bzr", objective="max_welfare").welfare, answer.welfare
            )
