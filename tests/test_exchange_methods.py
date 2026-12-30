import random
import unittest
from ipgmodels import available
from test_public import example, cycle
import ipgopt as ipg


POLICIES = tuple(f"{s}_{f}_{d}" for s in ("zr","bzr")
                 for f in ("exchange","residual") for d in ("root","tree")) + ("exchange_portfolio", "zr_exchange_adaptive", "bzr_exchange_adaptive")


class TestExchangeMethods(unittest.TestCase):
    def test_adaptive_sign(self):
        from ipgmodels.lazy import _exchange_scope
        for c, expected in [(0, "root"), (1, "root"), (-1, "tree")]:
            g = ipg.KnapsackGame((1,1), ((1,), (1,)), ((-1,), (2,)),
                                  (((0,), (0,)), ((c,), (0,))))
            self.assertEqual(_exchange_scope(g), expected)

    def test_scope(self):
        for method in ('zr_exchange','bzr_exchange','zr_residual','bzr_residual','zr_fractional','bzr_fractional') + POLICIES:
            with self.assertRaisesRegex(ValueError,'pure equilibrium'):
                example().solve(method=method,objective='min_regret')
            with self.assertRaisesRegex(ValueError,'knapsack'):
                cycle().solve(method=method,objective='max_welfare')

    @unittest.skipUnless('gurobi' in available(), 'requires gurobipy')
    def test_signed_against_enumeration(self):
        rand=random.Random(2901)
        games=[example()]
        for _ in range(14):
            g=ipg.Game()
            players=[g.add_player(str(i)) for i in range(2)]
            x=[p.add_vars(4) for p in players]
            for i,p in enumerate(players):
                p.add_constraint(sum(rand.randint(1,3)*v for v in x[i])<=4)
                p.maximize(sum(rand.randint(-3,7)*v+rand.randint(-9,9)*v*x[1-i][j]
                               for j,v in enumerate(x[i])))
            games.append(g)
        for g in games:
            ref=g.solve(method='exact',objective='max_welfare')
            for method in ('zr_exchange','bzr_exchange','zr_residual','bzr_residual','zr_fractional','bzr_fractional') + POLICIES:
                r=g.solve(method=method,objective='max_welfare')
                self.assertEqual((r.status,r.welfare),(ref.status,ref.welfare))
                if r.profile is not None:self.assertTrue(r.verify().is_equilibrium)

    @unittest.skipUnless('gurobi' in available(), 'requires gurobipy')
    def test_absence_and_integrality(self):
        from fractions import Fraction
        for cap in [1,Fraction(1,2)]:
            g=ipg.Game()
            a,b=g.add_player('A'),g.add_player('B')
            x,y=a.add_var(),b.add_var()
            a.add_constraint(x<=cap)
            b.add_constraint(y<=1)
            a.maximize(x-2*x*y)
            b.maximize(2*x*y-y)
            for method in ('zr_exchange','bzr_exchange','zr_residual','bzr_residual','zr_fractional','bzr_fractional') + POLICIES:
                for objective in ('max_welfare','equilibrium'):
                    if cap==1:
                        result=g.solve(method=method,objective=objective)
                        self.assertTrue(result.proves_nonexistence)
                    else:
                        with self.assertRaisesRegex(ValueError,'integral'):
                            g.solve(method=method,objective=objective)

class TestResidualRow(unittest.TestCase):
    def test_strict_dominance_and_binary_equivalence(self):
        from ipgmodels.separation import exchange_from_response
        from itertools import product
        # A weight-two item can be traded for a weight-four item.
        g = ipg.KnapsackGame((5,), ((2, 4, 4),), ((1, 3, 1),), (((0, 0, 0),),))
        cut = exchange_from_response(g, 0, ((0,),), (1,))
        self.assertEqual(cut.residual_load(g), (2, ((2, 2),)))
        def slack(bits, residual):
            row, op, rhs = cut.row(g, residual=residual)
            self.assertEqual(op, ">=")
            return sum(c * bits[j] for j, c in row.items()) - rhs
        for bits in product([0, 1], repeat=3):
            self.assertEqual(slack(bits, False) >= 0, slack(bits, True) >= 0)
        self.assertEqual(slack((1, 0, .5), False), 0)
        self.assertEqual(slack((1, 0, .5), True), -1)

    def test_one_for_two_with_opponent_literal(self):
        from ipgmodels.separation import exchange_from_response
        from itertools import product
        g = ipg.KnapsackGame((5, 5), ((1, 2, 2, 3),)*2,
                             ((3, 1, 1, 2), (0, 0, 0, 0)),
                             (((0,)*4, (0, 3, 0, 0)), ((0,)*4, (0,)*4)))
        cut = exchange_from_response(g, 0, ((0,), (1,)), (1, 2))
        self.assertEqual(cut.residual_load(g), (2, ((3, 2),)))
        row, _, rhs = cut.row(g, residual=True)
        for x in product([0, 1], repeat=8):
            accept = sum(c*x[j] for j,c in row.items()) >= rhs
            self.assertEqual(accept, not (x[:4] == (1,0,0,0) and x[5]))
        drop = exchange_from_response(g, 0, ((2,), (1,)), (1,))
        self.assertEqual(drop.residual_load(g), (1, ()))


class TestFractionalSeparator(unittest.TestCase):
    def test_residual_only_violation(self):
        from ipgmodels.separation import fractional_exchanges
        g = ipg.KnapsackGame((5,), ((2, 4, 4),), ((1, 3, 0),), (((0, 0, 0),),))
        x = [1., 0., .5]
        rows = fractional_exchanges(g, x, set())
        v, cut = next((v,c) for v,c in rows
                      if c.literals == ((0, 0, 1), (0, 1, 0)))
        self.assertAlmostEqual(v, .5)
        self.assertFalse(any(c.literals == cut.literals for _, c in
                             fractional_exchanges(g, x, set(), residual=False)))
        for residual, expected in [(False, 0), (True, -1)]:
            coeff, _, rhs = cut.row(g, residual=residual)
            self.assertEqual(sum(a*x[j] for j,a in coeff.items())-rhs, expected)

    def test_literal_order_is_canonical_across_nodes(self):
        from ipgmodels.separation import fractional_exchanges
        g = ipg.KnapsackGame((1, 2), ((1, 1),)*2, ((4, 1), (0, 0)),
                             (((0, 0), (-2, 2)), ((0, 0), (0, 0))))
        first = fractional_exchanges(g, [1, 0, .9, .8], set())
        second = fractional_exchanges(g, [1, 0, .8, .9], set())
        self.assertEqual(len(first), 1)
        self.assertEqual(first[0][1], second[0][1])
        seen = {(c.player, c.minimum_load, c.literals) for _,c in first}
        self.assertFalse(fractional_exchanges(g, [1, 0, .8, .9], seen))

    def test_enumerate_all_equilibria_against_fractional_rows(self):
        import itertools
        from ipgmodels.separation import fractional_exchanges
        rng = random.Random(3217)
        valid = 0
        for _ in range(15):
            n,m=2,3
            w=((1,2,1),(2,1,1))
            p=tuple(tuple(rng.randint(-3,6) for _ in range(m)) for _ in range(n))
            c=tuple(tuple(tuple(0 if i==h else rng.randint(-5,5) for _ in range(m))
                          for h in range(n)) for i in range(n))
            g=ipg.KnapsackGame((3,3), w,p,c)
            actions=[[a for a in itertools.product((0,1),repeat=m)
                      if sum(x*y for x,y in zip(a,w[i]))<=3] for i in range(n)]
            equilibria=[]
            for z in itertools.product(*actions):
                def u(i,a):
                    return sum(a[j]*(p[i][j]+c[i][1-i][j]*z[1-i][j]) for j in range(m))
                if all(u(i,z[i])==max(u(i,a) for a in actions[i]) for i in range(n)):
                    equilibria.append(z[0]+z[1])
            for _ in range(6):
                point=[.6*rng.random() for _ in range(n*m)]
                for violation,cut in fractional_exchanges(g,point,set()):
                    coeff,_,rhs=cut.row(g,residual=True)
                    self.assertGreater(violation,1e-6)
                    self.assertLess(sum(a*point[j] for j,a in coeff.items()),rhs)
                    for z in equilibria:
                        self.assertGreaterEqual(sum(a*z[j] for j,a in coeff.items()),rhs)
                        valid+=1
        self.assertGreater(valid,0)
