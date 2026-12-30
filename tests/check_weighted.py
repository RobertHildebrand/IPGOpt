"""Compare auto dispatch to exact rational scales and test 12 Type A games.

Run from IPGOpt with python -I tests/check_weighted.py after installing the wheel.
"""
import random
import tempfile
from collections import Counter
from fractions import Fraction
from pathlib import Path
import ipgopt


def consistent(rows):
    n = len(rows[0])
    scale = {}
    for root in range(n):
        if root in scale:
            continue
        scale[root] = Fraction(1)
        # Propagate all equalities until every reachable player has a scale.
        for _ in range(n):
            for mat in rows:
                for i in range(n):
                    for k in range(n):
                        a, b = mat[i][k], mat[k][i]
                        if not a and not b:
                            continue
                        if a*b <= 0:
                            return False
                        if i in scale:
                            val = scale[i]*Fraction(b, a)
                            if scale.setdefault(k, val) != val:
                                return False
    return True


def check_small(path):
    r = random.Random(265)
    counts = Counter()
    n = 4
    for z in range(80):
        scale = [r.randint(1,19) for _ in range(n)]
        rows = []
        for j in range(5):
            a = [[0]*n for _ in range(n)]
            for i in range(n):
                for k in range(i):
                    shared = 1 if z<10 else r.randint(-3,3)
                    a[i][k], a[k][i] = shared*scale[i], shared*scale[k]
            rows.append(a)
        if z%2:
            rows[0][0][1] += 1
        with path.open("w") as f:
            print(n, len(rows), file=f)
            print(*([1]*n), file=f)
            for j, mat in enumerate(rows):
                print(j, *([1,1]*n), *(v for i,row in enumerate(mat)
                      for k,v in enumerate(row) if i!=k), file=f)
        result = ipgopt.solve(path, method="auto", seconds=.01)
        pred = result["selected"]=="potential"
        combined = ipgopt.solve(path, method="weighted-core", seconds=.01)
        assert combined["selected"] == ("weighted-core" if pred else "core")
        assert combined["player_regrets"] == ipgopt.verify(path, combined["profile"])["player_regrets"]
        counts[consistent(rows),pred] += 1
        if pred:
            assert ipgopt.verify(path, result["profile"])["regret"]==0
    print("Rational oracle vs dispatch", counts, flush=True)
    assert counts[True, True]==counts[False, False]==40


def check_type_a(path):
    for n,m,seconds in [(40,200,3),(80,400,6)]:
        for cap in (2,5):
            for rep in (1,2,3):
                seed = n*100+cap*10+rep
                r = random.Random(seed)
                weights = [[r.randint(1,8) for _ in range(m)] for _ in range(n)]
                scale = [r.randint(1,100) for _ in range(n)]
                with path.open("w") as f:
                    print(n,m,file=f)
                    print(*(sum(w)*cap//10 for w in weights),file=f)
                    for j in range(m):
                        print(j, *(v for i in range(n) for v in (r.randint(1,100),weights[i][j])),
                              *(s for s in scale for _ in range(n-1)), file=f)
                a = ipgopt.solve(path, method="auto", seconds=seconds, seed=17)
                score = ipgopt.verify(path, a["profile"])["regret"]
                print(n,m,cap,seed,seconds,a["selected"],a["sweeps"],score,flush=True)
                assert a["selected"]=="potential" and score==a["regret"]==0


if __name__ == "__main__":
    if not __debug__:
        raise SystemExit("Enable assertions")
    with tempfile.TemporaryDirectory() as directory:
        path = Path(directory)/"case.ipg"
        check_small(path)
        check_type_a(path)
