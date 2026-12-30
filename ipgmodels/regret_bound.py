"""Lower bound by relaxing deviations, never the players' strategy sets."""
from time import perf_counter as monotonic
from math import isfinite


def regret_bound(game, seconds=3, seed=17, *, method="single", trace=None):
    """CP-SAT lower bound for integer knapsacks. Includes all deletions.
    With method="multi" or "dynamic" also allow up to two additions and two drops
    among the 24 lightest weight classes using actual residual capacity. The baseline includes
    feasible singleton additions and non-increasing-weight exchanges.

    Dynamic separates violated moves between CP-SAT solves. Supply a list
    as trace to retain intermediate profiles and cuts for offline checking.
    'relaxation' is an incumbent of a relaxed problem. Only 'lower' bounds
    the full minimum regret from below. A zero bound is inconclusive.
    """
    if trace is not None and not isinstance(trace, list):
        raise TypeError("trace must be a list")
    if method not in ("single", "multi", "dynamic"):
        raise ValueError("Choose single, multi or dynamic")
    from ipgmodels.structure import as_knapsack, fits
    from ortools.sat.python import cp_model
    if not isfinite(seconds) or seconds <= 0:
        raise ValueError("Positive time required")
    start=monotonic()
    g=as_knapsack(game)
    if not fits(g):
        raise ValueError("Requires a native integer knapsack game")
    n,m=g.players,len(g.weights[0])
    model=cp_model.CpModel()
    x=[[model.new_bool_var(f"x{i}_{j}") for j in range(m)] for i in range(n)]
    # Absolute value of every one-item utility is <= n * 10^9.
    M=max(abs(int(g.profit[i][j]))+
          sum(abs(int(g.effects[i][k][j])) for k in range(n) if k!=i)
          for i in range(n) for j in range(m))
    r=model.new_int_var(0,m*M,"regret")
    expressions=[]
    for i in range(n):
        weights=list(map(int,g.weights[i]))
        slack=int(g.capacity[i])-sum(w*z for w,z in zip(weights,x[i]))
        model.add(slack>=0)
        # h[w] dominates every omitted value with item weight <= w.
        h={}
        prev=0
        for w in sorted(set(weights)):
            h[w]=model.new_int_var(0,M,"")
            model.add(h[w]>=prev)
            prev=h[w]
            fits_add=model.new_bool_var("")
            model.add(slack<w).only_enforce_if(~fits_add)
            model.add(r>=h[w]).only_enforce_if(fits_add)
        losses=[]
        values=[]
        for j,w in enumerate(weights):
            z=x[i][j]
            v=int(g.profit[i][j])+sum(int(g.effects[i][k][j])*x[k][j]
                                       for k in range(n) if k!=i)
            values.append(v)
            model.add(h[w]>=v).only_enforce_if(~z)
            model.add(r>=h[w]-v).only_enforce_if(z)
            loss=model.new_int_var(0,M,"")
            model.add(loss>=-v).only_enforce_if(z)
            losses.append(loss)
        model.add(r>=sum(losses))
        if method=="dynamic":
            expressions.append((values,slack))
        if method=="multi":
            # Bound model growth for games with many distinct weights.
            # Every item still participates in the single-item inequalities.
            light=set(sorted(h)[:24])
            entries=[(w,z,v) for w,z,v in zip(weights,x[i],values) if w in light]
            _exchange(model,*zip(*entries),slack,r,M)
        if monotonic()-start>=seconds:
            return dict(status="BUILD_LIMIT",lower=0,relaxation=None,elapsed=monotonic()-start)
    model.minimize(r)
    solver=cp_model.CpSolver()
    solver.parameters.num_search_workers=1
    solver.parameters.random_seed=seed
    from .exchange_loop import optimize
    return optimize(cp_model, solver, model, x, r, g, expressions, method,
                    start, seconds, trace)

def _two(model, weights, eligible, gains, M):
    """Upper envelopes for the gain from one or two distinct eligible items.

    Keys are exact changed weights. -4M is a safe lower sentinel for an
    empty group because <=3 other changed items can each gain at most M.
    """
    one, same = {}, {}
    for w,z,v in zip(weights,eligible,gains):
        nxt=model.new_int_var(-4*M,M,"")
        model.add(nxt>=v).only_enforce_if(z)
        if w in one:
            model.add(nxt>=one[w])
            if w not in same:
                same[w]=model.new_int_var(-4*M,2*M,"")
            # Read the prefix before inserting the current item.
            model.add(same[w]>=one[w]+v).only_enforce_if(z)
        one[w]=nxt
    env={0:0}
    def cover(w,expr):
        if w not in env:
            env[w]=model.new_int_var(-4*M,2*M,"")
        model.add(env[w]>=expr)
    for w,a in one.items():
        cover(w,a)
        if w in same:
            cover(2*w,same[w])
        for u,b in one.items():
            if u<w:
                cover(w+u,a+b)
    return env


def _exchange(model, weights, bits, values, slack, r, M):
    dropped=_two(model,weights,bits,[-v for v in values],M)
    added=_two(model,weights,[~z for z in bits],values,M)
    possible={}
    for a,gain in added.items():
        for d,loss in dropped.items():
            gap=a-d
            if gap<=0:
                model.add(r>=gain+loss)
            else:
                if gap not in possible:
                    ok=model.new_bool_var("")
                    model.add(slack<gap).only_enforce_if(~ok)
                    possible[gap]=ok
                model.add(r>=gain+loss).only_enforce_if(possible[gap])
