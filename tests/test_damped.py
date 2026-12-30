import unittest
from test_public import example
from ipgmodels import KnapsackGame


class TestDamped(unittest.TestCase):
    def test_equilibrium(self):
        r = example().solve(method="damped", seconds=1)
        self.assertTrue(r.verify().is_equilibrium)
        self.assertEqual(r.status, "equilibrium")

    def test_cycle_is_not_a_proof(self):
        g = KnapsackGame((1,1), ((1,),(1,)), ((1,),(-1,)),
                         (((0,),(-2,)),((2,),(0,))))
        r = g.solve(method="damped", seconds=.03)
        self.assertEqual(r.verify().regret, 1)
        self.assertEqual(r.status, "limit")
        self.assertFalse(r.proves_nonexistence)

    def test_welfare_guard(self):
        with self.assertRaises(ValueError):
            example().solve(method="damped", objective="max_welfare")
