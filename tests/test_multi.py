import unittest
from importlib.util import find_spec
import ipgopt
from test_joint import cycle


@unittest.skipUnless(find_spec("ortools"), "requires OR-Tools")
class MultiBound(unittest.TestCase):
    def test_one_for_two(self):
        g=ipgopt.KnapsackGame((2,2), ((2,1,1),(2,1,1)),
            ((3,2,2),(1,0,0)), (((0,0,0),(2,0,0)),((-2,0,0),(0,0,0))))
        self.assertEqual(ipgopt.regret_bound(g)["lower"],0)
        self.assertEqual(ipgopt.regret_bound(g,method="multi")["lower"],1)
        self.assertEqual(g.solve(method="exact",objective="min_regret").regret,1)

    def test_weight_classes_and_repeated_items(self):
        for g in [cycle(2),ipgopt.KnapsackGame((1,),((1,1),),((2,5),),(((0,0),),)),
                  ipgopt.KnapsackGame((0,),((1,),),((0,),),(((0,),),))]:
            r=ipgopt.regret_bound(g,method="multi")
            self.assertEqual(r["lower"],g.solve(method="exact",objective="min_regret").regret)

    def test_options(self):
        with self.assertRaises(ValueError):
            ipgopt.regret_bound(cycle(),method="invalid")
        r=ipgopt.regret_bound(cycle(),method="multi",seconds=1e-10)
        self.assertEqual((r["status"],r["lower"]),("BUILD_LIMIT",0))
