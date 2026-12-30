"""Opt-in, bounded selection among existing solvers. Optional local advisor."""

from copy import deepcopy
from dataclasses import replace
from time import perf_counter as monotonic

from . import KnapsackGame
from .algebra import Game
from .backends import available
from .engine import Result, analyze, solve_game
from .oracles import count, validate


def portfolio(game, objective, backend, seed, start, sweeps, begin, deadline, advisor, mode):
    if not isinstance(game, (Game, KnapsackGame)) or objective not in (
        "equilibrium", "max_welfare"
    ):
        raise ValueError("Agentic mode supports binary Game and KnapsackGame "
                         "for equilibrium or max_welfare")
    if backend not in ("auto", "enumerate", *available()):
        raise ImportError(f"Response backend {backend!r} unavailable")
    if advisor is not None and not callable(advisor):
        raise TypeError("advisor must be callable")
    from .advisor import OllamaAdvisor
    if mode == "agentic" and advisor is None:
        advisor = OllamaAdvisor(seed=seed)
    if start is not None:
        start = validate(game, start)
    info = analyze(game)
    size = (sum(map(len, game.weights)) if isinstance(game, KnapsackGame)
            else sum(len(p.names) for p in game.players))
    search = ["brd"]
    if info.get("native"):
        search.insert(0, "weighted-core" if info["weighted_potential"] else "core")
    if info.get("native") and not info["weighted_potential"] and size <= 2000:
        # Probe with a few deterministic sweeps before randomized restarts.
        search.reverse()
    proof = []
    if size <= 18:
        proof.append("exact")
    if info.get("deletion"):
        proof.append("deletion")
    if backend == "gurobi":
        proof.append("bzr")
    # On small welfare problems go straight to a proof. Otherwise probe,
    # switching after failure or passing a verified stable plan to the proof.
    if objective == "max_welfare" and proof and size <= 32:
        proof.sort(key=lambda a: a != "deletion")
    trace = []
    best = None
    while search or proof:
        # Once stable, spend the entire remainder on the chosen proof attempt.
        actions = (proof if best else search + proof)
        left = deadline - monotonic()
        if not actions or left <= 0:
            break
        action = (proof[0] if proof and objective == "max_welfare" and size <= 32
                  else actions[0])
        source = "rule"
        advice_start = monotonic()
        if advisor is not None and (len(actions) > 1 or not isinstance(advisor, OllamaAdvisor)):
            context = dict(structure=info, players=count(game), variables=size,
                           objective=objective, actions=actions, history=trace,
                           remaining_seconds=left)
            if isinstance(advisor, OllamaAdvisor):
                from http.client import HTTPException
                try:
                    action = advisor(deepcopy(context))
                    source = "ollama"
                except (HTTPException, OSError, RuntimeError, KeyError, ValueError, TypeError) as exc:
                    source = "fallback-" + type(exc).__name__
            else:
                action = advisor(deepcopy(context))
                source = "custom"
            if type(action) is not str or action not in actions:
                raise ValueError("advisor must choose an offered action")
        advice_time = monotonic() - advice_start
        left = deadline - monotonic()
        if left <= 0:
            trace.append(dict(method="none", status="limit", source=source,
                              advice_seconds=advice_time, runtime=0, budget=0))
            break
        discovery = action in search
        (search if discovery else proof).remove(action)
        budget = left
        if discovery and (proof or search):
            budget *= 0.2 if objective == "max_welfare" else 0.65
        probe = action == "brd" and "core" in search
        if probe:
            budget = min(budget, left * .12)
        warm = None if action == "exact" else (best.profile if best else start)
        result = solve_game(
            game, method=action, objective="equilibrium" if discovery else objective,
            seconds=budget, start=warm, seed=seed, backend=backend, max_sweeps=min(sweeps, 4) if probe else sweeps,
        )
        # solve_game checks the full profile via verify_game even after a timeout.
        ev = result.evidence
        stable = ev is not None and ev.is_equilibrium
        trace.append(dict(method=action, budget=budget, runtime=result.runtime,
                          source=source, advice_seconds=advice_time,
                          status=result.status, warm_start=warm is not None,
                          regret=str(ev.regret) if ev else None,
                          welfare=str(ev.welfare) if stable else None))
        if result.status == "no_equilibrium":
            if best or stable:
                raise RuntimeError("Absence proof contradicts a verified incumbent")
            best = result
            break
        if stable:
            if best and ev.welfare < best.evidence.welfare:
                if result.status == "optimal":
                    raise RuntimeError("Proof contradicts a better verified equilibrium")
            else:
                best = result
            if objective == "equilibrium" or result.status == "optimal":
                break
        if discovery and ev and not stable:
            start = ev.profile
        if not discovery:
            break
    if best is None:
        best = Result("limit", objective, mode, "", 0, None, game)
    if best.objective != objective:
        best = replace(best, objective=objective, status="incumbent", best_bound=None)
    reason = " → ".join(step["method"] for step in trace) or "Budget expired"
    if best.evidence:
        best.verify(backend=backend)
    return replace(best, method=mode, reason=reason, trace=tuple(trace),
                   runtime=monotonic() - begin)
