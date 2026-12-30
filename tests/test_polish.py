import tempfile,unittest,random,itertools
from pathlib import Path
import ipgopt

class TestPolish(unittest.TestCase):
    def test_bounds(self):
        rng=random.Random(4827)
        positive=0
        with tempfile.TemporaryDirectory() as d:
            g=Path(d)/'game'
            for h in range(60):
                n=2+h%2;m=3
                caps=[rng.randint(0,10) for i in range(n)]
                if h%5==0:caps=[20]*n
                w=[[rng.randint(1,5) for j in range(m)] for i in range(n)]
                p=[[rng.randint(-4,6) for j in range(m)] for i in range(n)]
                a=[[[rng.randint(-8,8) if k!=i else 0 for j in range(m)] for k in range(n)] for i in range(n)]
                with g.open('w') as f:
                    print(n,m,file=f);print(*caps,file=f)
                    for j in range(m):
                        print(j,*[v for i in range(n) for v in (p[i][j],w[i][j])],*[a[i][k][j] for i in range(n) for k in range(n) if i!=k],file=f)
                X=[[x for x in itertools.product([0,1],repeat=m) if sum(u*v for u,v in zip(w[i],x))<=caps[i]] for i in range(n)]
                def regret(x,i):
                    v=[p[i][j]+sum(x[k][j]*a[i][k][j] for k in range(n)) for j in range(m)]
                    return max(sum((y[j]-x[i][j])*v[j] for j in range(m)) for y in X[i])
                opt=min(max(regret(x,i) for i in range(n)) for x in itertools.product(*X))
                for c in ('local','dual','swap'):
                    lower=ipgopt.slack_bound(g,mode=c)['lower']
                    self.assertTrue(0<=lower<=opt)
                    positive+=int(lower>0)
                if h<12:
                    for c in ('polish','sparse'):
                        r=ipgopt.solve(g,method=c,seconds=.02)
                        self.assertEqual(r['regret'],ipgopt.verify(g,r['profile'])['regret'])
                        self.assertGreaterEqual(r['regret'],opt)
        self.assertGreater(positive,0)
