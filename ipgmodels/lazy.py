"""One Gurobi master. Always check incumbents, optionally separate fractional nodes."""

from fractions import Fraction
from math import lcm
from time import perf_counter as monotonic

from . import RoutingGame
from .oracles import remaining, response, validate
from .structure import as_knapsack, binary


def _exchange_scope(knapsack):
    """Continue past the root iff any cross-player interaction is negative."""
    for i, row in enumerate(knapsack.effects):
        for h, values in enumerate(row):
            if h != i and any(c < 0 for c in values):
                return "tree"
    return "root"


def separate(game, objective, method, deadline, backend, start, seed, *, primal_search=False, stats=None):
    try:
        import gurobipy as gp
    except ImportError as exc:
        raise ImportError(
            "Install ipgopt[gurobi] and configure a Gurobi license"
        ) from exc
    portfolio = method == "exchange-portfolio"
    if portfolio:
        method = "bzr-exchange-adaptive"
    scope = method.rsplit("-", 1)[-1]
    oracle = as_knapsack(game) or game
    if scope == "adaptive":
        scope = _exchange_scope(oracle)
    if stats is not None and scope in ("tree", "root"):
        stats["separation_scope"] = scope
    fractional = scope in ("fractional", "root", "tree")
    if scope in ("root", "tree"):
        method = method.rsplit("-", 1)[0]
    residual = scope == "fractional" or method in ("zr-residual", "bzr-residual")
    add_exchange = residual or method in ("zr-exchange", "bzr-exchange")
    if add_exchange:
        from .separation import exchange_from_response
    trajectory = method in ("bzr", "bzr-exchange", "bzr-residual", "bzr-fractional")
    if stats is not None:
        stats.update(node_passes=0, node_rows=0, exchange_rows=0, conditional_rows=0, candidates=0, rejected=0, offers=0, trajectory_rows=0,
                     first_verified_at=None, best_verified=None, verified=[])
    seen = set()
    model = binary(game)
    scale = lcm(
        *(
            Fraction(c).denominator
            for p in model.players
            for c in p.payoff.terms.values()
        )
    )
    if (
        sum(abs(c * scale) for p in model.players for c in p.payoff.terms.values())
        > 2**45
    ):
        raise ValueError(
            "Payoff precision too high for Gurobi. Rescale or choose exact."
        )

    with gp.Env(empty=True) as env:
        env.setParam("OutputFlag", 0)
        env.start()
        with gp.Model(env=env) as master:
            param = master.Params
            param.Seed = seed
            param.Threads = 1
            param.MIPGap = param.MIPGapAbs = 0
            param.LazyConstraints = 1
            param.FeasibilityTol = param.IntFeasTol = 1e-9
            keys = [(p.index, j) for p in model.players for j in range(len(p.names))]
            x = {a: master.addVar(vtype="B") for a in keys}
            pairs = {}

            def linear(e, fix=None, factor=scale):
                terms = []
                for key, c in e.terms.items():
                    if fix is not None:
                        i, d = fix
                        if any(h == i and j not in d for h, j in key):
                            continue
                        key = tuple(a for a in key if a[0] != i)
                    if len(key) == 2:
                        if key not in pairs:
                            a, b = map(x.get, key)
                            z = master.addVar(ub=1)
                            master.addConstr(z <= a)
                            master.addConstr(z <= b)
                            master.addConstr(z >= a + b - 1)
                            pairs[key] = z
                        term = pairs[key]
                    else:
                        term = x[key[0]] if key else 1
                    terms.append(int(c * factor) * term)
                return gp.LinExpr() + gp.quicksum(terms)

            for p in model.players:
                for r in p.constraints:
                    factor = lcm(
                        *(Fraction(c).denominator for c in r.expr.terms.values())
                    )
                    if sum(abs(c * factor) for c in r.expr.terms.values()) > 2**45:
                        raise ValueError("Rescale the constraint before using Gurobi")
                    lhs = linear(r.expr, factor=factor)
                    master.addConstr(lhs <= 0 if r.sense == "<=" else lhs == 0)
            u = [linear(p.payoff) for p in model.players]
            slack = master.addVar(lb=0) if objective == "min_regret" else 0
            if objective == "max_welfare":
                master.setObjective(gp.quicksum(u), gp.GRB.MAXIMIZE)
            else:
                master.setObjective(slack)
            if start is not None:
                for (i, j), v in x.items():
                    v.Start = int(j in start[i])
            variables = list(x.values())

            def decode(values):
                a = [[] for _ in model.players]
                for (i, j), v in zip(keys, values):
                    if v > 0.5:
                        a[i].append(j)
                if isinstance(game, RoutingGame):
                    for path in a:
                        path.sort(key=lambda j: game.arcs[j][0])
                return tuple(map(tuple, a))

            failures = []
            best = None
            best_value = None

            def record(cb, state, submit):
                # A complete sweep without a strict improvement verifies every
                # player against the same profile. Never submit a moving sweep.
                nonlocal best, best_value
                profile = validate(game, state)
                value = sum(game.utility(i, a, profile) for i, a in enumerate(profile))
                if best is not None and (objective == "equilibrium" or value <= best_value):
                    return
                best, best_value = profile, value
                if stats is not None:
                    now = monotonic()
                    stats["verified"].append((now, profile, value, submit))
                    if stats["first_verified_at"] is None:
                        stats["first_verified_at"] = now
                    stats["best_verified"] = value
                if submit:
                    # Supply the binary decisions. Gurobi can complete the products.
                    cb.cbSetSolution(variables, [int(j in profile[i]) for i, j in keys])
                    if stats is not None:
                        stats["offers"] += 1

            # Node rows are lazy equilibrium constraints. They may cut feasible
            # integer points of the incomplete master, so do not use cbCut.
            node_seen = set()
            passes = 0

            def node_separation(cb):
                nonlocal passes
                C = gp.GRB.Callback
                if (scope == "fractional" and passes >= 24) or monotonic() >= deadline:
                    return
                if cb.cbGet(C.MIPNODE_STATUS) != gp.GRB.OPTIMAL:
                    return
                if scope == "root" and cb.cbGet(C.MIPNODE_NODCNT) != 0:
                    return
                point = cb.cbGetNodeRel(variables)
                if not any(1e-6 < t < 1-1e-6 for t in point):
                    return
                from .separation import fractional_exchanges
                passes += 1
                if stats is not None:
                    stats["node_passes"] += 1
                m = len(oracle.weights[0])
                for violation, cut in fractional_exchanges(oracle, point, node_seen, residual=residual):
                    coeff, _, rhs = cut.row(oracle, residual=residual or cut.minimum_load > oracle.capacity[cut.player])
                    cb.cbLazy(gp.quicksum(v*x[divmod(j,m)] for j,v in coeff.items()) >= rhs)
                    key = (cut.player, cut.minimum_load, cut.literals)
                    node_seen.add(key)
                    if stats is not None:
                        stats["node_rows"] += 1
                        if "node_trace" in stats:
                            stats["node_trace"].append((passes, int(cb.cbGet(C.MIPNODE_NODCNT)),
                                                        point, key, violation, list(coeff.items()), rhs))

            # Only retain relaxation bounds observed before a failed oracle.
            # Gurobi may accept the interrupted candidate as an incumbent.
            safe_bound = None

            def callback(cb, where):
                nonlocal safe_bound
                if failures:
                    cb.terminate()
                    return
                if fractional and where == gp.GRB.Callback.MIPNODE:
                    try:
                        node_separation(cb)
                    except Exception as exc:
                        failures.append(exc)
                        cb.terminate()
                    return
                if where != gp.GRB.Callback.MIPSOL:
                    return
                try:
                    if objective != "equilibrium":
                        b = cb.cbGet(gp.GRB.Callback.MIPSOL_OBJBND)
                        if abs(b) < gp.GRB.INFINITY:
                            safe_bound = b / scale
                    # Choose once per candidate. Never interrupt its exact first sweep.
                    elapsed = monotonic() - launched
                    use_bzr = trajectory and (not portfolio or elapsed < allowance / 2)
                    if stats is not None:
                        stats["bzr_candidates" if use_bzr else "zr_candidates"] += 1
                        if "phase_trace" in stats:
                            stats["phase_trace"].append((elapsed, use_bzr))
                    initial = decode(cb.cbGetSolution(variables))
                    # Every first-round cut faces the same incumbent. Further cuts
                    # are globally valid for any private feasible action.
                    state = list(initial)
                    if stats is not None:
                        stats["candidates"] += 1
                    for sweep in range(4 if use_bzr or primal_search else 1):
                        moved = False
                        for i, p in enumerate(model.players):
                            rivals = initial if sweep == 0 else state
                            d = response(oracle, i, rivals, backend, deadline)
                            if game.utility(i, d, rivals) > game.utility(
                                i, rivals[i], rivals
                            ):
                                if sweep == 0 or use_bzr:
                                    cb.cbLazy(u[i] + slack >= linear(p.payoff, (i, d)))
                                    if sweep and stats is not None:
                                        stats["trajectory_rows"] += 1
                                        if "trajectory_trace" in stats:
                                            stats["trajectory_trace"].append(
                                                (stats["candidates"], sweep, i, tuple(d)))
                                # Only the first sweep faces the current integer candidate.
                                # Keep all ordinary equilibrium and trajectory rows.
                                if add_exchange and sweep == 0:
                                    cut = exchange_from_response(oracle, i, initial, d)
                                    key = (i, cut.minimum_load, cut.literals)
                                    if key not in seen:
                                        mismatch = gp.quicksum(
                                            1 - x[k, j] if bit else x[k, j]
                                            for k, j, bit in cut.literals
                                        )
                                        L = cut.minimum_load
                                        if L > oracle.capacity[i]:
                                            cb.cbLazy(mismatch >= 1)
                                        elif residual:
                                            K, terms = cut.residual_load(oracle)
                                            load = gp.quicksum(w * x[i, j] for j, w in terms)
                                            cb.cbLazy(load + K * mismatch >= K)
                                        else:
                                            load = gp.quicksum(
                                                w * x[i, j] for j, w in enumerate(oracle.weights[i])
                                            )
                                            cb.cbLazy(load + L * mismatch >= L)
                                        seen.add(key)
                                        if stats is not None:
                                            stats["exchange_rows"] += 1
                                            stats["conditional_rows"] += int(L <= oracle.capacity[i])
                                            if "cut_trace" in stats:
                                                stats["cut_trace"].append((key, initial, tuple(d)))
                                state[i] = d
                                moved = True
                        if not moved:
                            if objective != "min_regret" and (primal_search or sweep == 0):
                                record(cb, state, submit=bool(sweep and primal_search))
                            break
                        if sweep == 0 and stats is not None:
                            stats["rejected"] += 1
                except Exception as exc:  # noqa: BLE001 - abort before propagating across the callback boundary
                    failures.append(exc)
                    cb.terminate()

            launched = monotonic()
            allowance = deadline - launched
            master.Params.TimeLimit = remaining(deadline)
            if stats is not None:
                stats.update(solve_allowance=allowance, zr_candidates=0, bzr_candidates=0)
            master.optimize(callback)
            if failures:
                if isinstance(failures[0], TimeoutError):
                    return best, False, safe_bound
                raise failures[0]
            if master.Status == gp.GRB.INFEASIBLE:
                if best is not None:
                    raise RuntimeError("Infeasibility conflicts with a verified equilibrium")
                if objective == "min_regret":
                    raise ValueError("Empty private strategy set")
                return None, True, None
            if master.Status not in (gp.GRB.TIME_LIMIT, gp.GRB.OPTIMAL):
                raise RuntimeError(f"Gurobi ended with status {master.Status}")
            bound = master.ObjBound / scale if objective != "equilibrium" else None
            profile = (
                decode(master.getAttr("X", variables)) if master.SolCount else None
            )
            if (
                profile is not None
                and master.Status == gp.GRB.OPTIMAL
                and objective != "equilibrium"
            ):
                pay = [game.utility(i, a, profile) for i, a in enumerate(profile)]
                score = (
                    sum(pay)
                    if objective == "max_welfare"
                    else max(
                        game.utility(
                            i, response(oracle, i, profile, backend, deadline), profile
                        )
                        - pay[i]
                        for i in range(len(profile))
                    )
                )
                if abs(master.ObjVal - float(score * scale)) > 1e-4:
                    raise RuntimeError(
                        "Master objective failed the independent score check"
                    )
            if best is not None:
                if objective == "max_welfare" and bound is not None and best_value > bound + 1e-5:
                    raise RuntimeError("Master bound excludes a verified equilibrium")
                if profile is None or (objective == "max_welfare" and
                        best_value > sum(game.utility(i, a, profile) for i, a in enumerate(profile))):
                    if master.Status == gp.GRB.OPTIMAL:
                        raise RuntimeError("Master optimum misses a verified equilibrium")
                    # Submissions can remain queued at the deadline.
                    profile = best
            return profile, master.Status == gp.GRB.OPTIMAL, bound
