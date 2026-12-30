"""Structure detection and lossless translations to and from knapsack files."""

from fractions import Fraction
from math import gcd

from . import AssignmentGame, InspectionGame, KnapsackGame, RoutingGame
from .algebra import Game, xsum


def as_knapsack(g):
    if isinstance(g, KnapsackGame):
        return g
    if not isinstance(g, Game) or not g.players:
        return None
    n = len(g.players)
    m = len(g.players[0].names)
    if not m or n * n * m > 20000000:
        return None
    caps, weights, profits, effects = [], [], [], []
    for i, p in enumerate(g.players):
        if len(p.names) != m or len(p.constraints) != 1:
            return None
        r = p.constraints[0]
        b = -r.expr.terms.get((), 0)
        w = tuple(r.expr.terms.get(((i, j),), 0) for j in range(m))
        if r.sense != "<=" or b < 0 or min(w) <= 0:
            return None
        v = [0] * m
        c = [[0] * m for _ in range(n)]
        for key, z in p.payoff.terms.items():
            if len(key) == 1 and key[0][0] == i:
                v[key[0][1]] = z
            elif (
                len(key) == 2 and key[0][1] == key[1][1] and i in (key[0][0], key[1][0])
            ):
                c[key[0][0] + key[1][0] - i][key[0][1]] = z
            else:
                return None
        caps.append(b)
        weights.append(w)
        profits.append(tuple(v))
        effects.append(tuple(map(tuple, c)))
    return KnapsackGame(tuple(caps), tuple(weights), tuple(profits), tuple(effects))


def fits(k, deletion=False):
    if k is None:
        return False
    n, m = k.players, len(k.weights[0])
    if (
        n > 512
        or m > 100000
        or n * n * m > 20000000
        or (deletion and (n > 3 or m > 128))
    ):
        return False

    def ok(x):
        return int(x) == x and abs(x) <= 10**9

    for i, w in enumerate(k.weights):
        if min(w) <= 0 or not all(map(ok, (*w, k.capacity[i], *k.profit[i]))):
            return False
        if not all(ok(z) for a in k.effects[i] for z in a):
            return False
        unit = gcd(*map(int, w))
        b = min(k.capacity[i], sum(w)) // unit
        if b > 2000000 or (b + 1) * m > 500000000:
            return False
        if deletion and (
            max(w) > 100000
            or any(
                abs(v) + sum(abs(row[j]) for row in k.effects[i]) > 1000000
                for j, v in enumerate(k.profit[i])
            )
        ):
            return False
    return True


def weighted(k):
    # Potential increments must agree after scaling on every interaction edge.
    edges = [[] for _ in range(k.players)]
    for i in range(k.players):
        for h in range(i):
            ratio = None
            for a, b in zip(k.effects[i][h], k.effects[h][i]):
                if a == b == 0:
                    continue
                if a * b <= 0:
                    return False
                q = Fraction(a) / Fraction(b)
                if ratio is not None and ratio != q:
                    return False
                ratio = q
            if ratio is not None:
                edges[i].append((h, ratio))
                edges[h].append((i, 1 / ratio))
    scales = {}
    for root in range(k.players):
        if root in scales:
            continue
        scales[root] = 1
        todo = [root]
        while todo:
            i = todo.pop()
            for h, q in edges[i]:
                value = scales[i] * q
                if h in scales:
                    if scales[h] != value:
                        return False
                else:
                    scales[h] = value
                    todo.append(h)
    return True


def write_game(k, path):
    if not fits(k):
        raise ValueError("Outside native knapsack limits")
    n, m = k.players, len(k.weights[0])
    with path.open("w") as out:
        print(n, m, file=out)
        print(*map(int, k.capacity), file=out)
        for j in range(m):
            print(
                j,
                *(int(t) for i in range(n) for t in (k.profit[i][j], k.weights[i][j])),
                *(
                    int(k.effects[i][h][j])
                    for i in range(n)
                    for h in range(n)
                    if i != h
                ),
                file=out,
            )


def binary(g):
    """Equivalent private binary model, preserving original action indices."""
    if isinstance(g, Game):
        return g
    model = Game()
    ps = [model.add_player(str(i)) for i in range(g.players)]
    I = range(g.players)
    if isinstance(g, KnapsackGame):
        m = len(g.weights[0])
    elif isinstance(g, RoutingGame):
        m = len(g.arcs)
    elif isinstance(g, AssignmentGame):
        m = len(g.delay)
    elif isinstance(g, InspectionGame):
        m = len(g.owner)
    else:
        raise TypeError("Unsupported game model")
    x = [p.add_vars(m) for p in ps]
    for i, p in enumerate(ps):
        for row, s, b in g.model(i, [()] * g.players).rows:
            if any(j >= m for j in row):
                continue  # coverage indicators are eliminated below
            lhs = xsum(c * x[i][j] for j, c in row.items())
            p.add_constraint(lhs <= b if s == "<=" else lhs == b)
        if isinstance(g, InspectionGame):
            p.maximize(
                xsum(
                    w * (x[g.owner[u]][u] + x[i][v] - x[g.owner[u]][u] * x[i][v])
                    for u, v, w in g.trips
                    if g.owner[v] == i
                )
            )
        elif isinstance(g, KnapsackGame):
            p.maximize(
                xsum(
                    x[i][j]
                    * (v + xsum(g.effects[i][h][j] * x[h][j] for h in I if h != i))
                    for j, v in enumerate(g.profit[i])
                )
            )
        else:
            p.maximize(
                xsum(
                    x[i][j]
                    * (
                        v
                        - (
                            g.arcs[j][3]
                            if isinstance(g, RoutingGame)
                            else g.delay[j][1]
                        )
                        * xsum(x[h][j] for h in I if h != i)
                    )
                    for j, v in enumerate(g.model(i, [()] * g.players).objective)
                )
            )
    return model
