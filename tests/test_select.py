import itertools as it
import random
import tempfile
import unittest
from pathlib import Path
import ipgopt


def exhaustive(n, m, caps, rows, second=None):
    actions = [[a for a in it.product((0, 1), repeat=m)
                if sum(z*row[2*i+1] for z, row in zip(a, rows)) <= caps[i]
                and (second is None or sum(z*w[i] for z,w in zip(a,second[1:]))<=second[0][i])]
               for i in range(n)]
    def value(i, a, x):
        return sum(z*(row[2*i]+sum(x[k][j]*row[2*n+i*(n-1)+k-(k>i)]
                    for k in range(n) if k != i))
                   for j, (z, row) in enumerate(zip(a, rows)))
    best = None
    for x in it.product(*actions):
        u = [value(i, a, x) for i, a in enumerate(x)]
        if all(value(i, a, x) <= u[i] for i in range(n) for a in actions[i]):
            best = sum(u) if best is None else max(best, sum(u))
    return best


class Selection(unittest.TestCase):
    def test_enumeration(self):
        rng = random.Random(147)
        with tempfile.TemporaryDirectory() as d:
            path = Path(d)/'game'
            for k in range(60):
                n = 2+k%2
                m = 1+k%4
                caps = [rng.randint(0, 8) for i in range(n)]
                rows = [[v for i in range(n) for v in
                         (rng.randint(-3, 7), rng.randint(1, 4))]
                        + [rng.randint(-9, 9) for _ in range(n*(n-1))]
                        for j in range(m)]
                if k == 0:  # matching pennies
                    caps, rows = [1, 1], [[-1, 1, 1, 1, 2, -2]]
                opt = exhaustive(n, m, caps, rows)
                path.write_text(f'{n} {m}\n'+' '.join(map(str,caps))+'\n'+
                                ''.join(f'{j} '+' '.join(map(str,row))+'\n'
                                        for j,row in enumerate(rows)))
                for c in 'ABCDE':
                    r = ipgopt.select(path, config=c)
                    self.assertEqual(r['status'], 'optimal' if opt is not None else 'infeasible')
                    self.assertEqual(r['welfare'], opt)
                    self.assertEqual(r['upper'], opt)
                self.assertEqual(ipgopt.select(path, seconds=1e-12)['status'], 'limit')
