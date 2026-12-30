import itertools
from pathlib import Path
import random
import tempfile
import unittest
import ipgopt


class ComponentTests(unittest.TestCase):
    def solve(self, data, **kw):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp)/'sample.ipg'
            path.write_text(data)
            return ipgopt.solve(path, method='component-core', **kw)

    def test_ties_survive(self):
        r=self.solve('2 1\n1 1\n0 0 1 1 1 0 0\n',seconds=.1)
        self.assertEqual((r['fixed_bits'],r['parts'],r['largest'],r['regret']),(1,1,1,0))

    def test_negative_and_overweight(self):
        r=self.solve('2 2\n1 2\n0 -3 1 2 1 2 0\n1 100 2 -1 1 0 20\n')
        self.assertEqual((r['fixed_bits'],r['regret']),(4,0))
        self.assertEqual(r['profile'],['00','10'])

    def test_trap(self):
        r=self.solve('2 2\n1 1\n0 1 1 -1 1 -2 2\n1 -1 1 -1 1 100 100\n')
        self.assertEqual((r['largest'],r['enumerations'],r['regret']),(2,1,0))
        self.assertEqual(r['profile'],['01','01'])

    def test_conditional_failure(self):
        r=self.solve('3 1\n1 1 1\n0 0 1 1 1 -1 1 0 0 2 -2 0 2\n',seconds=.2,seed=41)
        self.assertGreater(r['restarts'],0)
        self.assertEqual((r['parts'],r['largest'],r['profile']),(2,2,['1','1','1']))

    def test_no_false_certificate(self):
        r=self.solve('2 1\n1 1\n0 1 1 -1 1 -2 2\n',seconds=.03)
        self.assertEqual((r['status'],r['regret'],r['lower_bound']),('time_limit',1,0))

    def test_dag_random(self):
        rng=random.Random(39039)
        for _ in range(20):
            n,m=5,4
            order=rng.sample(range(n),n)
            c=[[[rng.randint(-7,7) if order[h]<order[i] else 0 for j in range(m)]
                for h in range(n)] for i in range(n)]
            p=[[rng.randint(-5,5) for j in range(m)] for i in range(n)]
            lines=['5 4','2 2 2 2 2']
            for j in range(m):
                vals=[v for i in range(n) for v in (p[i][j],1)]
                lines.append(' '.join(map(str,[j]+vals+[c[i][h][j] for i in range(n) for h in range(n) if i!=h])))
            r=self.solve('\n'.join(lines)+'\n',start=['1100']*5)
            self.assertEqual((r['selected'],r['regret']),('dag',0))
            for i,row in enumerate(r['profile']):
                values=[p[i][j]+sum(c[i][h][j]*int(r['profile'][h][j]) for h in range(n)) for j in range(m)]
                pay=sum(int(bit)*v for bit,v in zip(row,values))
                self.assertEqual(pay,max(sum(x*v for x,v in zip(y,values)) for y in itertools.product((0,1),repeat=m) if sum(y)<=2))
