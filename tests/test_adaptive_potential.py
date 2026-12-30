import tempfile
import unittest
from pathlib import Path
import ipgopt

class AdaptivePotential(unittest.TestCase):
    def test_dispatch(self):
        # Ten reciprocal items. Replace one by a mismatched pair.
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / 'scale.ipg'
            for value, selected in [(10,'exact-potential'), (11,'strict'),
                                    (20,'relaxed'), (90,'restart-repair')]:
                path.write_text('2 10\n10 10\n'+''.join(
                    f'{i} 1 1 1 1 10 {value if i==0 else 10}\n' for i in range(10)))
                r=ipgopt.solve(path,method='adaptive-potential')
                self.assertEqual(r['selected'],selected)
                self.assertAlmostEqual(r['discrepancy'],(value-10)/(190+value),places=6)
                self.assertEqual(ipgopt.verify(path,r['profile'])['regret'],0)

    def test_inactive_conflict(self):
        with tempfile.TemporaryDirectory() as directory:
            path=Path(directory)/'inactive.ipg'
            path.write_text('2 1\n1 1\n0 1 2 1 1 -6 3\n')
            r=ipgopt.solve(path,method='adaptive-potential')
            self.assertEqual((r['selected'],r['discrepancy'],r['regret']),('strict',0,0))

    def test_releases_do_not_certify(self):
        with tempfile.TemporaryDirectory() as directory:
            path=Path(directory)/'cycle.ipg'
            path.write_text('2 2\n2 2\n0 1 1 -1 1 -2 2\n1 1 1 1 1 20 20\n')
            r=ipgopt.solve(path,method='adaptive-potential',seconds=.05)
            self.assertEqual((r['selected'],r['regret'],r['lower_bound']),('relaxed',1,0))
            self.assertGreater(r['released'],0)
            self.assertEqual(r['released'],(r['blocked']+r['released'])//4)

    def test_adaptive_open_threshold(self):
        # 17/23 discrepancy 6/40 exactly at 15%. 17/24 is above.
        with tempfile.TemporaryDirectory() as directory:
            path=Path(directory)/'threshold.ipg'
            for y,expected in [(17,'exact-potential'),(22,'uninterrupted'),
                               (23,'uninterrupted'),(24,'open-repair')]:
                # Keep the anchor ratio 1 via two additional unit pairs.
                path.write_text(f'2 3\n3 3\n0 1 1 1 1 15 {y-2}\n1 1 1 1 1 1 1\n2 1 1 1 1 1 1\n')
                r=ipgopt.solve(path,method='adaptive-open')
                self.assertEqual((r['selected'],r['regret'],r['blocked'],r['restarts']),(expected,0,0,0))

    def test_arbitrarily_small_ratio_can_cycle(self):
        with tempfile.TemporaryDirectory() as directory:
            path=Path(directory)/'cycle.ipg'
            path.write_text('2 2\n2 2\n0 1 1 -1 1 -2 2\n1 1 1 1 1 10000 10000\n')
            r=ipgopt.solve(path,method='adaptive-open',seconds=.04)
            self.assertLess(r['discrepancy'],.001)
            self.assertEqual((r['selected'],r['regret'],r['lower_bound'],r['restarts'],r['blocked']),('uninterrupted',1,0,0,0))
