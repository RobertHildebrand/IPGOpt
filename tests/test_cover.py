from pathlib import Path
import itertools, random, tempfile, unittest, subprocess, json
import ipgopt
from importlib.util import find_spec


class TestCover(unittest.TestCase):
    def test_pricing(self):
        rng = random.Random(972)
        with tempfile.TemporaryDirectory() as td:
            for k in range(35):
                g = Path(td) / "game"
                n = 2 + k % 2
                m = 2 + k % 3
                with g.open("w") as out:
                    print(n, m, file=out)
                    print(*(rng.randint(0, 16) for _ in range(n)), file=out)
                    for j in range(m):
                        print(
                            j,
                            *[
                                v
                                for _ in range(n)
                                for v in (rng.randint(-8, 8), rng.randint(1, 6))
                            ],
                            *[rng.randint(-9, 9) for _ in range(n * (n - 1))],
                            file=out
                        )
                a = ipgopt.solve(g, method="exact", seconds=2)
                self.assertEqual(a["status"], "optimal")
                for c in ("box", "adaptive", "pack", "pivot", "deep", "long"):
                    b = ipgopt.price_bound(g, mode=c, seconds=0.025)
                    self.assertLessEqual(b["lower"], a["regret"])
                self.assertLessEqual(
                    ipgopt.slack_bound(g, mode="exchange", seconds=0.025)["lower"],
                    a["regret"],
                )
                x = json.loads(
                    subprocess.check_output(
                        [ipgopt._BINARY.with_name("complete"), g, "1", *["0" * m] * n]
                    )
                )
                self.assertTrue(x["exhausted"])
                self.assertEqual(ipgopt.verify(g, x["profile"])["regret"], a["regret"])
                if k < 5 and find_spec("ortools") and find_spec("numpy"):
                    r = ipgopt.min_regret(g, seconds=0.3)
                    self.assertIn(r["direct"], ("certified", "open", "time", "not run"))
                    self.assertEqual(r["direct"] == "certified", bool(r["tree"]))
                    self.assertEqual(r["regret"], a["regret"])
                    self.assertEqual(r["status"], "optimal")
