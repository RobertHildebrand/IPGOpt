import unittest,random,tempfile
from pathlib import Path
from itertools import product
from collections import Counter
import ipgmodels as gm
import ipgopt
from test_select import exhaustive
from test_models import examples


def equilibria(game, actions):
    for x in product(*actions):
        if all(game.utility(i,x[i],x)>=game.utility(i,a,x)
               for i,L in enumerate(actions) for a in L):
            yield x


class Separate(unittest.TestCase):
    def test_bounds(self):
        rng=random.Random(7141)
        for _ in range(40):
            arcs=tuple((u,v,rng.randint(0,9),rng.randint(0,5)) for u,v in
                       [(0,1),(0,2),(1,3),(1,4),(2,3),(2,4),(3,5),(4,5)])
            g=gm.RoutingGame(3,5,arcs)
            bounds=gm.routing_bounds(g)
            for x in equilibria(g,[[(0,2,6),(0,3,7),(1,4,6),(1,5,7)]]*3):
                cnt=Counter(j for r in x for j in r)
                self.assertTrue(all(l<=cnt[j]<=bounds.upper[j] for j,l in enumerate(bounds.lower)))
            g=gm.AssignmentGame(tuple({j:rng.randint(0,9) for j in range(3) if not j or rng.random()<.7}
                                      for _ in range(4)),
                                tuple((rng.randint(0,4),rng.randint(0,5)) for _ in range(3)))
            bounds,options=gm.assignment_bounds(g)
            for x in equilibria(g,[[(j,) for j in row] for row in g.offers]):
                cnt=Counter(j for r in x for j in r)
                self.assertTrue(all(l<=cnt[j]<=bounds.upper[j] for j,l in enumerate(bounds.lower)))
                self.assertTrue(all(r[0] in options[i] for i,r in enumerate(x)))
            g=gm.InspectionGame((0,0,0,1,1,1),(rng.randrange(3),rng.randrange(3)),
                                tuple((rng.randrange(6),rng.randrange(6),rng.randint(1,6)) for _ in range(15)))
            y,n=gm.inspection_bounds(g)
            opts=[[tuple(j for j in range(6) if a>>j&1) for a in range(64)] for _ in range(2)]
            for x in equilibria(g,[[s for s in r if g.feasible(i,s)] for i,r in enumerate(opts)]):
                chosen=set().union(*x)
                self.assertTrue(y<=chosen and not n&chosen)

    def test_conflicts(self):
        g=gm.AssignmentGame(({0:1,1:8},{0:3,1:1},{0:2,1:2}),((1,2),(2,1)))
        for backend in gm.available():
            for game,actions in list(examples())+[(g,[[(0,),(1,)]]*3)]:
                for i in range(game.players):
                    for x in list(product(*actions))[:5]:
                        w=gm.separate(game,i,x,backend=backend)
                        true=max(game.utility(i,s,x)-game.utility(i,x[i],x) for s in actions[i])
                        self.assertEqual(w is not None,true>0)
                        if w:
                            for z in product(*actions):
                                if all(z[k]==s for k,s in w.fixed):
                                    self.assertGreaterEqual(game.utility(i,w.deviation,z)-game.utility(i,z[i],z),w.gain_lower)
                                    self.assertGreater(w.gain_lower,0)

    def test_implicit(self):
        rng=random.Random(417)
        with tempfile.TemporaryDirectory() as d:
            path=Path(d)/'g'
            for k in range(60):
                n=2+k%3;m=3
                caps=[rng.randint(0,6) for i in range(n)]
                rows=[[v for i in range(n) for v in (rng.randint(-5,8),rng.randint(1,5))]+
                      [rng.randint(-7,7) for _ in range(n*(n-1))] for _ in range(m)]
                path.write_text(f'{n} {m}\n'+' '.join(map(str,caps))+'\n'+
                                ''.join(f'{j} '+' '.join(map(str,r))+'\n' for j,r in enumerate(rows)))
                opt=exhaustive(n,m,caps,rows)
                for c in 'BDPACK':
                    out=ipgopt.implicit(path,config=c)
                    self.assertEqual(out['status'],'infeasible' if opt is None else 'optimal')
                    self.assertEqual(out['welfare'],opt)

    def test_exchange_rows(self):
        if 'highs' not in gm.available():self.skipTest('HiGHS unavailable')
        game,actions=next(examples())
        pne=list(equilibria(game,actions))
        for x in product(*actions):
            for i in range(2):
                cut=gm.exchange_cut(game,i,x)
                if not cut:continue
                a,op,rhs=cut.row(game)
                def lhs(z):
                    return sum(a.get(3*k+j,0) for k,s in enumerate(z) for j in s)
                self.assertLess(lhs(x),rhs)
                self.assertTrue(all(lhs(z)>=rhs for z in pne))
                for z in product(*actions):
                    if lhs(z)>=rhs:continue
                    choices=[game.utility(i,s,z) for s in actions[i]]
                    self.assertGreaterEqual(max(choices)-game.utility(i,z[i],z),cut.gain_lower)
