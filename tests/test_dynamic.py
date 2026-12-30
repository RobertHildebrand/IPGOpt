import unittest
from importlib.util import find_spec
import ipgopt as ipg
from test_joint import cycle

@unittest.skipUnless(find_spec("ortools"), "requires OR-Tools")
class Dynamic(unittest.TestCase):
    def test_separation(self):
        g=ipg.KnapsackGame((2,2), ((2,1,1),(2,1,1)),
            ((3,2,2),(1,0,0)), (((0,0,0),(2,0,0)),((-2,0,0),(0,0,0))))
        t=[]
        r=ipg.regret_bound(g,method='dynamic',trace=t)
        self.assertEqual((r['lower'],r['status'],r['relaxation']),(1,'OPTIMAL',1))
        self.assertGreater(r['cuts'],0)
        self.assertEqual(len(t),r['rounds'])
        self.assertTrue(any(len(c['add'])==2 for s in t for c in s['cuts']))
        self.assertEqual(sum(len(s['cuts']) for s in t),r['cuts'])

    def test_no_cuts(self):
        r=ipg.regret_bound(cycle(3),method='dynamic')
        self.assertEqual((r['lower'],r['cuts']),(3,0))

    def test_options(self):
        with self.assertRaises(TypeError):
            ipg.regret_bound(cycle(),method='dynamic',trace={})
        self.assertEqual(ipg.regret_bound(cycle(),method="dynamic",seconds=1e-10)['lower'],0)
