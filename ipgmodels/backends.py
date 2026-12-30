"""Optional binary maximization adapters. Import proprietary packages on demand."""

from dataclasses import dataclass
from importlib.util import find_spec
from math import isfinite


@dataclass(frozen=True)
class Model:
    objective: tuple
    rows: tuple  # (mapping from column to coefficient, relation, rhs)

    def check(self, raw):
        raw = tuple(raw)
        x = tuple(round(a) for a in raw)
        if len(x) != len(self.objective) or any(
            z not in (0, 1) or abs(z - v) > 1e-5 for z, v in zip(x, raw)
        ):
            raise ValueError("nonbinary solution")
        for coeff, sense, rhs in self.rows:
            lhs = sum(x[j] * c for j, c in coeff.items())
            if not {"<=": lhs <= rhs, "=": lhs == rhs}[sense]:
                raise ValueError("backend returned an infeasible solution")
        return x


def highs(m, seconds):
    import highspy as hp

    h = hp.Highs()
    h.silent()
    for k, v in [
        ("threads", 1),
        ("mip_rel_gap", 0.0),
        ("mip_abs_gap", 0.0),
        ("time_limit", seconds),
    ]:
        if h.setOptionValue(k, v) != hp.HighsStatus.kOk:
            raise RuntimeError(k)
    x = [h.addBinary(obj=v) for v in m.objective]
    for row, s, b in m.rows:
        a = h.qsum(c * x[j] for j, c in row.items())
        h.addConstr(a <= b if s == "<=" else a == b)
    h.setMaximize()
    h.run()
    if h.getModelStatus() != hp.HighsModelStatus.kOptimal:
        raise RuntimeError(str(h.getModelStatus()))
    return h.getSolution().col_value


def scip(m, seconds):
    import pyscipopt as sc

    h = sc.Model()
    h.hideOutput()
    h.setIntParam("parallel/maxnthreads", 1)
    h.setRealParam("limits/time", seconds)
    h.setRealParam("limits/gap",0.0)
    h.setRealParam("limits/absgap",0.0)
    x = [h.addVar(vtype="B", obj=v) for v in m.objective]
    for row, s, b in m.rows:
        a = sc.quicksum(c * x[j] for j, c in row.items())
        h.addCons(a <= b if s == "<=" else a == b)
    h.setMaximize()
    h.optimize()
    if h.getStatus() != "optimal":
        raise RuntimeError(str(h.getStatus()))
    return [h.getVal(a) for a in x]


def gurobi(m, seconds):
    import gurobipy as gp

    with gp.Env(empty=True) as env:
        env.setParam("OutputFlag", 0)
        env.start()
        with gp.Model(env=env) as h:
            h.Params.Threads = 1
            h.Params.MIPGap = h.Params.MIPGapAbs = 0
            h.Params.TimeLimit = seconds
            x = h.addVars(len(m.objective), vtype="B", obj=list(m.objective))
            for row, s, b in m.rows:
                a = gp.quicksum(c * x[j] for j, c in row.items())
                h.addConstr(a <= b if s == "<=" else a == b)
            h.ModelSense = -1
            h.optimize()
            if h.Status != gp.GRB.OPTIMAL:
                raise RuntimeError(str(h.Status))
            return [v.X for v in x.values()]


def cplex(m, seconds):
    import cplex as cp

    with cp.Cplex() as h:
        h.set_log_stream(None)
        h.set_results_stream(None)
        h.parameters.threads.set(1)
        h.parameters.timelimit.set(seconds)
        h.parameters.mip.tolerances.mipgap.set(0.0)
        h.parameters.mip.tolerances.absmipgap.set(0.0)
        h.objective.set_sense(h.objective.sense.maximize)
        h.variables.add(obj=list(m.objective), types="B" * len(m.objective))
        h.linear_constraints.add(
            lin_expr=[
                cp.SparsePair(ind=list(r), val=list(r.values())) for r, s, b in m.rows
            ],
            senses="".join("L" if s == "<=" else "E" for r, s, b in m.rows),
            rhs=[b for r, s, b in m.rows],
        )
        h.solve()
        if h.solution.get_status() != h.solution.status.MIP_optimal:
            raise RuntimeError(h.solution.get_status_string())
        return h.solution.get_values()


_registry = {
    "highs": (highs, "highspy"),
    "scip": (scip, "pyscipopt"),
    "gurobi": (gurobi, "gurobipy"),
    "cplex": (cplex, "cplex"),
}


def register(name, solver):
    if name in _registry or not callable(solver):
        raise ValueError(name)
    _registry[name] = (solver, None)


def available():
    """Installed adapters. License availability is checked at solve time."""
    return [k for k, (_, dep) in _registry.items() if dep is None or find_spec(dep)]


def optimize(m, backend, seconds):
    if not isfinite(seconds) or seconds <= 0:
        raise ValueError("positive optimizer time required")
    if backend not in available():
        raise ImportError(f"Response backend {backend!r} unavailable. Install its optional package, e.g. ipgopt[highs].")
    solver, _ = _registry[backend]
    return m.check(solver(m, float(seconds)))
