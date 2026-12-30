# From a decision to a certificate

## Model

Create a Game and add named players. Use add_var() or add_vars(n) for binary decisions. Supply each player's constraints through add_constraint() using <=, >= or ==. Write each side as a linear expression of that player's variables only. Use two rows for a ranged inequality. A rival's choices can affect your objective. They cannot change which of your strategies are feasible.

Use maximize(expression) for utility. minimize(cost) records negative cost, so maximizing total welfare minimizes the sum of costs when all players minimize. Calls replace that player's previous objective. An omitted objective is zero. Use integers or fractions.Fraction for exact coefficients. Finite decimal floats are interpreted via their string representations. Backends use numerical optimization and can reject extreme coefficient ranges.

A binary profile is a tuple per player in creation order. Each inner tuple lists selected indices. For two players, ((0, 2), ()) means the first takes items zero and two and the second takes none. Routing paths list arc indices in traversal order. Cournot profiles contain integer output levels.

## Solve

Call game.solve(objective="equilibrium", method="auto", seconds=10, backend="auto", seed=17, max_sweeps=100). The model method defaults to ten seconds. The legacy module-level solve defaults to one second. Pass seconds explicitly in comparisons. Runtime measures elapsed wall time. The limit is a search target. Native executables use CPU limits. Construction, process overhead, uninterruptible calls and final verification can extend the elapsed time. A time limit without a checked answer is inconclusive.

| Structure | Automatic choice and scope |
|---|---|
| Positive item weights, one private capacity, itemwise effects | Detect consistent positive player scales. Use weighted core when they exist, otherwise restarted core. |
| Small native knapsack welfare | Deletion on signed interactions. For nonnegative interactions use the Gurobi callback if available, otherwise deletion within native limits. |
| Small inspection welfare | Enumerate visible origin patterns and optimize private completions. Automatic up to 24 sites. |
| Server discovery | Compare eligible servers at their post-move loads. |
| Routing discovery | Shortest paths on topologically numbered acyclic graphs. |
| Minimum potential | Integral flow with marginal congestion costs. Total delay may be lower at another equilibrium. |
| Cournot | Search aggregate production for discovery. Group equal costs and allocate cheapest increments for selection. |
| Other binary games | Strict response dynamics for discovery. Gurobi cuts or exhaustive search for selection. |

The sign rule is a heuristic for choosing a solver. The measured R28 comparison used the authors' public BZR program. This package implements its own callback variant. Benchmark it before transferring any speed claim.

## Control the algorithm

- brd changes one strategy at a time on strict improvement. A final sweep without changes verifies stability. max_sweeps controls this Python method.
- weighted_core and core need a recognized integer knapsack. The native deletion solver supports at most three players and 128 items, with bounds on weights and profits. A deletion start must already be stable.
- exact enumerates feasible actions and their products. It can prove nonexistence or positive minimum regret on small games. It has a 100,000-action limit per player. native-exact uses the specialized knapsack search.
- zr checks each integer incumbent in a single Gurobi master. bzr adds response sweeps to generate more globally valid deviation cuts. With minimum regret, one common nonnegative slack relaxes every cut. Only the master optimum or a zero-regret lower-bound match certifies the minimum.
- backend selects a response optimizer, independently of the master. Choose enumerate, highs, scip or gurobi. Auto uses specialized responses where possible and enumerates small private models. For larger models install an optional adapter. If Gurobi is importable but unlicensed, explicitly choose exact on small general games or deletion on supported knapsacks.
- To start from a known plan use start=profile with BRD, core, weighted core, deletion or Gurobi. Enumeration and the aggregate algorithms do not use starts.

## Read the result

| Field | Interpretation |
|---|---|
| profile, payoffs, welfare | Returned actions, player utilities and their sum. Missing if there is no candidate. |
| regret | Largest gain against the same fixed rivals, computed by fresh responses. |
| best_bound | Upper bound for welfare or lower bound for a minimization. May be missing. |
| reason, method, runtime | Selection explanation, actual method and elapsed seconds. |
| status | equilibrium, optimal, no_equilibrium, incumbent or limit |
| is_certified | The question asked has been resolved. A discovery certificate establishes stability only. |
| proves_nonexistence | No pure equilibrium, including the case of a proved strictly positive minimum regret. |

Use result.verify() to recompute payoffs and gains. A separate backend can be requested for binary games, for example result.verify(backend="highs"). Do not modify the model before verification. Solver statuses depend on the backend's numerical and optimality tolerances. A profile check does not independently certify a global bound. The benchmark archives distinguish solver conclusions from replayable tree proofs.

## Convert a Gurobi model

Install the Gurobi extra if needed. A gurobipy.Model with a system-wide objective may represent many different games. Supply one owner per variable and the expression each player optimizes. The original objective is ignored when explicit player objectives are supplied. This example starts with an ordinary centralized model.

```python
import gurobipy as gp
import ipgopt as ipg

model = gp.Model("two buyers")
x = model.addVars(3, vtype=gp.GRB.BINARY, name="x")
y = model.addVars(3, vtype=gp.GRB.BINARY, name="y")
model.addConstr(2*x[0] + x[1] + 3*x[2] <= 4, name="Alice_budget")
model.addConstr(y.sum() <= 2, name="Bob_budget")
profit_a = 5*x[0] + 3*x[1] + 4*x[2] - 2*x[0]*y[0]
profit_b = 4*y[0] + 6*y[1] + 2*y[2] - 3*x[1]*y[1]
model.setObjective(profit_a + profit_b, gp.GRB.MAXIMIZE)

game = ipg.from_gurobi(
    model,
    players={"Alice": x, "Bob": y},
    payoffs={"Alice": profit_a, "Bob": profit_b},
)
result = game.solve(objective="max_welfare")
assert result.is_certified and result.welfare == 14
assert result.verify().gains == (0, 0)
values = game.gurobi_values(result)
print([values[x[j]] for j in range(3)])  # [0, 1, 1]
print([values[y[j]] for j in range(3)])  # [1, 1, 0]
```

The same conversion is available as Game.from_gurobi. Use exactly one objective convention.

- payoffs maps names to expressions to maximize. Negate a cost for a player who minimizes.
- costs maps names to expressions to minimize. Utilities are the negatives of these costs.
- shared_objective=True gives every player the original objective with its original sense. Welfare sums those identical utilities, so it is the number of players times the signed model objective.

Each block can be one Var, an ordered list, an addVars tupledict or an MVar. Dictionary values follow insertion order. Matrix variables follow row-major order. Use matching item order across players for itemwise detection. Gurobi names are labels. Ownership is checked against the actual variables. Expressions may be linear or quadratic, including constants and scalar matrix expressions.

The importer calls model.update() to include pending edits. It does not run optimization, overwrite objectives or modify solution values. Reimport after editing the model. If the original model has an incumbent, use game.profile_from_gurobi() and game.verify(profile) to test it for profitable deviations. A planner optimum can be unstable. Only a stable profile can seed deletion.

To pass a game solution back as a candidate MIP start, keep the original model alive and opt in explicitly.

```python
if result.is_equilibrium:
    for variable, value in game.gurobi_values(result).items():
        variable.Start = value
```

Only binary decision variables and private linear rows are supported. A row involving multiple owners is rejected. Split or reformulate the model only when mathematically equivalent. Quadratic constraints, indicators, other general constraints, SOS, piecewise objectives, multiple objectives and scenarios are rejected. Python callbacks and constraints generated only during optimization are outside the snapshot. Materialize all required feasibility rows before conversion.
