import random
import tempfile
import unittest
from pathlib import Path
import ipgopt
from test_select import exhaustive


class Resources(unittest.TestCase):
    def test_private_budgets(self):
        rng = random.Random(444)
        with tempfile.TemporaryDirectory() as d:
            game, second = Path(d)/'g', Path(d)/'z'
            def save(path, data):
                path.write_text(''.join(' '.join(map(str, r))+'\n' for r in data))
            for case in range(100):
                n = 2+case%2
                m = rng.randint(2, 5 if n == 2 else 4)
                caps = [rng.randint(0, 9) for _ in range(n)]
                rows = [[v for _ in range(n) for v in
                        (rng.randint(-8, 10),rng.randint(1, 5))]
                        + [rng.randint(-12, 12) for _ in range(n*(n-1))]
                        for _ in range(m)]
                save(game,[[n,m],caps]+[[j]+r for j,r in enumerate(rows)])
                z = [[rng.randint(0, 7) for _ in range(n)] for _ in range(m+1)]
                save(second,z)
                for other in [None,second]:
                    opt = exhaustive(n,m,caps,rows,z if other else None)
                    for c in 'PRLT':
                        r = ipgopt.resources(game,second=other,config=c)
                        self.assertEqual(r['welfare'],opt,(case,other,c))
                        self.assertEqual(r['status'],'optimal' if opt is not None else 'infeasible')
            second.write_text('-1')
            with self.assertRaises(ValueError):
                ipgopt.resources(game,second=second)
            self.assertEqual(ipgopt.resources(game,seconds=1e-12)['status'],'limit')
