import random
import tempfile
import unittest
from pathlib import Path
import ipgopt
from test_select import exhaustive


class Strategic(unittest.TestCase):
    def test_against_profile_enumeration(self):
        rng = random.Random(939)
        with tempfile.TemporaryDirectory() as folder:
            g = Path(folder)/'game'
            for t in range(120):
                n = 2+t%2
                m = rng.randint(1, 4 if n==3 else 6)
                b = [rng.randint(0,9) for _ in range(n)]
                rows = [[v for _ in range(n) for v in
                         (rng.randint(-4,7),rng.randint(1,5))]
                        + [rng.randint(-9,9) for _ in range(n*(n-1))]
                        for _ in range(m)]
                g.write_text(f'{n} {m}\n'+' '.join(map(str,b))+'\n'+
                             ''.join(f'{j} '+' '.join(map(str,row))+'\n'
                                     for j,row in enumerate(rows)))
                value = exhaustive(n,m,b,rows)
                for c in ('J','T','S','W'):
                    a = ipgopt.strategic(g, config=c)
                    self.assertEqual(a['status'],'infeasible' if value is None else 'optimal')
                    self.assertEqual(a['welfare'],value)
                    if a['profile']:
                        self.assertEqual(ipgopt.verify(g,a['profile'])['regret'],0)
            g.write_text('2 1\n1 1\n0 1 1 1 1 0 0\n')
            for c in 'TSJ':
                with self.assertRaises(ValueError):
                    ipgopt.strategic(g,config=c,start=['0','0'])
                self.assertEqual(ipgopt.strategic(g,config=c,start=['1','1'])['welfare'],2)
                self.assertEqual(ipgopt.strategic(g,config=c,seconds=1e-10)['status'],'limit')
            trace = Path(folder)/'proof'
            ipgopt.strategic(g,config='S',trace=trace)
            self.assertTrue(trace.read_text().strip())

    def test_jump(self):
        g = Path(__file__).with_name('jump.txt')
        s = ipgopt.strategic(g,config='S')
        j = ipgopt.strategic(g,config='J')
        self.assertEqual(s['status'],'infeasible')
        self.assertEqual(j['status'],s['status'])
        self.assertGreater(j['skipped'],0)
        self.assertLess(j['nodes'],s['nodes'])
