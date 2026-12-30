"""Specialized pure selection routines with private feasibility."""

from itertools import product

from . import AssignmentGame
from .oracles import choices, remaining


def origins(g, deadline):
    """Exact on small inspection games. Enumerate visible patterns, not plan products."""
    visible = {u for u, v, w in g.trips if g.owner[u] != g.owner[v]}
    groups = []
    for i in range(g.players):
        by_pattern = {}
        for a in choices(g, i, deadline):
            by_pattern.setdefault(tuple(j for j in a if j in visible), []).append(a)
            if len(by_pattern) > 50000:
                raise ValueError("Too many visible patterns. Use BRD for discovery.")
        groups.append(by_pattern)
    best = None
    score = None
    try:
        for s in product(*groups):
            x = []
            welfare = 0
            for i, patterns in enumerate(groups):
                restricted = None
                unrestricted = None
                for pattern, plans in patterns.items():
                    for a in plans:
                        remaining(deadline)
                        value = g.utility(i, a, s)
                        if unrestricted is None or value > unrestricted:
                            unrestricted = value
                        if pattern == s[i] and (
                            restricted is None or value > restricted
                        ):
                            restricted = value
                            action = a
                if restricted != unrestricted:
                    break
                x.append(action)
                welfare += restricted
            if len(x) == g.players and (score is None or welfare > score):
                score = welfare
                best = tuple(x)
    except TimeoutError:
        return best, False, None
    return best, True, score


def potential(g, profile):
    if isinstance(g, AssignmentGame):
        total = sum(g.offers[i][a[0]] for i, a in enumerate(profile))
        delays = g.delay
    else:
        total = 0
        delays = [(a, b) for u, v, a, b in g.arcs]
    loads = [0] * len(delays)
    for path in profile:
        for j in path:
            loads[j] += 1
    return total + sum(a * k + b * k * (k + 1) // 2 for (a, b), k in zip(delays, loads))


def flow(g, deadline):
    """Convex integral min-cost flow by residual shortest paths (Bellman-Ford)."""
    jobs = isinstance(g, AssignmentGame)
    n = g.players
    if jobs:
        sink = 1 + n + len(g.delay)
        arcs = [(0, i + 1, 0, 0, 1) for i in range(n)]
        offers = []
        for i, options in enumerate(g.offers):
            for j, c in options.items():
                offers.append((i, j, len(arcs)))
                arcs.append((1 + i, 1 + n + j, c, 0, 1))
        for j, (a, b) in enumerate(g.delay):
            arcs.append((1 + n + j, sink, a, b, sum(j in r for r in g.offers)))
    else:
        sink = g.sink
        arcs = [(u, v, a, b, n) for u, v, a, b in g.arcs]
    if any(b < 0 for u, v, a, b, cap in arcs):
        raise ValueError("Potential flow requires nondecreasing delays")
    loads = [0] * len(arcs)
    for _ in range(n):
        remaining(deadline)
        residual = []
        for j, (u, v, a, b, cap) in enumerate(arcs):
            k = loads[j]
            if k < cap:
                residual.append((u, v, a + b * (k + 1), j, 1))
            if k:
                residual.append((v, u, -a - b * k, j, -1))
        dist = [float("inf")] * (sink + 1)
        dist[0] = 0
        pred = [None] * (sink + 1)
        for step in range(sink):
            changed = False
            for u, v, c, j, d in residual:
                if dist[u] + c < dist[v]:
                    dist[v] = dist[u] + c
                    pred[v] = (u, j, d)
                    changed = True
            if not changed:
                break
        v = sink
        if pred[v] is None:
            raise ValueError("Infeasible flow")
        while v:
            v, j, d = pred[v]
            loads[j] += d
    if jobs:
        profile = tuple((j,) for i, j, h in offers if loads[h])
    else:
        paths = []
        for i in range(n):
            path = []
            u = 0
            while u != sink:
                j = next(
                    j for j, (v, _, _, _, _) in enumerate(arcs) if v == u and loads[j]
                )
                loads[j] -= 1
                path.append(j)
                u = arcs[j][1]
            paths.append(tuple(path))
        profile = tuple(paths)
    return profile, True, potential(g, profile)
