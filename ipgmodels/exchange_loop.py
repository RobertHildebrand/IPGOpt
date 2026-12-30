"""Exact separation of moves in the two-item relaxation at integer profiles."""

from itertools import combinations
from time import perf_counter as monotonic


def _options(weights, gains, eligible):
    # Only the top two items in each class can enter a maximum-gain pair.
    groups = {}
    for j in eligible:
        groups.setdefault(weights[j], []).append(j)
    ids = [j for group in groups.values()
           for j in sorted(group, key=gains.__getitem__, reverse=True)[:2]]
    result = {0: (0, ())}
    for size in (1, 2):
        for items in combinations(ids, size):
            w = sum(weights[j] for j in items)
            v = sum(gains[j] for j in items)
            if w not in result or v > result[w][0]:
                result[w] = v, items
    return result


def separate(g, profile, ceiling, deadline):
    """Return up to six distinct violated exchanges per player, strongest first."""
    cuts = []
    for i, owned in enumerate(profile):
        if monotonic() >= deadline:
            raise TimeoutError
        w = list(map(int, g.weights[i]))
        slack = int(g.capacity[i]) - sum(w[j] for j in owned)
        light = set(sorted(set(w))[:24])
        ids = {j for j, weight in enumerate(w) if weight in light}
        v = [int(p) + sum(int(g.effects[i][k][j]) for k, row in enumerate(profile)
                          if k != i and j in row)
             for j, p in enumerate(g.profit[i])]
        drops = _options(w, [-a for a in v], ids & owned)
        adds = _options(w, v, ids - owned)
        bad = []
        for a, (up, ins) in adds.items():
            for d, (down, out) in drops.items():
                if a-d <= slack and up+down > ceiling:
                    bad.append((up+down, out, ins, a-d))
        for gain, out, ins, gap in sorted(bad, reverse=True)[:6]:
            cuts.append(dict(player=i, drop=out, add=ins, gap=gap, gain=gain))
    return cuts


def optimize(cp, solver, model, x, r, game, expressions, method, start, seconds, trace):
    deadline = start + seconds
    dynamic = method == "dynamic"
    lower = rounds = count = 0
    gates = {}
    status = "BUILD_LIMIT"
    incumbent = None
    while monotonic() < deadline:
        # Leave time to reoptimize after the first separation pass.
        left = deadline - monotonic()
        if dynamic:
            left -= min(.05, seconds*.04)
        if left <= 0:
            break
        solver.parameters.max_time_in_seconds = left * (0.5 if dynamic and not rounds else 1)
        code = solver.solve(model)
        rounds += 1
        if code not in (cp.UNKNOWN, cp.FEASIBLE, cp.OPTIMAL):
            raise RuntimeError(solver.status_name(code))
        lower = max(lower, int(solver.best_objective_bound))
        status = solver.status_name(code)
        record = dict(status=status, lower=lower, cuts=[])
        if trace is not None:
            trace.append(record)
        if code == cp.UNKNOWN:
            if dynamic and rounds == 1 and deadline-monotonic() > .01:
                solver.parameters.cp_model_presolve = False
                continue
            break
        value = int(solver.value(r))
        if not dynamic and trace is None:
            incumbent = value
            break
        profile = [{j for j, z in enumerate(row) if solver.value(z)} for row in x]
        record.update(profile=[sorted(row) for row in profile], ceiling=value)
        if not dynamic:
            incumbent = value
            break
        try:
            cuts = separate(game, profile, value, deadline)
        except TimeoutError:
            status = "SEPARATION_LIMIT"
            break
        record["separated"] = True
        # Raising r to the largest violating gain gives a feasible ceiling
        # for the whole multi relaxation, even before the next CP solve.
        upper = max([value] + [c["gain"] for c in cuts])
        record["checked_ceiling"] = upper
        incumbent = upper if incumbent is None else min(incumbent, upper)
        if lower == incumbent or deadline-monotonic() <= min(.05, seconds*.04):
            break
        if not cuts:
            if code == cp.OPTIMAL or deadline-monotonic() < .02:
                break
        else:
            status = "CUT_LIMIT"
            for cut in cuts:
                i, out, ins, gap = (cut[k] for k in ("player","drop","add","gap"))
                values, slack = expressions[i]
                active = [x[i][j] for j in out] + [~x[i][j] for j in ins]
                if gap > 0:
                    if (i,gap) not in gates:
                        ok = model.new_bool_var("")
                        model.add(slack < gap).only_enforce_if(~ok)
                        gates[i,gap] = ok
                    active.append(gates[i,gap])
                # Use variable payoff expressions, never the observed gain.
                change = sum(values[j] for j in ins) - sum(values[j] for j in out)
                model.add(r >= change).only_enforce_if(active)
                record["cuts"].append(cut)
                count += 1
        model.clear_hints()
        for i, row in enumerate(x):
            for j, z in enumerate(row):
                model.add_hint(z, int(j in profile[i]))
    if incumbent is not None:
        status = "OPTIMAL" if lower == incumbent else "FEASIBLE"
    result = dict(status=status, lower=lower, relaxation=incumbent,
                  elapsed=monotonic()-start)
    if dynamic:
        result.update(cuts=count, rounds=rounds)
    return result
