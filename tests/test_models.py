import unittest
from itertools import product
import ipgmodels as gm
from ipgmodels.backends import Model


def examples():
    games = [
        (
            gm.KnapsackGame(
                (2, 3),
                ((1, 1, 2), (1, 1, 2)),
                ((3, 1, 5), (4, 1, 1)),
                (((0, 0, 0), (-4, 2, -3)), ((3, -1, 1), (0, 0, 0))),
            ),
            range(3),
        ),
        (
            gm.RoutingGame(
                2,
                3,
                ((0, 1, 1, 1), (0, 2, 1, 2), (1, 3, 2, 1), (2, 3, 1, 1), (0, 3, 6, 0)),
            ),
            range(5),
        ),
        (
            gm.InspectionGame(
                (0, 0, 1, 1),
                (1, 1),
                ((0, 2, 7), (1, 3, 9), (0, 0, 3), (3, 1, 4), (2, 3, 5)),
            ),
            range(4),
        ),
    ]
    for g, ids in games:
        actions = [tuple(j for j in ids if (a >> j) & 1) for a in range(1 << len(ids))]
        yield g, [[a for a in actions if g.feasible(i, a)] for i in range(g.players)]


class TestModels(unittest.TestCase):
    def test_backends(self):
        if not gm.available():
            self.skipTest("no optional response backend is installed")
        for name in gm.available():
            for g, choices in examples():
                for x in product(*choices):
                    for i, options in enumerate(choices):
                        with self.subTest(name=name, game=type(g).__name__, x=x, i=i):
                            out = g.response(i, x, name)
                            self.assertEqual(
                                out.utility, max(g.utility(i, a, x) for a in options)
                            )

    def test_infeasible(self):
        with self.assertRaises(ValueError):
            Model((3,), (({0: 1}, "<=", 0),)).check([1.0])

    def test_single_pass_response(self):
        model = Model((1,), ())
        for raw in (0.6, 2):
            with self.assertRaises(ValueError):
                model.check(iter([raw]))
        self.assertEqual(model.check(iter([1.0])), (1,))

    def test_fractional(self):
        with self.assertRaises(ValueError):
            Model((3,), ()).check([0.5])

    def test_native(self):
        import ipgopt

        result = ipgopt.solve("examples/packing.ipg", method="block", seconds=0.01)
        self.assertEqual(
            result["regret"],
            ipgopt.verify("examples/packing.ipg", result["profile"])["regret"],
        )

    def test_sweep(self):
        if not gm.available():
            self.skipTest("no optional response backend is installed")
        g = gm.RoutingGame(2, 1, ((0, 1, 0, 1), (0, 1, 0, 1)))
        for name in gm.available():
            out = gm.dynamics(g, ((0,), (0,)), name)
            self.assertTrue(out.equilibrium)
            self.assertEqual(out.moves, 1)
            self.assertEqual(g.regret(out.profile, name), 0)
