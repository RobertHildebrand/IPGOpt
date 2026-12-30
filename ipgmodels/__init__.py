"""Index actions by item or site, and routes by arc. All scores maximize utility."""

from dataclasses import dataclass
from .backends import Model, available, register, optimize


@dataclass(frozen=True)
class Response:
    action: tuple
    utility: int
    gain: int


class Game:
    def solve(self, **options):
        from .engine import solve_game
        return solve_game(self, **options)

    def verify(self, profile, **options):
        from .engine import verify_game
        return verify_game(self, profile, **options)

    def analyze(self):
        from .engine import analyze
        return analyze(self)

    def response(self, i, profile, backend="highs", seconds=10):
        profile = tuple(tuple(a) for a in profile)
        if not 0 <= i < len(profile) or len(profile) != self.players:
            raise ValueError("player index or count")
        for j, action in enumerate(profile):
            if len(set(action)) != len(action) or not self.feasible(j, action):
                raise ValueError("invalid strategy")
        m = self.model(i, profile)
        bits = optimize(m, backend, seconds)
        action = self.decode(bits)
        if not self.feasible(i, action):
            raise ValueError("invalid response")
        value = self.utility(i, action, profile)
        if value != sum(a * b for a, b in zip(m.objective, bits)):
            raise ValueError("objective discrepancy")
        gain = value - self.utility(i, profile[i], profile)
        if gain < 0:
            raise ValueError("inferior response")
        return Response(action, value, gain)

    def regret(self, profile, backend="highs", seconds=10):
        return max(
            self.response(i, profile, backend, seconds).gain
            for i in range(self.players)
        )


@dataclass(frozen=True)
class KnapsackGame(Game):
    capacity: tuple
    weights: tuple
    profit: tuple
    effects: tuple  # effects[i][k][j]

    def __post_init__(self):
        n = len(self.capacity)
        if (
            n == 0
            or min(self.capacity) < 0
            or len(self.weights) != n
            or len(self.profit) != n
            or len(self.effects) != n
        ):
            raise ValueError("invalid player data")
        m = len(self.weights[0])
        if (
            not m
            or any(len(w) != m or min(w) < 0 for w in self.weights)
            or any(len(p) != m for p in self.profit)
        ):
            raise ValueError("invalid item data")
        if any(len(r) != n or any(len(v) != m for v in r) for r in self.effects):
            raise ValueError("expected player by player by item coefficients")

    @property
    def players(self):
        return len(self.capacity)

    def feasible(self, i, a):
        return (
            all(0 <= j < len(self.weights[i]) for j in a)
            and sum(self.weights[i][j] for j in a) <= self.capacity[i]
        )

    def model(self, i, x):
        p = tuple(
            v + sum(self.effects[i][k][j] for k, a in enumerate(x) if k != i and j in a)
            for j, v in enumerate(self.profit[i])
        )
        return Model(p, ((dict(enumerate(self.weights[i])), "<=", self.capacity[i]),))

    def utility(self, i, a, x):
        return sum(
            self.profit[i][j]
            + sum(self.effects[i][k][j] for k, b in enumerate(x) if k != i and j in b)
            for j in a
        )

    def decode(self, b):
        return tuple(j for j, v in enumerate(b) if v)


@dataclass(frozen=True)
class RoutingGame(Game):
    players: int
    sink: int
    arcs: tuple  # (u,v,intercept,slope), source 0, topological vertex numbers

    def __post_init__(self):
        if (
            self.players < 1
            or self.sink < 1
            or not all(0 <= u < v <= self.sink for u, v, a, b in self.arcs)
        ):
            raise ValueError("expected a topologically numbered DAG")

    def feasible(self, i, a):
        v = 0
        for j in a:
            if not 0 <= j < len(self.arcs) or self.arcs[j][0] != v:
                return False
            v = self.arcs[j][1]
        return v == self.sink

    def model(self, i, x):
        obj = tuple(
            -a - b * (1 + sum(j in path for k, path in enumerate(x) if i != k))
            for j, (u, v, a, b) in enumerate(self.arcs)
        )
        rows = [{} for _ in range(self.sink + 1)]
        for j, (u, v, a, b) in enumerate(self.arcs):
            rows[u][j] = 1
            rows[v][j] = -1
        return Model(
            obj,
            tuple(
                (r, "=", int(j == 0) - int(j == self.sink)) for j, r in enumerate(rows)
            ),
        )

    def utility(self, i, a, x):
        return -sum(
            self.arcs[j][2]
            + self.arcs[j][3] * (1 + sum(j in p for k, p in enumerate(x) if k != i))
            for j in a
        )

    def decode(self, b):
        return tuple(
            sorted((j for j, v in enumerate(b) if v), key=lambda j: self.arcs[j][0])
        )


@dataclass(frozen=True)
class InspectionGame(Game):
    owner: tuple
    capacity: tuple
    trips: tuple  # origin, destination, positive integer weight

    def __post_init__(self):
        if (
            not self.capacity
            or min(self.capacity) < 0
            or not self.owner
            or not all(0 <= i < len(self.capacity) for i in self.owner)
        ):
            raise ValueError("invalid county data")
        if not all(
            0 <= u < len(self.owner) and 0 <= v < len(self.owner) and w > 0
            for u, v, w in self.trips
        ):
            raise ValueError("invalid trip")

    @property
    def players(self):
        return len(self.capacity)

    def feasible(self, i, a):
        return len(a) <= self.capacity[i] and all(
            0 <= j < len(self.owner) and self.owner[j] == i for j in a
        )

    def model(self, i, x):
        selected = {j for k, a in enumerate(x) if i != k for j in a}
        n = len(self.owner)
        rows = [
            ({j: 1 for j, o in enumerate(self.owner) if o == i}, "<=", self.capacity[i])
        ]
        rows.extend(({j: 1}, "=", 0) for j, o in enumerate(self.owner) if o != i)
        obj = [0] * n
        for u, v, w in self.trips:
            if self.owner[v] != i:
                continue
            rows.append(({len(obj): 1, u: -1, v: -1}, "<=", int(u in selected)))
            obj.append(w)
        return Model(tuple(obj), tuple(rows))

    def utility(self, i, a, x):
        selected = set(a) | {j for k, s in enumerate(x) if k != i for j in s}
        return sum(
            w
            for u, v, w in self.trips
            if self.owner[v] == i and (u in selected or v in selected)
        )

    def decode(self, b):
        return tuple(j for j, v in enumerate(b[: len(self.owner)]) if v)


@dataclass(frozen=True)
class SweepResult:
    profile: tuple
    equilibrium: bool
    sweeps: int
    moves: int


def dynamics(game, initial, backend="highs", max_sweeps=100, seconds=10):
    """Strict sequential updates. seconds limits each backend call, not the sweep."""
    if max_sweeps < 1:
        raise ValueError("at least one sweep required")
    x = list(map(tuple, initial))
    moves = 0
    for sweep in range(1, max_sweeps + 1):
        before = moves
        for i in range(game.players):
            r = game.response(i, x, backend, seconds)
            if r.gain > 0:
                x[i] = r.action
                moves += 1
        if moves == before:
            return SweepResult(tuple(x), True, sweep, moves)
    return SweepResult(tuple(x), False, max_sweeps, moves)


@dataclass(frozen=True)
class AssignmentGame(Game):
    offers: tuple  # player-specific {server: fixed cost}
    delay: tuple   # (intercept, slope)

    def __post_init__(self):
        if not self.offers or any(not r or any(not 0 <= j < len(self.delay)
                                              for j in r) for r in self.offers):
            raise ValueError("empty or invalid offers")
        if any(b < 0 for a,b in self.delay):
            raise ValueError("negative slope")

    @property
    def players(self):
        return len(self.offers)

    def feasible(self,i,a):
        return len(a)==1 and a[0] in self.offers[i]

    def model(self,i,x):
        obj=tuple(-self.offers[i].get(j,0)-a-b*(1+sum(j in r for k,r in enumerate(x) if i!=k))
                  for j,(a,b) in enumerate(self.delay))
        rows=[({j:1 for j in self.offers[i]},'=',1)]
        rows.extend(({j:1},'=',0) for j in range(len(obj)) if j not in self.offers[i])
        return Model(obj,tuple(rows))

    def utility(self,i,a,x):
        j=a[0]
        v,b=self.delay[j]
        return -self.offers[i][j]-v-b*(1+sum(j in r for k,r in enumerate(x) if k!=i))

    def decode(self,b):
        return tuple(j for j,t in enumerate(b) if t)


from .separation import (routing_bounds, assignment_bounds, inspection_bounds,
                         separate, Conflict, exchange_cut, ExchangeCut)
