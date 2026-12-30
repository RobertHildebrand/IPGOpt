"""Small binary polynomial language. Variable keys are (player, local index)."""

from dataclasses import dataclass
from fractions import Fraction
from math import isfinite
from numbers import Integral


def scalar(x):
    if isinstance(x, Integral):
        return int(x)
    if isinstance(x, Fraction):
        return x
    if isinstance(x, float) and isfinite(x):
        return Fraction(str(x))
    raise TypeError("Expected a finite number or a decision expression")


@dataclass(frozen=True)
class Row:
    expr: object
    sense: str

    def __bool__(self):
        raise TypeError(
            "Add each inequality separately. Chained comparisons are unsupported."
        )


class Expr:
    def __init__(self, game, terms):
        self.game = game
        self.terms = {k: v for k, v in terms.items() if v}

    def _pair(self, other):
        other = expression(other)
        if (
            self.game is not None
            and other.game is not None
            and self.game is not other.game
        ):
            raise ValueError("Variables belong to different games")
        return self.game or other.game, other.terms

    def __add__(self, other):
        game, rhs = self._pair(other)
        terms = self.terms.copy()
        for k, v in rhs.items():
            terms[k] = terms.get(k, 0) + v
        return Expr(game, terms)

    __radd__ = __add__

    def __neg__(self):
        return Expr(self.game, {k: -v for k, v in self.terms.items()})

    def __sub__(self, other):
        return self + (-expression(other))

    def __rsub__(self, other):
        return other + (-self)

    def __mul__(self, other):
        game, rhs = self._pair(other)
        terms = {}
        for a, c in self.terms.items():
            for b, d in rhs.items():
                k = tuple(sorted(set(a + b)))  # x² = x for binary x
                if len(k) > 2:
                    raise ValueError("Only linear and quadratic payoffs are supported")
                terms[k] = terms.get(k, 0) + c * d
        return Expr(game, terms)

    __rmul__ = __mul__

    def __le__(self, other):
        return Row(self - other, "<=")

    def __ge__(self, other):
        return Row(other - self, "<=")

    def __eq__(self, other):
        return Row(self - other, "=")

    def __bool__(self):
        raise TypeError("A symbolic expression has no truth value")

    def value(self, profile):
        return sum(
            c for k, c in self.terms.items() if all(j in profile[i] for i, j in k)
        )


def expression(x):
    return x if isinstance(x, Expr) else Expr(None, {(): scalar(x)})


def xsum(values):
    terms = {}
    owner = None
    for x in values:
        e = expression(x)
        if owner is not None and e.game is not None and e.game is not owner:
            raise ValueError("Variables belong to different games")
        owner = owner or e.game
        for key, c in e.terms.items():
            terms[key] = terms.get(key, 0) + c
    return Expr(owner, terms)


class Player:
    def __init__(self, game, index, name):
        self.game, self.index, self.name = game, index, name
        self.names = []
        self.constraints = []
        self.payoff = expression(0)

    def add_var(self, name=None, vtype="B"):
        if vtype != "B":
            raise ValueError("Only binary variables are supported")
        j = len(self.names)
        name = name if name is not None else f"x{j}"
        if not isinstance(name, str) or not name or name in self.names:
            raise ValueError("Provide a distinct variable name")
        self.names.append(name)
        return Expr(self.game, {((self.index, j),): 1})

    def add_vars(self, n, vtype="B", name=None):
        if not isinstance(n, Integral) or n < 1:
            raise ValueError("Provide a positive number of variables")
        return tuple(
            self.add_var(f"{name}[{j}]" if name else None, vtype) for j in range(n)
        )

    def _check(self, e):
        if e.game is not None and e.game is not self.game:
            raise ValueError("Unexpected game")

    def add_constraint(self, row):
        if not isinstance(row, Row):
            raise TypeError("Use <=, >= or == between linear expressions")
        self._check(row.expr)
        for k in row.expr.terms:
            if len(k) > 1 or any(i != self.index for i, j in k):
                raise ValueError(
                    "A constraint must be linear and private to its player"
                )
        self.constraints.append(row)
        return row

    def maximize(self, expr):
        e = expression(expr)
        self._check(e)
        self.payoff = e

    def minimize(self, expr):
        """Convert costs to negative utility, including in welfare."""
        self.maximize(-expression(expr))


class Game:
    """Independent binary strategy sets, quadratic utilities, selected-index profiles."""

    def __init__(self, name="Game"):
        self.name = name
        self.players = []

    @staticmethod
    def from_gurobi(model, players, **options):
        """Convert a gurobipy.Model with explicit ownership and utility expressions."""
        from .gurobi import from_gurobi

        return from_gurobi(model, players, **options)

    def add_player(self, name):
        if (
            not isinstance(name, str)
            or not name
            or any(p.name == name for p in self.players)
        ):
            raise ValueError("Provide a distinct player name")
        p = Player(self, len(self.players), name)
        self.players.append(p)
        return p

    def solve(self, **options):
        from .engine import solve_game

        return solve_game(self, **options)

    def verify(self, profile, **options):
        from .engine import verify_game

        return verify_game(self, profile, **options)

    def analyze(self):
        from .engine import analyze

        return analyze(self)

    def feasible(self, i, a):
        p = self.players[i]
        if len(set(a)) != len(a) or any(
            not isinstance(j, Integral) or not 0 <= j < len(p.names) for j in a
        ):
            return False
        profile = {i: set(a)}
        for r in p.constraints:
            v = r.expr.value(profile)
            if v > 0 or (r.sense == "=" and v != 0):
                return False
        return True

    def utility(self, i, a, x):
        return self.players[i].payoff.value(
            [set(a if i == k else b) for k, b in enumerate(x)]
        )
