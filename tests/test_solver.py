import itertools
import random
import tempfile
import unittest
from pathlib import Path
from ipgopt import solve, verify


def random_case(path, rng, n, m):
    # Generate game data independently of the C++ parser.
    items, players = range(m), range(n)
    weights = [[rng.randint(1, 5) for j in items] for i in players]
    base = [[rng.randint(-8, 8) for j in items] for i in players]
    coeff = [[[rng.randint(-9, 9) if k != i else 0 for j in items]
              for k in players] for i in players]
    budget = [rng.randint(0, sum(row)) for row in weights]
    with path.open("w") as stream:
        print(n, m, file=stream)
        print(*budget, file=stream)
        for j in items:
            data = [j]
            for i in players:
                data.extend((base[i][j], weights[i][j]))
            data.extend(coeff[i][k][j] for i in players for k in players if i != k)
            print(*data, file=stream)

    # Only the tiny independent oracle lists actions explicitly.
    bits = list(itertools.product((0, 1), repeat=m))
    actions = [[y for y in bits if sum(y[j] * weights[i][j] for j in items)
                <= budget[i]] for i in players]

    def score(x):
        result = []
        for i in players:
            v = [base[i][j] + sum(coeff[i][k][j] * x[k][j] for k in players)
                 for j in items]
            result.append(max(sum((y[j]-x[i][j]) * v[j] for j in items)
                              for y in actions[i]))
        return result

    optimum = min(max(score(x)) for x in itertools.product(*actions))
    return optimum, score, actions


class TestSolver(unittest.TestCase):
    def test_exact_small(self):
        rng = random.Random(702)
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "sample"
            for run in range(60):
                n, m = [(1, 4), (2, 4), (3, 3), (4, 2)][run % 4]
                value, oracle, actions = random_case(path, rng, n, m)
                start = ["".join(map(str, rng.choice(a))) for a in actions]
                for method in ["exact", "brd", "weighted-core"]:
                    res = solve(path, method=method, start=start,
                                seconds=2 if method == "exact" else .01)
                    profile = [tuple(map(int, row)) for row in res["profile"]]
                    self.assertTrue(all(row in a for row, a in zip(profile, actions)))
                    self.assertEqual(res["player_regrets"], oracle(profile))
                    self.assertEqual(res["regret"], max(oracle(profile)))
                    self.assertLessEqual(res["lower_bound"], value)
                    self.assertGreaterEqual(res["regret"], value)
                    if method == "exact":
                        self.assertEqual(res["status"], "optimal")
                        self.assertEqual(res["regret"], value)
                        self.assertEqual(res["lower_bound"], value)

    def test_weighted_core_dispatch(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "scale.ipg"
            path.write_text("2 2\n1 1\n0 4 1 5 1 2 3\n1 2 1 1 1 2 3\n")
            for method, selected in (("auto", "potential"), ("core", "core"),
                                     ("weighted-core", "weighted-core")):
                result = solve(path, method=method, seconds=1)
                self.assertEqual(result["selected"], selected)
                self.assertEqual(result["regret"], 0)
                self.assertEqual(verify(path, result["profile"])["regret"], 0)
            start = ["01", "01"]
            result = solve(path, method="weighted-core", seconds=0, start=start)
            self.assertEqual(result["profile"], start)
            self.assertEqual(result["player_regrets"], verify(path, start)["player_regrets"])
            path.write_text("2 2\n1 1\n0 4 1 5 1 2 3\n1 2 1 1 1 2 4\n")
            self.assertEqual(solve(path, method="weighted-core")["selected"], "core")
        result = solve("examples/cycle.ipg", method="weighted-core", seconds=.01)
        self.assertEqual(result["selected"], "core")
        self.assertEqual(result["status"], "time_limit")
        self.assertEqual(result["regret"], 1)

    def test_no_equilibrium(self):
        res = solve("examples/cycle.ipg", method="exact")
        self.assertEqual(res["lower_bound"], 1)
        self.assertEqual(res["regret"], 1)
        self.assertEqual(res["status"], "optimal")
        res = solve("examples/cycle.ipg", method="exact", seconds=0)
        self.assertEqual(res["status"], "time_limit")
        self.assertEqual(res["lower_bound"], 0)

    def test_integer_width(self):
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp) / "wide"
            p.write_text("1 4\n4\n" + "".join(f"{j} 1000000000 1\n" for j in range(4)))
            self.assertEqual(verify(p, ["0000"])["regret"], 4000000000)

    def test_invalid(self):
        for x in [["111","000"], ["010","01!"], ["000"], ["000","0"]]:
            with self.assertRaises(ValueError):
                verify("examples/packing.ipg", x)
        with self.assertRaises(ValueError):
            solve("examples/packing.ipg", seconds=-1)
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp) / "bad"
            for malformed in ["", "1 1 0 0 1 0", "1 1 1 0 1 1 trailing"]:
                p.write_text(malformed)
                with self.assertRaises(ValueError):
                    solve(p)

    def test_brd(self):
        res = solve("examples/packing.ipg", seconds=1)
        self.assertEqual(res["regret"], 0)
        self.assertEqual(verify("examples/packing.ipg", res["profile"])["regret"], 0)

    def test_local(self):
        res = solve("examples/cycle.ipg", method="local", seconds=.1)
        self.assertGreater(res["neighborhoods"], 0)
        self.assertEqual(res["regret"], 1)
        self.assertEqual(res["lower_bound"], 0)
        self.assertEqual(res["status"], "time_limit")
        rng = random.Random(901)
        with tempfile.TemporaryDirectory() as d:
            path = Path(d) / "g"
            for _ in range(10):
                exact, score, actions = random_case(path, rng, 3, 3)
                ans = solve(path, method="local", seconds=.02)
                x = [tuple(map(int,row)) for row in ans["profile"]]
                self.assertTrue(all(row in a for row, a in zip(x, actions)))
                self.assertEqual(ans["player_regrets"], score(x))
                self.assertGreaterEqual(ans["regret"], exact)

    def test_auto(self):
        res = solve("examples/cycle.ipg", method="auto")
        self.assertEqual((res["selected"], res["lower_bound"]), ("exact",1))
        with tempfile.TemporaryDirectory() as d:
            path = Path(d) / "g"
            path.write_text("2 1 1 1 0 1 1 1 1 -2 -2")
            res = solve(path, method="auto")
            self.assertEqual((res["selected"], res["regret"]), ("potential",0))
            path.write_text("2 9 1 1\n" + "".join(
                f"{j} -1 1 1 1 2 -2\n" for j in range(9)))
            res = solve(path, method="auto", seconds=.02)
            self.assertEqual(res["selected"], "local")
            self.assertEqual(verify(path,res["profile"])["regret"],res["regret"])

    def test_scaled_potential(self):
        def write(path, scale, item_scale=lambda j: 1, sign=lambda i, k: 1):
            n, m, rng = len(scale), 12, random.Random(5)
            with path.open("w") as f:
                print(n, m, file=f)
                print(*[14] * n, file=f)
                for j in range(m):
                    data = [j]
                    for i in range(n):
                        data += [rng.randint(1, 9), rng.randint(1, 5)]
                    # c[i,k,j] = scale[i] times a value shared by the pair
                    pair = {(i, k): rng.randint(1, 6) for i in range(n) for k in range(i)}
                    for i in range(n):
                        for k in range(n):
                            if i != k:
                                data.append(scale[i] * sign(i, k) * pair[max(i, k), min(i, k)]
                                            * (item_scale(j) if i > k else 1))
                    print(*data, file=f)

        with tempfile.TemporaryDirectory() as d:
            path = Path(d) / "g"
            write(path, (6, 10, 15, 7))
            res = solve(path, method="auto", seconds=2)
            self.assertEqual((res["selected"], res["regret"]), ("potential", 0))
            self.assertEqual(verify(path, res["profile"])["regret"], 0)
            # The ratio between two players must not depend on the item.
            write(path, (6, 10, 15, 7), item_scale=lambda j: 1 + j % 2)
            self.assertEqual(solve(path, method="auto", seconds=.01)["selected"], "brd")
            # Opposite signs rule out positive scales.
            write(path, (6, 10, 15, 7), sign=lambda i, k: 1 if i > k else -1)
            self.assertEqual(solve(path, method="auto", seconds=.01)["selected"], "brd")
            # Ratios 2, 2 and 2 around a three-cycle are inconsistent.
            row = " ".join(["1 1"] * 3 + ["1 2 2 1 1 2"])
            path.write_text("3 101 9 9 9\n" + "".join(f"{j} {row}\n" for j in range(101)))
            self.assertEqual(solve(path, method="auto", seconds=.01)["selected"], "brd")

    def test_conservative_dispatch(self):
        with tempfile.TemporaryDirectory() as d:
            path = Path(d) / "g"
            for n, m, expected in [(4,4,"exact"), (4,5,"brd"),
                                   (3,100,"local"), (2,101,"brd")]:
                pairs = ["1", "1"] * n
                interactions = ["1"] + ["0"] * (n*(n-1)-1)
                row = " ".join(pairs + interactions)
                path.write_text(f"{n} {m}\n" + "1 " * n + "\n" + "".join(
                    f"{j} {row}\n" for j in range(m)))
                res = solve(path, method="auto", seconds=.03)
                self.assertEqual(res["selected"], expected)
                self.assertEqual(verify(path,res["profile"])["regret"], res["regret"])

    def test_pareto(self):
        res = solve("examples/seven.ipg", method="pareto")
        self.assertEqual((res["status"],res["regret"],res["lower_bound"]),("optimal",4,4))
        self.assertEqual(verify("examples/seven.ipg",res["profile"])["regret"],4)
        self.assertEqual(solve("examples/seven.ipg",method="pareto",seconds=0)["status"],"time_limit")
        with self.assertRaises(ValueError):
            solve("examples/packing.ipg", method="pareto")
        rng = random.Random(719)
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "g"
            for n in [1,2,3,4,5]:
                for _ in range(6):
                    m=3
                    with p.open("w") as f:
                        print(n,m,file=f)
                        print(*([m]*n),file=f)
                        for j in range(m):
                            print(j,*(t for i in range(n) for t in (rng.randint(-6,6),1)),
                                  *(rng.randint(-8,8) for _ in range(n*(n-1))),file=f)
                    if n>4:
                        with self.assertRaises(ValueError):
                            solve(p,method="pareto")
                        continue
                    ans = solve(p,method="pareto")
                    self.assertEqual(ans["status"],"optimal")
                    self.assertEqual(ans["regret"], solve(p,method="exact")["lower_bound"])
                    self.assertEqual(ans["regret"],verify(p,ans["profile"])["regret"])

    def test_pareto_guard(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "g"
            with p.open("w") as f:
                print("2 13 13 13",file=f)
                for j in range(13):
                    w=2**j
                    print(j,-w,1,w,1,2*w,-2*w,file=f)
            ans=solve(p,method="pareto",seconds=5)
            self.assertEqual(ans["status"],"memory_limit")
            self.assertEqual(ans["lower_bound"],0)
