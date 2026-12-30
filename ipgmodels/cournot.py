"""Integer Cournot with inverse demand a-Q and costs c_i*q+d_i*q²."""

from dataclasses import dataclass
from numbers import Integral
from time import perf_counter as monotonic

from .oracles import remaining


@dataclass(frozen=True)
class CournotGame:
    intercept: int
    costs: tuple

    def __post_init__(self):
        if (
            not self.costs
            or not isinstance(self.intercept, Integral)
            or self.intercept < 1
            or any(
                not isinstance(c, Integral)
                or not isinstance(d, Integral)
                or c <= 0
                or d < 0
                for c, d in self.costs
            )
        ):
            raise ValueError(
                "Require positive integer intercept and linear costs, nonnegative integer quadratic costs"
            )

    @property
    def players(self):
        return len(self.costs)

    def solve(self, **kwargs):
        from .engine import solve_game

        return solve_game(self, **kwargs)

    def verify(self, profile):
        return self.check(profile)

    def check(self, q):
        from .engine import Verification

        if len(q) != self.players or any(
            not isinstance(x, Integral) or not 0 <= x <= self.intercept for x in q
        ):
            raise ValueError("One integer quantity per firm required")
        pay = []
        gains = []
        total = sum(q)
        for x, (c, d) in zip(q, self.costs):
            b = self.intercept - total + x - c

            def value(k, b=b, d=d):
                return k * (b - (1 + d) * k)

            t = max(0, b // (2 + 2 * d))
            pay.append(value(x))
            gains.append(max(value(t), value(t + 1)) - value(x))
        return Verification(tuple(q), tuple(pay), tuple(gains))

    def optimize(self, objective, method, begin, deadline, start):
        from .engine import Result

        if (
            start is not None
            or method not in ("auto", "grouped", "bracket")
            or (method == "bracket" and objective == "max_welfare")
        ):
            raise ValueError(
                "Use grouped for selection or bracket for discovery, without a start"
            )
        select = objective == "max_welfare"
        if method == "auto":
            method = "grouped" if select else "bracket"
        groups = {}
        for i, cost in enumerate(self.costs):
            key = cost if method == "grouped" else (*cost, i)
            groups.setdefault(key, []).append(i)

        def bounds(Q):
            for key, ids in groups.items():
                c, d = key[:2]
                b = self.intercept - Q - c
                yield (
                    max(0, -((1 + d - b) // (1 + 2 * d))),
                    max(0, (b + 1 + d) // (1 + 2 * d)),
                    ids,
                    c,
                    d,
                )

        def search():
            lo, hi = 0, self.intercept
            while lo <= hi:
                remaining(deadline)
                Q = (lo + hi) // 2
                intervals = list(bounds(Q))
                if sum(l * len(ids) for l, h, ids, c, d in intervals) > Q:
                    lo = Q + 1
                elif sum(h * len(ids) for l, h, ids, c, d in intervals) < Q:
                    hi = Q - 1
                else:
                    break
            else:
                raise RuntimeError("No feasible equilibrium total")
            best = None
            for total in (
                range(max(0, Q - 1), min(self.intercept, Q + 1) + 1) if select else [Q]
            ):
                remaining(deadline)
                q = [0] * self.players
                increments = []
                for l, h, ids, c, d in bounds(total):
                    for i in ids:
                        q[i] = l
                    for k in range(l, h):
                        increments.append((c + d * (2 * k + 1), k, ids))
                need = total - sum(q)
                if need < 0:
                    continue
                if select:
                    increments.sort(key=lambda t: t[:2])
                for price, k, ids in increments:
                    if not need:
                        break
                    take = min(need, len(ids))
                    for i in ids[:take]:
                        q[i] += 1
                    need -= take
                if need:
                    continue
                v = self.check(q)
                if not v.is_equilibrium:
                    raise RuntimeError("Quantity check failed")
                if best is None or v.welfare > best.welfare:
                    best = v
            return best

        try:
            v = search()
        except TimeoutError:
            v = None
        status = (
            "limit"
            if v is None
            else "equilibrium"
            if objective == "equilibrium"
            else "optimal"
        )
        bound = v.welfare if select and v else 0 if objective == "min_regret" else None
        return Result(
            status,
            objective,
            method,
            "Integer Cournot aggregate quantity intervals",
            monotonic() - begin,
            bound,
            self,
            v,
        )
