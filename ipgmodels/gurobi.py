"""Optional import of an existing Gurobi model. No solver import at package startup."""

from collections.abc import Mapping

from .algebra import Expr, Game, expression, scalar, xsum


def _bindings():
    try:
        import gurobipy as gp
    except ImportError as exc:
        raise ImportError(
            "Install the Gurobi extra with pip install '.[gurobi]' from source."
        ) from exc
    return gp


def _variables(gp, block):
    """Preserve container order, including the row-major order of MVars."""
    if isinstance(block, gp.Var):
        yield block
    elif isinstance(block, gp.MVar):
        yield from _variables(gp, block.tolist())
    elif isinstance(block, (str, bytes, set, frozenset)):
        raise TypeError("Give each player an ordered collection of Gurobi variables")
    else:
        if isinstance(block, Mapping):
            block = block.values()
        try:
            iterator = iter(block)
        except TypeError as exc:
            raise TypeError(
                "Expected a Gurobi Var, tupledict, MVar or ordered variable collection"
            ) from exc
        for item in iterator:
            yield from _variables(gp, item)


class GurobiGame(Game):
    """Snapshot of a model. The original Var references are used only for round trips."""

    def gurobi_values(self, result):
        """Return a dictionary keyed by the original gurobipy.Var objects."""
        if result._game is not self:
            raise ValueError("Result belongs to another game")
        if result.profile is None:
            raise ValueError("No returned profile")
        values = {}
        for variables, action in zip(self._blocks, result.profile):
            selected = set(action)
            for j, var in enumerate(variables):
                values[var] = int(j in selected)
        return values

    def profile_from_gurobi(self):
        """Read the source model's current incumbent, without optimizing it."""
        profile = []
        for i, variables in enumerate(self._blocks):
            action = []
            for j, var in enumerate(variables):
                try:
                    value = var.X
                except (AttributeError, _bindings().GurobiError) as exc:
                    raise ValueError(
                        "No accessible Gurobi incumbent. Solve the source model first."
                    ) from exc
                if min(abs(value), abs(value - 1)) > 1e-5:
                    raise ValueError("The source incumbent is not binary")
                if value > 0.5:
                    action.append(j)
            if not self.feasible(i, action):
                raise ValueError(
                    "The incumbent violates the imported private constraints"
                )
            profile.append(tuple(action))
        return tuple(profile)


def from_gurobi(model, players, *, payoffs=None, costs=None, shared_objective=False):
    """Import private binary rows and explicit per-player objectives.

    players maps names to ordered variable blocks. Supply exactly one of payoffs
    (maximize), costs (minimize), or shared_objective=True (use the original
    objective and sense for every player). Only model.update() is called.
    """
    gp = _bindings()
    if not isinstance(model, gp.Model):
        raise TypeError("Expected an existing gurobipy.Model")
    if not isinstance(players, Mapping) or not players:
        raise ValueError("players must map player names to variable blocks")
    if (
        not isinstance(shared_objective, bool)
        or sum((payoffs is not None, costs is not None, shared_objective)) != 1
    ):
        raise ValueError(
            "Supply exactly one of payoffs, costs or shared_objective=True"
        )
    objectives = payoffs if payoffs is not None else costs
    if not shared_objective and (
        not isinstance(objectives, Mapping) or objectives.keys() != players.keys()
    ):
        raise ValueError("Objective keys must match the player names exactly")
    model.update()
    for attr, feature in [
        ("NumQConstrs", "quadratic constraints"),
        ("NumGenConstrs", "general or indicator constraints"),
        ("NumNLConstrs", "nonlinear constraints"),
        ("NumSOS", "SOS constraints"),
        ("NumPWLObjVars", "piecewise-linear objectives"),
        ("NumScenarios", "multiple scenarios"),
        ("IsMultiObj", "multiple objectives"),
    ]:
        if getattr(model, attr, 0):
            raise ValueError(
                f"Cannot import {feature}. Use a binary model with private linear rows."
            )
    game = GurobiGame(model.ModelName or "Gurobi game")
    original = model.getVars()
    blocks = []
    owners = {}
    symbols = {}

    def index(v):
        j = v.index
        if j < 0 or j >= len(original) or not original[j].sameAs(v):
            raise ValueError(
                "Variable is missing, removed or belongs to another Gurobi model"
            )
        return j

    for name, block in players.items():
        p = game.add_player(name)
        variables = tuple(_variables(gp, block))
        if not variables:
            raise ValueError(f"No variables for {name}")
        blocks.append(variables)
        seen = set()
        for v in variables:
            j = index(v)
            if j in owners:
                raise ValueError(f"Variable {v.VarName} assigned more than once")
            owners[j] = p
            if v.VType != gp.GRB.BINARY:
                raise ValueError(
                    f"{v.VarName} must be binary. Unsupported variable type {v.VType}."
                )
            label = v.VarName or f"var_{j}"
            while label in seen:
                label += f"_{j}"
            seen.add(label)
            z = p.add_var(label)
            symbols[j] = z
            can_zero = v.LB <= 0 <= v.UB
            can_one = v.LB <= 1 <= v.UB
            if not (can_zero or can_one):
                raise ValueError(f"Empty binary domain for {label}")
            if not can_zero or not can_one:
                p.add_constraint(z == int(can_one))
    if len(owners) != len(original):
        missing = [v.VarName for v in original if v.index not in owners]
        raise ValueError(
            f"Unassigned variables: {missing[:5]}. Assign every variable to one player."
        )
    game._blocks = tuple(blocks)

    def linear(e):
        return xsum(
            scalar(e.getCoeff(t)) * symbols[index(e.getVar(t))] for t in range(e.size())
        ) + scalar(e.getConstant())

    def translate(e):
        if isinstance(e, (gp.MVar, gp.MLinExpr, gp.MQuadExpr)):
            if e.size != 1:
                raise ValueError("Each objective must be a scalar")
            e = e.item()
        if isinstance(e, gp.Var):
            return symbols[index(e)]
        if isinstance(e, gp.LinExpr):
            return linear(e)
        if isinstance(e, gp.QuadExpr):
            return linear(e.getLinExpr()) + xsum(
                scalar(e.getCoeff(t))
                * symbols[index(e.getVar1(t))]
                * symbols[index(e.getVar2(t))]
                for t in range(e.size())
            )
        if isinstance(e, Expr):
            raise TypeError("Provide Gurobi expressions for imported payoffs")
        return expression(e)

    for row in model.getConstrs():
        e = linear(model.getRow(row)) - scalar(row.RHS)
        ids = {i for key in e.terms for i, j in key}
        if len(ids) > 1:
            raise ValueError(
                f"Constraint {row.ConstrName!r} links players. Only private constraints are supported."
            )
        if not ids:
            value = e.terms.get((), 0)
            if not {"<": value <= 0, ">": value >= 0, "=": value == 0}[row.Sense]:
                raise ValueError(f"Infeasible constant row {row.ConstrName!r}")
            continue
        p = game.players[ids.pop()]
        if row.Sense == "<":
            p.add_constraint(e <= 0)
        elif row.Sense == ">":
            p.add_constraint(e >= 0)
        elif row.Sense == "=":
            p.add_constraint(e == 0)
        else:
            raise ValueError(f"Unknown row sense {row.Sense}")
    shared = translate(model.getObjective()) if shared_objective else None
    minimize = costs is not None or (
        shared_objective and model.ModelSense == gp.GRB.MINIMIZE
    )
    for p in game.players:
        e = shared if shared_objective else translate(objectives[p.name])
        if minimize:
            p.minimize(e)
        else:
            p.maximize(e)
    return game
