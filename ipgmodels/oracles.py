"""Profile checks, best responses and finite strategy enumeration."""

import itertools
from fractions import Fraction
from math import lcm
from time import perf_counter as monotonic

from . import AssignmentGame, InspectionGame, KnapsackGame, RoutingGame
from .algebra import Game
from .backends import Model, available, optimize


def remaining(deadline):
    t = deadline - monotonic()
    if t <= 0:
        raise TimeoutError("Search budget exhausted")
    return t


def count(g):
    return len(g.players) if isinstance(g, Game) else g.players


def validate(g, x):
    x = tuple(tuple(a) for a in x)
    if len(x) != count(g) or any(
        len(set(a)) != len(a) or not g.feasible(i, a) for i, a in enumerate(x)
    ):
        raise ValueError(
            "Infeasible profile. Use one tuple of selected indices per player."
        )
    return x


def choices(g, i, deadline):
    if isinstance(g, AssignmentGame):
        yield from ((j,) for j in g.offers[i])
        return
    if isinstance(g, RoutingGame):
        outgoing = [[] for _ in range(g.sink + 1)]
        for j, (u, v, _, _) in enumerate(g.arcs):
            outgoing[u].append((v, j))
        todo = [(0, ())]
        while todo:
            remaining(deadline)
            v, path = todo.pop()
            if v == g.sink:
                yield path
            else:
                todo.extend((u, path + (j,)) for u, j in outgoing[v])
        return
    if isinstance(g, InspectionGame):
        ids = [j for j, c in enumerate(g.owner) if c == i]
        size = min(len(ids), g.capacity[i])
    else:
        ids = range(
            len(g.players[i].names) if isinstance(g, Game) else len(g.weights[i])
        )
        size = len(ids)
    for k in range(size + 1):
        for a in itertools.combinations(ids, k):
            remaining(deadline)
            if g.feasible(i, a):
                yield a


def model_for(g, i, x, initial=False):
    """Fix rivals and linearize remaining own-product terms exactly."""
    p = g.players[i]
    n = len(p.names)
    obj = [0] * n
    rows = []
    for r in p.constraints:
        row = {key[0][1]: v for key, v in r.expr.terms.items() if key}
        rows.append((row, r.sense, -r.expr.terms.get((), 0)))
    if not initial:
        for key, c in p.payoff.terms.items():
            if any(j not in x[h] for h, j in key if h != i):
                continue
            own = [j for h, j in key if h == i]
            if len(own) == 1:
                obj[own[0]] += c
            if len(own) == 2:
                a, b = own
                z = len(obj)
                obj.append(c)
                rows.extend(
                    [
                        ({z: 1, a: -1}, "<=", 0),
                        ({z: 1, b: -1}, "<=", 0),
                        ({a: 1, b: 1, z: -1}, "<=", 1),
                    ]
                )
    return Model(tuple(obj), tuple(rows))


def backend_bits(m, backend, deadline):
    if backend == "auto":
        backend = next(iter(available()), None)
    if not backend or backend not in available():
        raise ImportError(
            "Install ipgopt[highs] or select an installed response backend"
        )

    def scale(items):
        return lcm(*(Fraction(v).denominator for v in items))

    def integers(values):
        f = scale(values)
        result = tuple(int(Fraction(v) * f) for v in values)
        if sum(map(abs, result)) > 2**48:
            raise ValueError(
                "Reduce coefficient precision before numerical optimization"
            )
        return result

    rows = []
    for r, s, b in m.rows:
        a = integers([*r.values(), b])
        if not r:
            if a[-1] < 0 or (s == "=" and a[-1] != 0):
                raise ValueError("Infeasible constant constraint")
            continue
        rows.append((dict(zip(r, a)), s, a[-1]))
    try:
        return optimize(
            Model(integers(m.objective), tuple(rows)), backend, remaining(deadline)
        )
    except RuntimeError as exc:
        if deadline <= monotonic() or "timelimit" in str(exc).lower():
            raise TimeoutError from exc
        raise


def shortest(g, i, x):
    loads = [0] * len(g.arcs)
    for k, path in enumerate(x):
        if k != i:
            for j in path:
                loads[j] += 1
    d = [None] * (g.sink + 1)
    d[0] = 0
    pred = [None] * (g.sink + 1)
    for j in sorted(range(len(g.arcs)), key=lambda j: g.arcs[j][0]):
        u, v, a, b = g.arcs[j]
        if d[u] is None:
            continue
        candidate = d[u] + a + b * (loads[j] + 1)
        if d[v] is None or candidate < d[v]:
            d[v] = candidate
            pred[v] = j
    if d[-1] is None:
        raise ValueError("No path from source to sink")
    v = g.sink
    path = []
    while v:
        j = pred[v]
        path.append(j)
        v = g.arcs[j][0]
    return tuple(reversed(path))


def pack(k, i, x, deadline):
    """Sparse exact DP. Store only undominated weight/profit pairs."""
    frontier = {0: (0, 0)}
    for j, (w, v) in enumerate(zip(k.weights[i], k.model(i, x).objective)):
        remaining(deadline)
        if v <= 0:
            continue
        trial = frontier.copy()
        for load, (u, mask) in frontier.items():
            if load + w <= k.capacity[i] and trial.get(load + w, (-1,))[0] < u + v:
                trial[load + w] = (u + v, mask | (1 << j))
        frontier = {}
        best = -1
        for load, pair in sorted(trial.items()):
            if pair[0] > best:
                frontier[load] = pair
                best = pair[0]
        if len(frontier) > 250000:
            raise ValueError("Large response frontier. Choose backend='highs'.")
    mask = max(frontier.values())[1]
    return tuple(j for j in range(mask.bit_length()) if mask >> j & 1)


def response(g, i, x, backend, deadline):
    remaining(deadline)
    if backend == "auto":
        if isinstance(g, RoutingGame):
            return shortest(g, i, x)
        if isinstance(g, AssignmentGame):
            return max(((j,) for j in g.offers[i]), key=lambda a: g.utility(i, a, x))
        if isinstance(g, KnapsackGame):
            return pack(g, i, x, deadline)
        size = len(g.players[i].names) if isinstance(g, Game) else g.owner.count(i)
        if size <= 14:
            backend = "enumerate"
    if backend == "enumerate":
        return max(choices(g, i, deadline), key=lambda a: g.utility(i, a, x))
    if isinstance(g, Game):
        bits = backend_bits(model_for(g, i, x), backend, deadline)
        a = tuple(j for j, t in enumerate(bits[: len(g.players[i].names)]) if t)
    else:
        a = g.decode(backend_bits(g.model(i, x), backend, deadline))
    if not g.feasible(i, a):
        raise ValueError("Infeasible best response")
    return a


def initial_profile(g, backend, deadline):
    if isinstance(g, (InspectionGame, KnapsackGame)):
        return ((),) * count(g)
    if isinstance(g, RoutingGame):
        return (shortest(g, 0, ()),) * count(g)
    x = []
    for i in range(count(g)):
        if isinstance(g, Game) and g.feasible(i, ()):
            a = ()
        elif (
            isinstance(g, Game)
            and backend != "enumerate"
            and (backend != "auto" or len(g.players[i].names) > 14)
        ):
            b = backend_bits(model_for(g, i, None, True), backend, deadline)
            a = tuple(j for j, t in enumerate(b) if t)
        else:
            a = next(choices(g, i, deadline), None)
        if a is None:
            raise ValueError(f"Player {i} has no feasible strategy")
        x.append(a)
    return validate(g, x)
