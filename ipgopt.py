"""Python interface to the IPGOpt executable, using only stdlib."""
import json
import os
import subprocess
from ipgmodels import KnapsackGame, RoutingGame, AssignmentGame, InspectionGame
from ipgmodels import Game as Template
from ipgmodels.algebra import Game, xsum
from ipgmodels.cournot import CournotGame
from ipgmodels.gurobi import from_gurobi
from ipgmodels.regret_bound import regret_bound
from ipgmodels.advisor import OllamaAdvisor
from ipgmodels.engine import Result, Verification, solve_game, verify_game, analyze

from pathlib import Path


def _tool(name):
    filename = name + ".exe" if os.name == "nt" else name
    return Path(__file__).resolve().parent / "bin" / filename


_BINARY = _tool("ipgopt")


def _call(*args):
    if not _BINARY.is_file():
        raise RuntimeError("build IPGOpt with make first")
    run = subprocess.run([_BINARY, *args], text=True, capture_output=True)
    if run.returncode:
        raise ValueError(run.stderr.strip())
    return json.loads(run.stdout)


def verify(instance, profile, **options):
    """Check feasibility and return unrestricted integer deviation gains."""
    if isinstance(instance,(Game,Template,CournotGame)):
        return verify_game(instance,profile,**options)
    if options:raise TypeError("File verification does not accept model options")
    return _call("verify", instance, *profile)


def solve(instance, *, method=None, seconds=1.0, seed=17, start=None, **options):
    """Minimize maximum regret via a specified method or automatic selection."""
    if isinstance(instance,(Game,Template,CournotGame)):
        return solve_game(instance, method=method or "auto", seconds=seconds, seed=seed, start=start, **options)
    if options:raise TypeError("Use a Game object for objective or backend options")
    if method is None:method="brd"
    if method not in {"joint","damped","polish","sparse","prices", "repair", "core", "weighted-core", "open-core", "guard20", "component-core", "adaptive-open", "adaptive-potential", "approx-core", "brd", "exact", "local", "block", "auto", "pareto"}:
        raise ValueError("method must be joint, damped, polish, sparse, prices, repair, core, weighted-core, open-core, guard20, component-core, adaptive-open, adaptive-potential, approx-core, brd, exact, local, block, auto or pareto")
    args = [method, instance, "--seconds", str(seconds)]
    if method not in {"exact", "pareto"}:
        args.extend(["--seed", str(seed)])
    if start is not None:
        args.extend(["--start", *start])
    return _call(*args)


def select(instance, *, config="E", seconds=1.0):
    """Maximize total welfare over pure equilibria on a binary knapsack game."""
    run = subprocess.run([_tool("select"), instance, config, str(seconds)],
                         text=True, capture_output=True)
    if run.returncode:
        raise ValueError(run.stderr.strip())
    return json.loads(run.stdout)


def resources(instance, *, second=None, config="T", seconds=1.0):
    """Select a welfare-maximizing equilibrium with one or two private budgets."""
    run = subprocess.run([_tool("resources"), instance,
                          second if second is not None else "-", config, str(seconds)],
                         text=True, capture_output=True)
    if run.returncode:
        raise ValueError(run.stderr.strip())
    return json.loads(run.stdout)


def strategic(instance, *, config="J", seconds=1.0, start=None, trace=None):
    """Exact single-resource welfare selection. S supports proof traces, J backjumps."""
    if config not in ("S", "J", "T", "W"):
        raise ValueError("config must be S, J, W or T")
    if trace is not None and config != "S":
        raise ValueError("trace requires S")
    if config == "T":
        args = [_tool("resources"), instance, "-", "T", str(seconds), "--proof"]
    else:
        args = [_tool("strategic"), instance, config, str(seconds)]
    if trace is not None:
        args.extend(["--trace", trace])
    if start is not None:
        args.extend(start)
    run = subprocess.run(args, text=True, capture_output=True)
    if run.returncode:
        raise ValueError(run.stderr.strip())
    return json.loads(run.stdout)


def implicit(instance, *, config="P", seconds=1.0, start=None):
    """Exact if exhausted. Search single private-budget games by individual bits."""
    args = [_tool("implicit"), instance, config, str(seconds)]
    if start is not None:
        args.extend(start)
    run = subprocess.run(args, text=True, capture_output=True)
    if run.returncode:
        raise ValueError(run.stderr.strip())
    return json.loads(run.stdout)


def slack_bound(instance, *, mode="dual", seconds=1.0):
    """Certified lower bound on minimum maximum regret from slack classes."""
    run = subprocess.run([_tool("bound"), instance, mode, str(seconds)],
                         text=True, capture_output=True)
    if run.returncode:
        raise ValueError(run.stderr.strip())
    return json.loads(run.stdout)


def price_bound(instance, *, mode="adaptive", seconds=2.0):
    """Multi-item lower bounds. Modes are box, adaptive, pack, pivot, deep and long."""
    p = subprocess.run(
        [_tool("cover"), instance, mode, str(seconds)],
        text=True,
        capture_output=True,
    )
    if p.returncode:
        raise ValueError(p.stderr.strip())
    return json.loads(p.stdout)


def min_regret(instance, *, seconds=6.0, method="combined", seed=139):
    """Single-job, process CPU budget including waited-for child processes (POSIX).
    Windows uses elapsed wall time including child processes.
    For Type C study files. A proof targets one less than the incumbent.
    The fallback may visit exponentially many profiles. Only matching endpoints
    or exhaustion permit an optimal status. The field direct says how the price
    tree ended. "time" means the budget ran out. "open" means a terminal price box
    survived every test, so more time with the same tests cannot close the target.
    """
    import time
    if os.name != "nt":
        import resource

    def cpu():
        if os.name == "nt":
            return time.perf_counter()
        u = resource.getrusage(resource.RUSAGE_CHILDREN)
        return time.process_time() + u.ru_utime + u.ru_stime

    if method not in ("combined", "reference") or seconds <= 0:
        raise ValueError("invalid configuration or budget")
    if method == "combined":
        if __package__:
            from .column_pool import pack
        else:
            from column_pool import pack
    start = cpu()

    def remaining():
        return max(0.0, seconds - (cpu() - start))

    if method == "combined":
        x = pack(Path(instance), seconds / 3, seed=seed)["profile"]
    else:
        x = solve(instance, method="polish", seconds=seconds / 3, seed=seed)["profile"]
    ub = verify(instance, x)["regret"]
    initial = ub
    discovery = cpu() - start
    lb, tree, source, nodes = 0, "", "none", 0
    direct = "not run"
    if ub and remaining() > 0.005:
        if method == "reference":
            z = slack_bound(instance, mode="swap", seconds=remaining())
            lb, source = z["lower"], "swap"
        else:
            # Reserve the last quarter of the proof phase for secondary bounds and DFS.
            if ub <= 10000:
                a = subprocess.run(
                    [
                        _tool("cover"),
                        instance,
                        "deep",
                        str(0.75 * remaining()),
                        str(ub - 1),
                    ],
                    capture_output=True,
                    text=True,
                )
                if not a.returncode:
                    lb, tree, source, direct = ub, a.stdout, "deep", "certified"
                elif a.stderr.strip() in ("time", "open"):
                    direct = a.stderr.strip()
                else:
                    raise ValueError(a.stderr.strip())
            if ub > lb and remaining() > 0.01:
                mode = "swap" if len(x) >= 8 else "adaptive"
                bound = slack_bound if mode == "swap" else price_bound
                lb = bound(instance, mode=mode, seconds=0.75 * remaining())["lower"]
                source = mode
            if ub > lb and remaining() > 0.005:
                a = subprocess.run(
                    [_tool("complete"), instance, str(remaining()), *x],
                    text=True,
                    capture_output=True,
                    check=True,
                )
                z = json.loads(a.stdout)
                x, nodes = z["profile"], z["nodes"]
                ub = verify(instance, x)["regret"]
                if z["exhausted"]:
                    lb, source = ub, "enumeration"
    if lb > ub:
        raise RuntimeError("inconsistent proof")
    return dict(
        method=method,
        profile=x,
        regret=ub,
        lower=lb,
        proof=source,
        direct=direct,
        tree=tree,
        status="optimal" if lb == ub else "open",
        discovery=discovery,
        initial=initial,
        elapsed=cpu() - start,
        budget_clock="wall" if os.name == "nt" else "cpu",
        nodes=nodes,
    )


def main():
    """Forward command line arguments to the packaged solver."""
    import sys
    return subprocess.call([_BINARY, *sys.argv[1:]])
