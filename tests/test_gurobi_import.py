import importlib.util
import unittest
from fractions import Fraction
import ipgopt as ipg


@unittest.skipUnless(importlib.util.find_spec("gurobipy"), "optional gurobipy")
class TestImport(unittest.TestCase):
    def setUp(self):
        import gurobipy as gp

        self.env = gp.Env(empty=True)
        self.addCleanup(self.env.dispose)
        self.env.setParam("OutputFlag", 0)
        self.env.start()
        self.m = gp.Model("existing", env=self.env)
        self.addCleanup(self.m.dispose)
        self.m.Params.Threads = 1
        self.gp = gp

    def test_roundtrip(self):
        m = self.m
        x = m.addVars(3, name="x", vtype="B")
        y = m.addVars(3, name="y", vtype="B")
        m.addConstr(2 * x[0] + x[1] + 3 * x[2] <= 4)
        m.addConstr(y.sum() <= 2)
        alice = 5 * x[0] + 3 * x[1] + 4 * x[2] - 2 * x[0] * y[0]
        bob = 4 * y[0] + 6 * y[1] + 2 * y[2] - 3 * x[1] * y[1]
        m.setObjective(x.sum() + y.sum(), self.gp.GRB.MINIMIZE)
        m.optimize()
        g = ipg.Game.from_gurobi(
            m, players={"Alice": x, "Bob": y}, payoffs={"Alice": alice, "Bob": bob}
        )
        self.assertEqual(g.profile_from_gurobi(), ((), ()))
        self.assertEqual(g.verify(g.profile_from_gurobi()).regret, 10)
        self.assertEqual(g.analyze()["family"], "knapsack")
        r = g.solve(objective="max_welfare")
        self.assertEqual((r.welfare, r.profile), (14, ((1, 2), (0, 1))))
        self.assertEqual(g.gurobi_values(r)[x[1]], 1)
        self.assertEqual(g.gurobi_values(r)[y[2]], 0)
        self.assertEqual((m.NumConstrs, m.NumVars, m.ObjVal), (2, 6, 0))
        self.assertEqual(g.profile_from_gurobi(), ((), ()))
        x[1].UB = 0
        m.update()
        self.assertEqual(g.solve(objective="max_welfare").welfare, 14)

    def test_matrix_blocks(self):
        import numpy as np

        x = self.m.addMVar(2, vtype="B")
        y = self.m.addMVar(2, vtype="B")
        self.m.addConstr(x.sum() == 1)
        self.m.addConstr(y.sum() >= 1)
        g = ipg.from_gurobi(
            self.m,
            {"A": x, "B": y},
            costs={"A": x @ y + 0.25, "B": np.array([1, 3]) @ y},
        )
        r = g.solve(method="exact", objective="max_welfare")
        self.assertEqual(r.profile, ((1,), (0,)))
        self.assertEqual(r.payoffs, (Fraction(-1, 4), -1))
        self.assertEqual(
            g.solve(method="bzr", objective="max_welfare").welfare, r.welfare
        )

    def test_shared_and_fixed(self):
        x = self.m.addVar(vtype="B", lb=1, name="same")
        y = self.m.addVar(vtype="B", name="same")
        self.m.setObjective(2 * x - y + 3)
        g = ipg.from_gurobi(self.m, {"a": x, "b": y}, shared_objective=True)
        self.assertEqual(g.solve().payoffs, (-4, -4))
        with self.assertRaises(ValueError):
            g.verify(((), ()))
        with self.assertRaises(ValueError):
            g.profile_from_gurobi()
        self.m.ModelSense = -1
        other = ipg.from_gurobi(self.m, {"a": x, "b": y}, shared_objective=True)
        self.assertEqual(other.solve().payoffs, (5, 5))
        with self.assertRaises(ValueError):
            other.gurobi_values(g.solve())

    def test_invalid_ownership(self):
        x = self.m.addVar(vtype="B")
        y = self.m.addVar(vtype="B")
        for owners in [{"a": x}, {"a": [x, y], "b": x}, {"a": [], "b": y}]:
            with self.assertRaises(ValueError):
                ipg.from_gurobi(self.m, owners, shared_objective=True)
        with self.assertRaises(ValueError):
            ipg.from_gurobi(self.m, {"a": x, "b": y})
        with self.assertRaises(ValueError):
            ipg.from_gurobi(self.m, {"a": x, "b": y}, payoffs={"a": y})
        with self.gp.Model(env=self.env) as other:
            z = other.addVar(vtype="B")
            other.update()
            with self.assertRaises(ValueError):
                ipg.from_gurobi(self.m, {"a": x, "b": y}, payoffs={"a": z, "b": x})
        self.m.addConstr(x + y <= 1, name="shared_cap")
        with self.assertRaisesRegex(ValueError, "shared_cap"):
            ipg.from_gurobi(self.m, {"a": x, "b": y}, shared_objective=True)

    def test_reject_unsupported(self):
        x = self.m.addVar(vtype="B")
        y = self.m.addVar()

        def convert():
            return ipg.from_gurobi(self.m, {"a": x, "b": y}, shared_objective=True)

        with self.assertRaisesRegex(ValueError, "binary"):
            convert()
        y.VType = "B"
        q = self.m.addQConstr(x * y <= 1)
        with self.assertRaisesRegex(ValueError, "quadratic constraints"):
            convert()
        self.m.remove(q)
        self.m.addGenConstrIndicator(x, True, y <= 0)
        with self.assertRaisesRegex(ValueError, "indicator"):
            convert()

    def test_duplicate_terms_and_absence(self):
        x = self.m.addVar(vtype="B")
        y = self.m.addVar(vtype="B")
        d = x * x + y * y - x * y - y * x
        g = ipg.from_gurobi(self.m, {"a": x, "b": y}, payoffs={"a": d, "b": -d})
        no = g.solve(method="exact")
        self.assertTrue(no.proves_nonexistence)
        with self.assertRaises(ValueError):
            g.gurobi_values(no)
        self.assertEqual(g.solve(method="exact", objective="min_regret").regret, 1)
