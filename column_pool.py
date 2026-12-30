import numpy as np


def read(g):
    with open(g) as f:
        fields = [int(token) for line in f for token in line.split()]
    n, m = fields[:2]
    width = 1 + n * (n + 1)
    if not (1 <= n <= 10 and 1 <= m <= 1000) or len(fields) != 2 + n + m * width:
        raise ValueError("invalid benchmark dimensions")
    b = np.array(fields[2:2+n], dtype=int)
    rows = np.array(fields[2+n:], dtype=int).reshape(m, width)
    r = rows[:, 1:]
    if (not np.array_equal(rows[:, 0], np.arange(m)) or
            b.min() < 0 or b.max() > 10**9 or
            r.min() < -1000 or r.max() > 1000 or (r[:, 1:2*n:2] <= 0).any()):
        raise ValueError("outside benchmark limits")
    a = np.arange(1 << n)[:, None] >> np.arange(n) & 1
    p = r[:, 0 : 2 * n : 2]
    w = r[:, 1 : 2 * n : 2]
    v = np.zeros((m, n, n), int)
    v[:, ~np.eye(n, dtype=bool)] = r[:, 2 * n :]
    u = p[:, None, :] + a @ v.transpose(0, 2, 1)
    return a, b, u, w


from ortools.sat.python import cp_model as cp
import time


def pack(f, cap=2, *, seed=139):
    t = time.process_time()
    a, b, u, w = read(f)
    n = len(b)
    m = len(w)
    L = np.maximum(u, 0) - a * u
    x = L.sum(2).argmin(1)
    hard = np.where(L.sum(2).min(1) > 0)[0]
    model = cp.CpModel()
    z = model.new_int_var(0, 10000000, "z")
    vv = [[] for _ in range(n)]
    xs = {}
    for j in hard:
        # Filter dominated losses for the unconstrained relaxation only.
        keep = []
        for idx in np.argsort(L[j].sum(1)):
            v = L[j, idx]
            if keep and (L[j, keep] <= v).all(1).any():
                continue
            keep.append(int(idx))
            if len(keep) == 30:
                break
        bits = [model.new_bool_var("") for _ in keep]
        xs[j] = list(zip(bits, keep))
        model.add_exactly_one(bits)
        for bit, k in xs[j]:
            for i in np.flatnonzero(L[j, k]):
                vv[i].append(bit * int(L[j, k, i]))
    for v in vv:
        model.add(sum(v) <= z)
    model.minimize(z)
    s = cp.CpSolver()
    s.parameters.num_search_workers = 1
    s.parameters.random_seed = seed
    s.parameters.max_time_in_seconds = max(
        0.001, cap - (time.process_time() - t) - 0.02
    )
    status = s.solve(model)
    if status in (cp.OPTIMAL, cp.FEASIBLE):
        for j in hard:
            x[j] = next(k for bit, k in xs[j] if s.value(bit))
    y = a[x].copy()
    for i in range(n):
        load = y[:, i] @ w[:, i]
        if load > b[i]:
            for j in np.argsort(u[np.arange(m), x, i] / w[:, i]):
                if y[j, i]:
                    y[j, i] = 0
                    load -= w[j, i]
                    if load <= b[i]:
                        break
    prof = ["".join(map(str, row)) for row in y.T]
    return dict(
        method="pool", cap=cap, cpu_seconds=time.process_time() - t, profile=prof
    )
