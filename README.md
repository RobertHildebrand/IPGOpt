# IPGOpt

**Model and solve pure Nash equilibrium problems in Python.**

IPGOpt lets each player choose binary decisions under private linear constraints. Payoffs can include products of decisions. Ask for a stable plan, the best total utility among stable plans, or the smallest maximum gain from a unilateral deviation.

Robert Hildebrand and Hyunwoo Lee · 0.2.1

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

In 0.2.1, ZR and BZR can keep a verified equilibrium if the welfare search times out. With the default response backend, they first try a short search on recognized knapsack games. Use `seed_equilibrium=False` to disable it.

## How fast is IPGOpt?

On 48 knapsack inputs with three seconds per method, the weighted-core setting returned a verified equilibrium on 43 and RRR-BRD on 42. The median speedup was 22.47× on 42 shared successes. This experiment measured discovery. Proving that a stable plan has the highest possible welfare is a separate task.

[Compare methods and inspect the timing data](https://github.com/RobertHildebrand/IPGOpt/blob/main/benchmarks/README.md) · [Performance profiles](https://roberthildebrand.github.io/IPGOpt/#profiles) · [Advanced solver options](https://github.com/RobertHildebrand/IPGOpt/blob/main/docs/solver-options.md)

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

## Companion monograph

[**Integer Programming Games, Part I — Pure Nash Equilibria**](https://github.com/RobertHildebrand/IPGOpt/blob/main/book/README.md) accompanies IPGOpt. The reading guide links to the algorithm index, computational comparisons and worked examples. [Download the PDF](https://github.com/RobertHildebrand/IPGOpt/blob/main/book/IPG-Monograph-R39.pdf) · 299 pages.

The MIT license covers the software. The monograph is distributed separately under its own terms.

## Test a source checkout

Use a virtual environment. From the repository root, build and install the native executables and run the installed package in isolated mode, as CI does.

```sh
python -m pip install . highspy ortools scipy
python -I -m unittest discover -s tests -v
```

Install `gurobipy` for the optional ZR/BZR tests. A plain `pytest` invocation from the checkout can import the unbuilt source before the installed wheel. Reinstall after editing native code.
