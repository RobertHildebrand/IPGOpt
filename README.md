# IPGOpt

**Model and solve pure Nash equilibrium problems in Python.**

IPGOpt lets each player choose binary decisions under private linear constraints. Payoffs can include products of decisions. Ask for a stable plan, the best total utility among stable plans, or the smallest maximum gain from a unilateral deviation.

Robert Hildebrand and Hyunwoo Lee · 0.2.0

## How fast is IPGOpt?

**Weighted core returned a verified pure equilibrium 22.47× faster than RRR-BRD at the median.** With three seconds per program on 48 knapsack games, weighted core succeeded on 43 games and RRR-BRD on 42. Weighted core finished first on all 42 they both solved. On a separate public collection, it won all 54 shared successes.

| Task | Methods in order | Solved | Shared | Median speedup |
| --- | --- | ---: | ---: | ---: |
| Find a pure equilibrium · 48 games, 3 s | Weighted core vs RRR-BRD | 43 vs 42 | 42 | **22.47×** |
| Same test | Weighted core vs adapted Zero Regrets | 43 vs 34 | 34 | **28.29×** |
| Same test | Weighted core vs our Cut-and-Play implementation | 43 vs 12 | 12 | **83.61×** |
| Find a pure equilibrium · 72 public games, 1 s | Weighted core vs RRR-BRD | 57 vs 54 | 54 | **22.95×** |
| Prove best welfare or absence · 72 public games, 1 s | BZR vs open-source ZERO | 39 vs 24 | 24 | **2.32×** |
| First equilibrium · 150 ARC games, 1,800 s | BZR vs ZR | 119 vs 114 | 114 | **12.35×** |

For each game both methods solved, we divided the second method’s wall time by the first method’s wall time. The table reports the median of these ratios. The short tests include startup. Adapted Zero Regrets can keep working after finding an equilibrium, and only pure returns count for Cut-and-Play.

**Discovery and proof are different tasks.** On Virginia Tech’s ARC cluster, the hybrid of deletion and BZR proved optimality or nonexistence on 140 games to BZR’s 125, but took **2.09× as long** at the median on their 125 shared proofs.

[Explore the performance profiles](https://roberthildebrand.github.io/IPGOpt/#profiles) for all games, including timeouts, or [read the benchmark protocols](https://github.com/RobertHildebrand/IPGOpt/blob/main/book/IPG-Monograph-R39.pdf#page=9). These comparisons cover specific implementations and game families.

## Companion monograph

[**Integer Programming Games, Part I — Pure Nash Equilibria**](https://github.com/RobertHildebrand/IPGOpt/blob/main/book/README.md) accompanies IPGOpt. The reading guide links to the algorithm index, computational comparisons and worked examples. [Download the PDF](https://github.com/RobertHildebrand/IPGOpt/blob/main/book/IPG-Monograph-R39.pdf) · 299 pages.

The MIT license covers the software. The monograph is distributed separately under its own terms.

## Install

    python -m pip install ipgopt

On Windows, use the wheel or the [MinGW-w64 build instructions](https://github.com/RobertHildebrand/IPGOpt/blob/main/RELEASE.md).

Use Python 3.10 or later. Wheels are built for Windows x64, macOS 14 or later on Apple Silicon, and Linux x86-64 with glibc 2.24 or later. For a source installation on macOS or Linux, run these commands in the standalone source directory. Source builds require a C++17 toolchain. A compatible wheel needs no compiler.

```sh
python3 -m venv .venv
source .venv/bin/activate
python -m pip install .
```

For a downloaded wheel, give pip the path to the wheel instead.

## Two buyers and three items

Alice has four units of capacity. Bob can choose two items. Both lose profit when their choices overlap on certain items. Either can still choose any affordable set.

```python
import ipgopt as ipg

game = ipg.Game("Two buyers")
alice = game.add_player("Alice")
bob = game.add_player("Bob")
x = alice.add_vars(3, name="buy")
y = bob.add_vars(3, name="buy")

alice.add_constraint(2*x[0] + x[1] + 3*x[2] <= 4)
bob.add_constraint(ipg.xsum(y) <= 2)
alice.maximize(5*x[0] + 3*x[1] + 4*x[2] - 2*x[0]*y[0])
bob.maximize(4*y[0] + 6*y[1] + 2*y[2] - 3*x[1]*y[1])

plan = game.solve()
print(plan.method, plan.reason)
if plan.profile is not None:
    print(plan.profile, plan.verify().gains)

best = game.solve(objective="max_welfare", seconds=5)
assert best.status == "optimal"
assert best.welfare == best.best_bound == 14
assert best.verify().gains == (0, 0)
print(best.profile, best.payoffs)
```

Expected best plan: `((1, 2), (0, 1))`. Alice takes items 1 and 2. Bob takes 0 and 1. Both earn 7. Indices start at zero. Each player's best possible improvement is zero. The selection solver also rules out a better stable plan.

## Already using gurobipy?

Keep your original Gurobi model. Pass its decision blocks and the expressions for the individual profits in one call. With gurobipy installed, import ipgopt as ipg and use

```python
game = ipg.from_gurobi(
    model,
    players={"Alice": x, "Bob": y},
    payoffs={"Alice": profit_a, "Bob": profit_b},
)
result = game.solve(objective="max_welfare")
```

The importer takes a snapshot of private linear rows and binary bounds. Use costs instead of payoffs to minimize each player's expense. See the [complete example](https://github.com/RobertHildebrand/IPGOpt/blob/main/tutorials/10_gurobi_import.ipynb) and [conversion guide](https://github.com/RobertHildebrand/IPGOpt/blob/main/docs/guide.md#convert-a-gurobi-model).

## Choose a question

| Objective | Success means | Suggested method |
|---|---|---|
| equilibrium | Every player's best-response gain is zero | auto, brd, weighted_core |
| max_welfare | No pure equilibrium has higher total utility | deletion, bzr, origins, grouped or exact |
| min_regret | Maximum unilateral gain is globally minimal | exact, native-exact, zr or bzr |
| min_potential | A congestion potential is minimized | flow for routing or assignment |

Use `game.analyze()` to inspect a binary model. Call `game.solve(method="exact")` for exhaustive checks on tiny games. Use `start=plan.profile` to seed a compatible method. The model API also accepts `ipg.solve(game)` and `ipg.verify(game, profile)`. Earlier file-based calls retain their dictionary results.

A time limit can leave the answer open. Check `result.status`, `result.is_equilibrium`, `result.is_certified` and `result.proves_nonexistence`. Verification recomputes deviations for the supplied plan. It does not repeat a global optimization proof.

### Search for incumbents inside the tree

A warm start supplies a single plan before optimization. With Gurobi, enable
`primal_search=True` to search again from rejected integer candidates.

```python
stats = {}
result = game.solve(method="bzr", objective="max_welfare", seconds=30,
                    primal_search=True, callback_stats=stats)
print(result.status, result.welfare, stats["offers"])
```

The first sweep tests every player against the same candidate. Subsequent
sweeps update decisions sequentially, up to four sweeps in total. Only a
complete unchanged sweep can trigger an offer. Gurobi may process the offer
later. The count measures submissions, not accepted incumbents. The optional
statistics dictionary records improving verified profiles with monotonic
timestamps, welfare and whether submission was requested.

Use `zr` for ordinary equilibrium cuts or `bzr` to also add cuts from later
sweeps. Both work with or without submission, including their exchange
variants. Choose an explicit method and either `equilibrium` or `max_welfare`.
The default remains off. This short search does not perform random restarts.

### Optional knapsack exchange cuts

For an itemwise knapsack game with integral weights and capacities, try the following Gurobi callbacks. Each reuses a profitable response to eliminate other profiles that admit the same exchange. The ordinary equilibrium inequalities remain active.

```python
for method in ("zr", "zr_exchange", "zr_residual", "bzr", "bzr_exchange", "bzr_residual"):
    result = game.solve(method=method, objective="max_welfare", seconds=30)
    print(method, result.status, result.welfare, result.best_bound)
```

These optional cuts also support the equilibrium objective. A positive-regret profile may violate the cut, so the minimum-regret solver rejects these methods. The automatic solver selection remains unchanged. The package's BZR uses extra response sweeps. The separate R29 study instruments Lee's research implementation.

Use `zr_residual` or `bzr_residual` to strengthen conditional exchange cuts. They remove changed items from the load expression and cap each remaining weight at the capacity threshold left after accounting for the dropped items. The ordinary exchange methods remain available for comparison. Use `cut.row(game, residual=True)` to export the strengthened row.

### Fractional node separation

For binary knapsack games with integral weights and capacities, compare
`zr_fractional` with `zr_residual` or `bzr_fractional` with `bzr_residual`.
Both node methods retain full incumbent verification and add a bounded
search for violated drops, insertions and swaps at fractional Gurobi nodes.
The first 24 eligible LP callbacks can submit up to six lazy constraints
each. A missed move has no certificate value. The methods apply to
`max_welfare` and `equilibrium`. Automatic selection is unchanged.

```python
stats = {}
result = game.solve(method="bzr_fractional", objective="max_welfare",
                    seconds=1.9, seed=17, callback_stats=stats)
print(result.status, result.best_bound, stats["node_passes"], stats["node_rows"])
```

For debugging, initialize `stats = {"node_trace": []}` to retain node
vectors and submitted inequalities. The trace can be large.

### Choosing coefficients and node scope

For Gurobi on integral knapsack games, choose one entry below. Replace
the zr prefix with bzr to include BZR trajectory separation.

| Exchange row at integer and fractional candidates | Root only | Entire tree |
| --- | --- | --- |
| Original total load | zr_exchange_root | zr_exchange_tree |
| Strengthened residual load | zr_residual_root | zr_residual_tree |

For example, call game.solve(method="bzr_residual_root", objective="max_welfare").
Root includes all eligible optimal fractional relaxations while the processed
node count is zero. Tree also considers later nodes. Both limit each pass to
six rows without a limit on the number of passes. Neither disables exact
integer checks. The older zr_fractional and bzr_fractional retain their
24-pass limit. Root and tree both use the pure mismatch inequality for
exchanges that do not increase weight.

### Adaptive exchange separation

Use zr_exchange_adaptive or bzr_exchange_adaptive on an integral knapsack game.
Both use original exchange coefficients. A negative interaction with another player
selects full-tree separation. Otherwise the fractional separator stops after
the root. Negative standalone profits do not affect this choice. The scope
is fixed once per solve and leaves exact integer separation active.

    stats = {}
    answer = game.solve(method="bzr_exchange_adaptive", objective="max_welfare",
                        seconds=1.90, seed=17, callback_stats=stats)
    print(stats["separation_scope"], answer.status, answer.best_bound)

This is distinct from the general adaptive portfolio. Auto is unchanged.

### Shared-budget adaptive ZR and BZR

    stats = {}
    result = game.solve(method="exchange_portfolio", objective="max_welfare",
                        seconds=1.90, seed=17, callback_stats=stats)
    print(stats["bzr_candidates"], stats["zr_candidates"])

One Gurobi search retains all incumbents, global rows and bounds. After
model setup, integer callbacks starting before the midpoint of the remaining
allowance use adaptive BZR. Later candidates use adaptive ZR. The rule
does not interrupt a sweep already in progress. Both phases use the same
sign-based scope. A proof can end the solve before the switch. The portfolio
does not start a second solve. This is an opt-in knapsack method.

## Optional solvers

The example above runs without a commercial solver. From source, install the extras you need.

```sh
python -m pip install ".[highs]"
python -m pip install ".[scip]"
python -m pip install ".[gurobi]"
python -m pip install ".[combined]"
```

HiGHS, SCIP and Gurobi can solve individual binary responses. The ZR and BZR methods use a Gurobi master with lazy constraints and require a suitable license. The combined extra adds NumPy and OR-Tools for the legacy file-based minimum-regret workflow. External optimizers have their own licenses.

## Explore

- [Website and computational comparisons](https://roberthildebrand.github.io/IPGOpt/)
- [Modeling and solver guide](https://github.com/RobertHildebrand/IPGOpt/blob/main/docs/guide.md)
- [Ten illustrated notebooks with mathematical models, code and worked solutions](https://github.com/RobertHildebrand/IPGOpt/blob/main/tutorials/README.md)
- [Reproduce comparisons](https://github.com/RobertHildebrand/IPGOpt/blob/main/benchmarks/README.md)
- [Native file format and command line](https://github.com/RobertHildebrand/IPGOpt/blob/main/docs/native.md)
- [Adapter interface](https://github.com/RobertHildebrand/IPGOpt/blob/main/PLUGINS.md)
- [Release checks](https://github.com/RobertHildebrand/IPGOpt/blob/main/RELEASE.md)

This version addresses pure strategies and independent feasible sets. Its algebraic variables are binary. The Cournot template separately supports integer quantities. Generalized Nash games with shared constraints and mixed-equilibrium algorithms are outside this release.

## Choosing a solver

Start with `game.solve()` for automatic structural selection. The two
experimental modes below support binary Game and KnapsackGame objects
for equilibrium and max_welfare. Try them on the buyers example.

```python
for method in ("auto", "adaptive", "agentic"):
    result = game.solve(method=method, objective="max_welfare", seconds=3, seed=17)
    print(method, result.status, result.runtime, result.reason)
    for step in result.trace:
        print(step["source"], step["method"], step["advice_seconds"])
    if result.profile is not None:
        print(result.verify().gains, result.payoffs)
```

* **Auto** chooses one method by structure and installed backends.
* **Adaptive** is offline. It tries weighted-core on compatible potential games.
  On other native knapsacks of up to 2,000 variables it probes with up to
  four BRD sweeps and 12% of remaining time before restarting core from the
  observed profile. Larger ones try core first. Discovery stops at zero
  regret. For welfare with at most 32 variables it goes directly to a
  compatible proof method if possible. Otherwise a stable incumbent is
  retained for proof, using deletion, BZR with explicit backend="gurobi",
  or enumeration up to 18 variables. Enumeration ignores starts.
* **Agentic** uses the same actions. When several are available, it asks
  a local Ollama server on 127.0.0.1:11434 running llama3.1:8b for one
  method name. Install and load that model separately if desired. The
  request contains structure flags, dimensions, objective, remaining
  time and step history including aggregate scores. No solver coefficients
  or profiles are sent. The built-in client uses a socket timeout of half
  the remaining time. When unavailable or invalid, advice falls back to
  the rule policy. Check trace sources for ollama, rule and fallback errors.
  Use trusted local models only. IPGOpt never executes model text.

To override the local model, supply a trusted Python callable returning an
offered method name, e.g. `advisor=lambda ctx: ctx["actions"][0]` with
`method="agentic"`. A custom advisor controls its own data handling and
timeouts. Both portfolio modes use one deadline. Ongoing calls and final
profile checks may overrun. Zero regret confirms equilibrium, while
maximum welfare requires an optimal status.

In a matched 36-game Mac pilot at three seconds, all modes found 12/18
discovery targets and certified 18/18 welfare optima. Auto was fastest
on every successful discovery instance. The local model timed out on 12/36
calls. Prefer auto for these workloads.

## Damped responses for directed knapsack games

Try `result = game.solve(method="damped", seconds=2.7, seed=17)` on an
integer itemwise knapsack game. When a profile is available, inspect
`result.verify().gains` for the original unilateral gains. The search
penalizes changed bits within each player's response. After the first ten
sweeps it gives priority to high-regret players. Penalties decrease over a
60-sweep restart cycle and the worst player can fall back to an unpenalized
response. The search stores profiles in order of maximum gain, then summed
gains. Penalties are in half-units of utility and sensitive to payoff scale.

A positive maximum gain is an upper bound on minimum regret. Only zero
certifies a pure equilibrium. No absence or welfare proof is available
from this heuristic. In 18 held-out directed 16-player, 80-item games it
reduced maximum gain versus Auto on all 18, with median paired reduction
67.1%. Neither method reached zero. The default remains Auto.

## Coordinated repair and lower bounds

For a native integer knapsack game, try the following. The lower-bound
function requires the optional OR-Tools dependency in the combined extra.

```python
import ipgopt as ipg
r = game.solve(method="joint", objective="min_regret", seconds=2.7, seed=17)
b = ipg.regret_bound(game, seconds=2.7, seed=17)
if r.profile is not None:
    print("Minimum regret interval", b["lower"], r.verify().regret)
```

These are two separate budgets. Joint uses 65% of the native time for
Damped and the balance for coordinated repair. It identifies a deviation
of the most dissatisfied player and changes other players' packings
to reduce the benefit of that deviation. A short response chain adjusts
the resulting profile. A full best-response check evaluates each proposal
against any unilateral deviation. The joint changes are search moves.

The separate CP-SAT procedure relaxes the deviation sets to dropping
any subset, adding one item and replacing an item with one no heavier.
Only `lower` is a global lower bound. The `relaxation` objective of a
feasible candidate cannot certify a lower bound. A zero lower bound does
not establish existence.

### Multi-item exchanges

Use `ipg.regret_bound(game, method="multi", seconds=2.7, seed=17)` to
retain the single-item checks and also drop up to two selected items
and buy up to two omitted items in the same move. The test includes
unused capacity. Extra moves use the 24 lightest distinct weight classes
per player. All items still participate in the single-item checks.

In a 36-game held-out panel with three players and four items, the
stronger bound equaled the exact minimum on 36 games versus 32 for
the default model. Median time rose from 2.1 to 7.4 ms. On 24 directed
16-player, 80-item games, neither raised the zero lower bound within
the same three-second wall budget. Keep the default unless a tighter
certificate is worth the additional model size. Check the returned
lower bound, never the relaxation incumbent, for a nonexistence proof.

### On-demand exchange cuts

```python
trace = []
b = ipg.regret_bound(game, method="dynamic", seconds=2.7, trace=trace)
print(b["lower"], b.get("rounds", 0), b.get("cuts", 0))
```

This opt-in mode starts from the single-item model, inspects an integer
candidate, and adds violated exchanges between CP-SAT solves. The same
24-class rule as Multi applies. It carries the best valid lower bound
across rounds. A checked candidate can have its ceiling raised to cover
all missing moves. A feasible relaxed candidate does not certify an
equilibrium. Trace entries contain profiles, cuts and solve statuses.
On 24 directed 16-player games the dynamic method returned checked
relaxation candidates on all 24, versus 13 for Multi. All three lower
bounds stayed zero. Single remains the default.

### Approximate weighted potential search

For itemwise knapsack games, try `game.solve(method="approx_core", seconds=3, seed=17)` or `ipgopt approx-core FILE --seconds 3 --seed 17`. The optional search fits positive multipliers from majority ratios to the first player, averages reciprocal effects and accepts a strict best-response improvement only if that score rises. A positive-regret stall triggers a restart. The native output includes accepted, blocked and stalls counters. Only a zero-regret profile establishes equilibrium here.

On 36 directed games the new method and weighted core found the same 24 equilibria. The guard helped on some large games with small perturbations. Weighted core returned lower maximum regret on all 12 independently directed games. The default is unchanged.

### Adaptive potential search and restart controls

For binary itemwise knapsack games use `game.solve(method="adaptive_potential", seconds=2, seed=17)`. This experimental choice differs from the general `adaptive` selector. After checking exact reciprocity it computes the sum of absolute scaled pair differences divided by the sum of absolute scaled coefficients over feasible products. At up to 1% it uses strict ascent, through 15% it releases every fourth veto, and above 15% it spends 70% of the remaining budget on restarted core followed by coordinated repair. Exact passes use uninterrupted core. The native command `ipgopt adaptive-potential FILE --seconds 2` returns the selected branch and discrepancy. These thresholds have yet to be tested near the boundaries.

| Model method | Scheduled restart | Move rejection |
|---|---|---|
| core | 20 sweeps | Off |
| open_core | None | Off |
| guard20 | 20 sweeps | Strict |
| approx_core | None | Strict |

Use hyphens for file methods. Guarded methods still restart after a positive-regret stall. Uncapped searches can cycle without a potential, so keep a deadline. In 48 fresh games open_core found 36 equilibria, weighted_core 34, and adaptive_potential 31. On the 12 independently directed games no method found one. Adaptive search reduced maximum regret relative to weighted_core in all 12. These are incumbent comparisons only. Default dispatch is unchanged.

### Adaptive Open

Use `game.solve(method="adaptive_open", seconds=2, seed=17)` or `ipgopt adaptive-open FILE --seconds 2`. This option runs ordinary uninterrupted Core without vetoes. If exact reciprocity fails and the fitted disagreement exceeds 15%, it reserves 30% of the remaining process CPU time for coordinated repair from the best scored packing. Time spent classifying the game counts against the same budget. A low disagreement does not guarantee convergence.

In a 72-game holdout Adaptive Open and Open Core found equilibria on the same 39 games, Weighted Core on 35. Adaptive Open returned lower maximum regret on 20 of the 33 joint misses with Open Core and tied the other 13. A positive returned regret does not establish nonexistence. Default dispatch is unchanged.

### Component Core

Use `game.solve(method="component_core", seconds=2, seed=17)` for an itemwise knapsack game or `ipgopt component-core FILE --seconds 2` with a native instance. This opt-in discovery method screens choices using strict profit bounds and processes the remaining influence graph in dependency order. It leaves ties available. Acyclic games require just one ordered pass through the unresolved rows after screening, plus scoring. In cyclic groups the solver monitors repeated patterns, jointly enumerates small groups, resamples larger ones and can switch to global coordinated repair. This method does not optimize welfare. All reported regret is measured against the full original responses.

Native diagnostics include `fixed_bits`, `parts`, `largest`, `repeats`, `enumerations`, `restarts` and `interventions`. The last counts switches to global repair. Fixed rows are excluded from the group counts. A failed enumeration can reflect an upstream choice. The method never turns it into a global nonexistence certificate.
