"""Unified pure-equilibrium solve and profile verification."""

from dataclasses import dataclass, field
from itertools import product
from math import isfinite
from pathlib import Path
from tempfile import TemporaryDirectory
from time import perf_counter as monotonic

from . import AssignmentGame, InspectionGame, RoutingGame
from .algebra import Game
from .backends import available
from .oracles import choices, count, initial_profile, remaining, response, validate
from .structure import as_knapsack, fits, weighted, write_game


@dataclass(frozen=True)
class Verification:
    profile: tuple
    payoffs: tuple
    gains: tuple

    @property
    def regret(self):
        return max(self.gains)

    @property
    def welfare(self):
        return sum(self.payoffs)

    @property
    def is_equilibrium(self):
        return self.regret == 0


@dataclass(frozen=True)
class Result:
    status: str
    objective: str
    method: str
    reason: str
    runtime: float
    best_bound: object
    _game: object = field(repr=False, compare=False)
    evidence: Verification | None = None
    trace: tuple = field(default=(), compare=False, repr=False)

    @property
    def profile(self):
        return self.evidence.profile if self.evidence else None

    @property
    def payoffs(self):
        return self.evidence.payoffs if self.evidence else None

    @property
    def regret(self):
        return self.evidence.regret if self.evidence else None

    @property
    def welfare(self):
        return self.evidence.welfare if self.evidence else None

    @property
    def is_equilibrium(self):
        return self.regret == 0

    @property
    def is_certified(self):
        return self.status in ("optimal", "equilibrium", "no_equilibrium")

    @property
    def proves_nonexistence(self):
        return self.status == "no_equilibrium" or (
            self.objective == "min_regret"
            and self.status == "optimal"
            and self.regret > 0
        )

    def verify(self, **options):
        """Recompute feasibility and deviation gains, not a global welfare proof."""
        if not self.evidence:
            raise ValueError("No returned profile to verify")
        v = verify_game(self._game, self.profile, **options)
        if v != self.evidence:
            raise ValueError("Profile evidence changed")
        return v


def analyze(g):
    from .cournot import CournotGame

    if isinstance(g, CournotGame):
        return {"family": "cournot", "cost_types": len(set(g.costs))}
    if not count(g):
        raise ValueError("Add at least one player")
    if isinstance(g, Game) and any(not p.names for p in g.players):
        raise ValueError("Each player needs at least one variable")
    k = as_knapsack(g)
    if k is not None:
        return {
            "family": "knapsack",
            "weighted_potential": weighted(k),
            "signed": any(
                t < 0
                for i, r in enumerate(k.effects)
                for h, a in enumerate(r)
                if h != i
                for t in a
            ),
            "native": fits(k),
            "deletion": fits(k, True),
        }
    return {"family": "binary" if isinstance(g, Game) else type(g).__name__}


def verify_game(g, profile, *, backend="auto", seconds=30):
    from .cournot import CournotGame

    if isinstance(g, CournotGame):
        return g.check(profile)
    if not isfinite(seconds) or seconds <= 0:
        raise ValueError("Positive time required")
    x = validate(g, profile)
    k = as_knapsack(g)
    model = k if k is not None else g
    pay = []
    gains = []
    deadline = monotonic() + seconds
    for i, a in enumerate(x):
        d = response(model, i, x, backend, deadline)
        v = g.utility(i, a, x)
        gain = g.utility(i, d, x) - v
        if gain < 0:
            raise ValueError("Response solver returned an inferior action")
        pay.append(v)
        gains.append(gain)
    return Verification(x, tuple(pay), tuple(gains))


def exhaustive(g, objective, deadline):
    sets = []
    for i in range(count(g)):
        actions = []
        for a in choices(g, i, deadline):
            actions.append(a)
            if len(actions) > 100000:
                raise ValueError("Too many strategies for enumeration")
        if not actions:
            raise ValueError(f"Player {i} has no feasible strategy")
        sets.append(actions)
    best = None
    score = None
    try:
        for x in product(*sets):
            remaining(deadline)
            welfare = 0
            regret = 0
            for i, a in enumerate(x):
                v = g.utility(i, a, x)
                welfare += v
                for d in sets[i]:
                    remaining(deadline)
                    regret = max(regret, g.utility(i, d, x) - v)
                    if regret and objective != "min_regret":
                        break
                if regret and objective != "min_regret":
                    break
            if objective == "min_regret":
                if score is None or regret < score:
                    best, score = x, regret
                if regret == 0:
                    break
            elif not regret:
                if score is None or welfare > score:
                    best, score = x, welfare
                if objective == "equilibrium":
                    break
    except TimeoutError:
        return best, False, None
    return best, True, score


def brd(g, start, backend, deadline, max_sweeps):
    x = list(start if start is not None else initial_profile(g, backend, deadline))
    try:
        for _ in range(max_sweeps):
            moved = False
            for i in range(len(x)):
                d = response(g, i, x, backend, deadline)
                if g.utility(i, d, x) > g.utility(i, x[i], x):
                    x[i] = d
                    moved = True
            if not moved:
                return tuple(x), True, None
    except TimeoutError:
        pass
    return tuple(x), False, None


def native(k, method, deadline, start, seed):
    import ipgopt

    with TemporaryDirectory() as td:
        path = Path(td) / "model.ipg"
        write_game(k, path)
        bits = (
            None
            if start is None
            else [
                "".join("1" if j in a else "0" for j in range(len(k.weights[i])))
                for i, a in enumerate(start)
            ]
        )
        if method == "deletion":
            r = ipgopt.strategic(
                path, config="S", seconds=remaining(deadline), start=bits
            )
        else:
            r = ipgopt.solve(
                path, method=method, seconds=remaining(deadline), seed=seed, start=bits
            )
        x = (
            tuple(tuple(j for j, t in enumerate(s) if t == "1") for s in r["profile"])
            or None
        )
        return x, r["status"] in ("optimal", "infeasible"), r.get("lower_bound")


_EXCHANGE_POLICIES = tuple(
    f"{solver}-{form}-{scope}"
    for solver in ("zr", "bzr")
    for form in ("exchange", "residual")
    for scope in (("root", "tree", "adaptive") if form == "exchange" else ("root", "tree"))
) + ("exchange-portfolio",)


def solve_game(
    g,
    *,
    objective="equilibrium",
    method="auto",
    seconds=10,
    backend="auto",
    start=None,
    seed=17,
    max_sweeps=100,
    primal_search=False,
    seed_equilibrium=True,
    callback_stats=None,
    advisor=None,
):
    """Search budget in seconds. Final independent response checks are additional."""
    from .cournot import CournotGame

    begin = monotonic()
    if not isfinite(seconds) or seconds <= 0 or max_sweeps < 1:
        raise ValueError("Positive time and sweeps required")
    deadline = begin + seconds
    if objective not in ("equilibrium", "max_welfare", "min_regret", "min_potential"):
        raise ValueError("Unknown objective")
    if objective == "min_potential" and (
        not isinstance(g, (RoutingGame, AssignmentGame))
        or method not in ("auto", "flow")
    ):
        raise ValueError(
            "Minimum potential is supported by flow on routing and assignment games"
        )
    if not isinstance(seed_equilibrium, bool):
        raise TypeError("seed_equilibrium must be a boolean")
    if not isinstance(primal_search, bool):
        raise ValueError("primal_search must be a boolean")
    if primal_search or callback_stats is not None:
        if method.replace("_", "-") not in ("zr", "bzr", "zr-exchange", "bzr-exchange", "zr-residual", "bzr-residual", "zr-fractional", "bzr-fractional", *_EXCHANGE_POLICIES):
            raise ValueError("Callback options require an explicit ZR or BZR method")
        if objective not in ("max_welfare", "equilibrium"):
            raise ValueError("Callback options require a pure equilibrium objective")
        if callback_stats is not None and not isinstance(callback_stats, dict):
            raise TypeError("callback_stats must be a dictionary")
    if advisor is not None and method != "agentic":
        raise ValueError("advisor requires method='agentic'")
    if method in ("adaptive", "agentic"):
        from .agentic import portfolio
        return portfolio(g, objective, backend, seed, start, max_sweeps,
                         begin, deadline, advisor, method)
    if isinstance(g, CournotGame):
        return g.optimize(objective, method, begin, deadline, start)
    if backend not in ("auto", "enumerate", *available()):
        raise ImportError(
            f"Response backend {backend!r} unavailable. Install its optional dependency."
        )
    if start is not None:
        start = validate(g, start)
    method = method.replace("_", "-")
    info = analyze(g)
    k = as_knapsack(g)
    reason = "Explicit method"
    if method == "auto":
        if objective == "min_potential":
            method = "flow"
            reason = "Convex marginal congestion costs admit integral flow."
        elif (
            objective == "max_welfare"
            and isinstance(g, InspectionGame)
            and len(g.owner) <= 24
        ):
            method = "origins"
            reason = (
                "Enumerate externally visible origins and complete private inspections."
            )
        elif (
            objective == "max_welfare"
            and info.get("deletion")
            and (
                info["signed"]
                or "gurobi" not in available()
                or backend not in ("auto", "gurobi")
            )
        ):
            method = "deletion"
            reason = (
                "Signed interactions or no Gurobi adapter. Native state deletion fits."
            )
        elif objective == "equilibrium" and info.get("native"):
            method = "weighted-core" if info["weighted_potential"] else "core"
            reason = (
                "Itemwise knapsack. Weighted potential detected."
                if method == "weighted-core"
                else "Itemwise knapsack. Use restarted reduced responses."
            )
        elif (
            objective == "min_regret"
            and info.get("native")
            and k.players * len(k.weights[0]) <= 18
        ):
            method = "native-exact"
            reason = "Small knapsack. Enumerate with native regret bounds."
        elif objective == "equilibrium":
            method = "brd"
            reason = {
                RoutingGame: "DAG shortest-path responses",
                AssignmentGame: "Eligible-server responses",
                InspectionGame: "County coverage responses",
            }.get(type(g), "Sequential strict best responses")
        elif "gurobi" in available() and backend in ("auto", "gurobi"):
            method = "bzr"
            reason = "Use a Gurobi master with deviation cuts and additional response sweeps."
        else:
            method = "exact"
            reason = "Finite strategy enumeration. Suitable for small games."
    if objective == "max_welfare" and method in (
        "core",
        "weighted-core",
        "open-core", "guard20", "component-core", "adaptive-open", "adaptive-potential", "approx-core",
        "damped",
        "joint",
        "brd",
        "native-exact",
    ):
        raise ValueError("Welfare selection requires exact, deletion, zr or bzr")
    if method == "deletion" and objective == "min_regret":
        raise ValueError("Deletion only tests pure equilibria")
    if start is not None and method in ("exact", "native-exact", "origins", "flow"):
        raise ValueError("Enumeration does not use a start")
    # A complete no-improvement sweep certifies the seed. Keep the same
    # deadline for the master, including model construction and seeding.
    fallback = None
    if (method in ("zr", "bzr") and objective in ("equilibrium", "max_welfare")
            and k is not None and backend == "auto" and seed_equilibrium):
        stop = min(deadline, begin + min(0.05, 0.15 * seconds))
        if monotonic() < stop:
            try:
                sweeps = min(max_sweeps, 1 if start is not None else 4)
                candidate, stable, _ = brd(k, start, backend, stop, sweeps)
                if stable and (start is None or candidate == start):
                    fallback = start = candidate
            except TimeoutError:
                pass
        if callback_stats is not None:
            callback_stats["seed_verified"] = fallback is not None
    try:
        if method in ("core", "weighted-core", "open-core", "guard20", "component-core", "adaptive-open", "adaptive-potential", "approx-core", "damped", "joint", "native-exact", "deletion"):
            if not fits(k, method == "deletion"):
                raise ValueError(
                    "This game exceeds native limits or lacks the required itemwise knapsack structure"
                )
            x, done, bound = native(
                k,
                "exact" if method == "native-exact" else method,
                deadline,
                start,
                seed,
            )
        elif method == "flow":
            from .special import flow

            if not isinstance(g, (AssignmentGame, RoutingGame)) or objective not in (
                "min_potential",
                "equilibrium",
            ):
                raise ValueError(
                    "Use flow for potential or discovery on assignment and routing games"
                )
            x, done, bound = flow(g, deadline)
        elif method == "origins":
            from .special import origins

            if not isinstance(g, InspectionGame) or objective == "min_regret":
                raise ValueError("Use origins for inspection welfare or discovery")
            x, done, bound = origins(g, deadline)
        elif method == "exact":
            x, done, bound = exhaustive(g, objective, deadline)
        elif method == "brd":
            x, done, bound = brd(g, start, backend, deadline, max_sweeps)
        elif method in ("zr", "bzr", "zr-exchange", "bzr-exchange", "zr-residual", "bzr-residual", "zr-fractional", "bzr-fractional", *_EXCHANGE_POLICIES):
            if method == "exchange-portfolio" or method.endswith(("-exchange", "-residual", "-fractional", "-root", "-tree", "-adaptive")):
                if objective == "min_regret":
                    raise ValueError("Exchange cuts require a pure equilibrium objective")
                if k is None or any(
                    int(v) != v
                    for i, weights in enumerate(k.weights)
                    for v in (*weights, k.capacity[i])
                ):
                    raise ValueError("Exchange cuts require an itemwise knapsack with integral weights and capacities")
                if any(sum(w) + (len(w)*k.players+1)*(b+1) > 2**45
                       for w,b in zip(k.weights,k.capacity)):
                    raise ValueError("Rescale the knapsack before adding exchange cuts")
            from .lazy import separate

            x, done, bound = separate(
                g, objective, method, deadline, backend, start, seed,
                primal_search=primal_search, stats=callback_stats,
            )
        else:
            raise ValueError(
                "Unknown method. Choose auto, adaptive, agentic, brd, core, damped, joint, weighted_core, open_core, guard20, component_core, adaptive_open, adaptive_potential, approx_core, exact, deletion, flow, origins, zr, bzr, zr_exchange, bzr_exchange, zr_residual, bzr_residual, zr_fractional or bzr_fractional. Use zr_exchange_adaptive, bzr_exchange_adaptive or exchange_portfolio for sign-based scope. Add _root or _tree to exchange and residual methods for fractional separation."
            )
    except TimeoutError:
        x, done, bound = None, False, None
    if fallback is not None:
        def welfare(plan):
            return sum(g.utility(i, a, plan) for i, a in enumerate(plan))

        if x is None or (objective == "max_welfare" and welfare(fallback) > welfare(x)):
            if done or (bound is not None and welfare(fallback) > bound + 1e-5):
                raise RuntimeError("Master result excludes a verified start")
            x = fallback
    evidence = verify_game(g, x, backend=backend) if x is not None else None
    status = "limit"
    if evidence and evidence.is_equilibrium and objective == "equilibrium":
        status = "equilibrium"
    elif evidence and objective == "min_potential":
        if not evidence.is_equilibrium:
            raise RuntimeError("Potential minimizer is unstable")
        status = "optimal"
    elif evidence and objective == "min_regret" and (done or evidence.regret == 0):
        status = "optimal"
        bound = evidence.regret
    elif objective == "max_welfare" and evidence:
        if not evidence.is_equilibrium:
            raise RuntimeError("Unstable welfare incumbent")
        if done:
            status = "optimal"
            bound = evidence.welfare
        else:
            status = "incumbent"
    elif done and evidence is None and objective != "min_regret":
        status = "no_equilibrium"
    elif done and evidence and objective == "equilibrium":
        if method == "native-exact":
            status = "no_equilibrium"
        else:
            raise RuntimeError("Unstable result from equilibrium solver")
    if objective == "equilibrium":
        bound = None
    if objective == "min_regret" and bound is None:
        bound = 0
    return Result(
        status, objective, method, reason, monotonic() - begin, bound, g, evidence
    )
