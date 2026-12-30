from pathlib import Path
import tempfile
import unittest
import ipgopt

class TestGuard(unittest.TestCase):
    def test_blocked_is_not_an_equilibrium(self):
        with tempfile.TemporaryDirectory() as tmp:
            p=Path(tmp)/'cycle.ipg'
            p.write_text('2 1\n1 1\n0 1 1 -1 1 -2 2\n')
            r=ipgopt.solve(p,method='approx-core',seconds=.05)
            self.assertGreater(r['blocked'],0)
            self.assertGreater(r['stalls'],0)
            self.assertEqual((r['regret'],r['lower_bound'],r['status']),(1,0,'time_limit'))

    def test_large_scales(self):
        with tempfile.TemporaryDirectory() as tmp:
            p=Path(tmp)/'scale.ipg'
            p.write_text('2 1\n1 1\n0 1 1 1000000000 1 1000000000 1\n')
            r=ipgopt.solve(p,method='approx-core')
            self.assertEqual((r['accepted'],r['regret']),(2,0))
