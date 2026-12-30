from importlib.util import find_spec
import unittest
import ipgopt
from test_public import example


def cycle(t=1):
    return ipgopt.KnapsackGame((1,1), ((1,), (1,)), ((t,),(-t,)),
                               (((0,),(-2*t,)), ((2*t,),(0,))))


class TestJoint(unittest.TestCase):
    def test_early_success(self):
        result = example().solve(method="joint", seconds=1)
        self.assertEqual(result.verify().regret, 0)
        self.assertEqual(result.status, "equilibrium")

    def test_unresolved(self):
        for obj in ("equilibrium", "min_regret"):
            result = cycle(3).solve(method="joint", objective=obj, seconds=.05)
            self.assertEqual(result.status, "limit")
            self.assertEqual(result.verify().regret, 3)
            self.assertFalse(result.proves_nonexistence)

    def test_no_welfare(self):
        with self.assertRaises(ValueError):
            example().solve(method="joint", objective="max_welfare")

    @unittest.skipUnless(find_spec("ortools"), "requires OR-Tools")
    def test_cp(self):
        for t in (1,3):
            r = ipgopt.regret_bound(cycle(t), seconds=2)
            self.assertEqual(r["lower"], t)
        self.assertEqual(ipgopt.regret_bound(example())["lower"], 0)
        with self.assertRaises(ValueError):
            ipgopt.regret_bound(example(), seconds=0)

    @unittest.skipUnless(find_spec("ortools"), "requires OR-Tools")
    def test_relaxation_gap(self):
        # A cheap item and a profitable pair can make one-for-one checks weak.
        g = ipgopt.KnapsackGame((2,2), ((2,1,1),(2,1,1)),
            ((3,2,2),(1,0,0)), (((0,0,0),(2,0,0)),((-2,0,0),(0,0,0))))
        r = ipgopt.regret_bound(g)
        exact = g.solve(method="exact",objective="min_regret")
        self.assertEqual((r["lower"], exact.regret), (0, 1))
