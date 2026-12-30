# Native knapsack file interface

**Project co-developers**
Hyunwoo Lee and Robert Hildebrand

IPGOpt minimizes maximum unilateral regret in binary, itemwise knapsack games with independent private capacities. This initial research implementation supports any number of players and items within the input limits below. The original regret engine provides the following operations.

- **verify** checks feasibility and computes each player's unrestricted best-response gain.
- **brd** searches from an initial profile using randomized best-response sweeps and restarts.
- **core** runs restarted BRD with an exact reduced knapsack solver.
- **weighted-core** uses that solver for moves and scoring. It suppresses restarts on a successful weighted potential test and otherwise runs core with the usual 20-sweep limit per attempt.
- **auto** detects weighted potential interactions and chooses a method.
- **local** combines BRD with sampled Hamming neighborhoods.
- **exact** enumerates feasible strategies with a partial-profile lower bound. Use it for small games and regression tests.
- **pareto** combines nondominated regret vectors for small player counts with redundant capacities.

This reference covers the native file interface. See the modeling guide for the object API and application templates.

## Install with pip

The native solver targets macOS and Linux. The source build needs Python 3.10 or later and a C++17 compiler. From the IPGOpt checkout, run

    python3 -m venv .venv
    source .venv/bin/activate
    python -m pip install .
    ipgopt exact examples/cycle.ipg --seconds 1

To install an existing wheel, pass its file path to pip instead. A wheel includes the native programs. The default install covers search, verification and the exact command without an external solver. Use `python -m pip install ".[combined,highs]"` for the combined minimum-regret routine and the optional HiGHS model backend. For an installed-package check, run `python -I -m unittest discover -s tests -v` from this directory with both extras installed.

The following works outside the source tree.

```python
from importlib.resources import files
from ipgopt import solve, verify

game = files("ipgopt").joinpath("examples", "packing.ipg")
answer = solve(game, method="exact", seconds=1)
assert verify(game, answer["profile"])["regret"] == 0
```

The package contains the solver, ipgmodels and three small examples. IPGLib, the book and laptop benchmark runs are separate. There is no public package release. To build a source archive and a platform wheel locally, install the Python build package and run `python -m build`. The GitHub workflow tests installed wheels without uploading them.

## Build in the source tree

Use a C++17 compiler, GNU Make and Python 3.10 or newer. No external solver or Python package is required. Run these commands at the repository root.

```sh
make
make test
bin/ipgopt auto examples/cycle.ipg --seconds 1
bin/ipgopt local examples/packing.ipg --seconds 1 --seed 17
bin/ipgopt verify examples/cycle.ipg 0 0
bin/ipgopt exact examples/cycle.ipg --seconds 1
bin/ipgopt brd examples/packing.ipg --seconds 1 --seed 17
bin/ipgopt exact examples/packing.ipg --start 011 110 --seconds 1
```

The cycle game has minimum regret 1, so there is no pure equilibrium. The packing example has a pure equilibrium at 011 and 110. The executable prints a JSON object to stdout or returns code 2 with a diagnostic on stderr.

```python
from ipgopt import solve, verify

result = solve("examples/packing.ipg", method="brd", seconds=1, seed=17)
checked = verify("examples/packing.ipg", result["profile"])
assert checked["regret"] == result["regret"]
proof = solve("examples/packing.ipg", method="exact", start=result["profile"])
print(proof["status"], proof["regret"], proof["lower_bound"])
```

The Python interface invokes native programs via subprocess. Historical catalogs are distributed separately.

## Input

Whitespace-separated integers in the native Type C layout. The first two entries give player count n and item count m. The next n entries give capacities. For each item j in order, supply

1. Its zero-based index j.
2. Each player's profit and weight, interleaved in player order.
3. The signed interaction terms c[i,k,j] in row-major order, omitting i=k.

A profile comprises n bit strings of length m. Player i selects items of total own weight at most its capacity. Its payoff is the sum over its selected j of p[i,j] + sum over k different from i of c[i,k,j] times x[k,j]. An empty strategy is feasible. Positive integer weights and nonnegative integer capacities are required. Profits and interactions may be negative.

The parser accepts up to 512 players, 100,000 items, n²m at most 20 million, and absolute input coefficients, capacities and weights at most one billion. Per player divide weights and capacity by the weight gcd, round capacity down, and clip it to the sum of normalized weights. The normalized capacity B may be at most two million, with m(B+1) at most 500 million. Exact mode accepts up to 2,048 binary decisions to bound recursion depth. Enumeration can be exponential even at much smaller dimensions.

## Algorithm and guarantees

For fixed opponents, a player's best response is a 0-1 knapsack. Descending capacity updates compute its value exactly in O(m(B+1)) time and O(B+1) value storage. Reconstructing an action records an additional m(B+1) bits. Payoff values use signed 64-bit integers. The coefficient and dimension limits keep even the sum of absolute deviation gains below 64-bit limits.

BRD starts empty or at a supplied feasible warm start. In each sweep players act in shuffled order and change only on a strict improvement. After 20 sweeps the algorithm restarts with independently shuffled items per player, taking fitting items with probability one half. We rank evaluated profiles by maximum regret and use summed regret to break ties. Exact search only certifies the primary criterion.

**Automatic selection.** Suppose positive scales a[i] satisfy c[i,k,j]/a[i] = c[k,i,j]/a[k] for every pair and item. Symmetric interactions are the case a[i] = 1. After dividing player i's profits and interactions by a[i], each unilateral improvement increases the sum of linear profits plus each pairwise interaction counted once. A finite game with strict improvements therefore reaches a pure equilibrium given sufficient time. Auto tests for such scales exactly and uses uninterrupted shuffled sweeps when it finds them. Otherwise it chooses exact search at up to 16 binary decisions and then local search for at most three players and 100 items. All remaining games use restarted BRD. The size cutoffs are heuristic choices informed by exploratory timing results. The earlier revision 5f7b58a dispatched all asymmetric games larger than 16 decisions to local search. JSON field `selected` reports the dispatched method, including `potential` for uninterrupted sweeps.

**Local search.** The first quarter of the process CPU budget goes to the same restarted BRD as above. From the incumbent, select a player attaining maximum regret and up to two other players uniformly without replacement. Compute their individual best responses against that same reference. Collect all differing bits plus extra bits for which a fresh random unsigned integer modulo m is below three. At radius r, sample up to r+2 distinct collected bits. Enumerate all nonempty flips of at most r sampled bits, check feasibility and evaluate every player's unrestricted response. This is an exact scan of a sampled subspace. Reset r to two on improvement. Otherwise cycle from two through five. The `neighborhoods` counter includes the last scan even if interrupted. The method certifies optimality only when regret reaches zero.

**Pruning proof.** Assign complete private strategies in player order. For assigned player i and item j the payoff per selected unit lies in [l,h]. Include fixed opponents exactly and bound each unassigned term by its minimum and maximum over a bit. In the gain from switching x to y, the multiplier y[j]−x[j] is nonnegative when x[j]=0 and nonpositive otherwise. Thus replacing the unit payoff by l in the first case and h in the second lower-bounds the gain of any feasible deviation in every completion. Maximize this lower bound by one ordinary knapsack and subtract the current payoff evaluated at the same coefficients. If the result reaches the incumbent maximum regret, no completion can improve the incumbent. This remains valid if interval endpoints cannot occur together. Full traversal plus this pruning proves optimality.

**Output.** `regret` is the maximum of `player_regrets` at `profile`. The JSON also reports `payoffs`, `lower_bound`, `evaluated`, `pruned`, `sweeps`, and `cpu_seconds` on POSIX or `wall_seconds` on Windows. Windows native deadlines use elapsed time. Keep these timings separate. Status `optimal` means zero regret or finished exact or Pareto search. Status `verified` confirms a supplied positive-regret profile. Status `time_limit` leaves the universal lower bound of zero. Status `memory_limit` leaves the same lower bound. Only zero regret certifies a pure Nash equilibrium.

**Timing.** The default search limit is one second of single-thread process CPU time including input and initial scoring. Startup scoring always returns a feasible incumbent, even at a zero limit. Deadline checks occur at search boundaries, so long oracle calls may overrun. Candidates evaluated after the deadline are discarded except the initial incumbent. JSON output and Python process launch add overhead. Seed 17 is the default. Time-limited results can vary by host and load.

## Testing

`make test` runs the full suite, including an independent Python action and profile enumerator on 60 seeded small games, a game with no pure equilibrium, timeout semantics, invalid data and a large-integer check. The profile enumerator is confined to tests. `src/game.hpp` contains game data and response oracles. `src/main.cpp` handles search, budgets and the command-line protocol.

## Opt-in Pareto method

Use `bin/ipgopt pareto examples/seven.ipg` or `solve("examples/seven.ipg", method="pareto")`. This exact method requires at most four players and every private capacity to cover all of its item weights. Automatic dispatch is unchanged.

With all capacities redundant, best responses split itemwise. A joint bit state x for one item gives player i the nonnegative regret max(0,v_i) − x_i v_i, where v_i includes the opponents' choices for that item. Starting from zero, add every possible local regret vector to each surviving prefix. Discard any vector dominated componentwise by another, keeping a witness for ties. Each remaining suffix is available to both prefixes and adds the same vector, so discarding the inferior prefix cannot raise the optimum. Minimize the largest coordinate of the final frontier and check its witness with the ordinary full response oracle.

The seven-item example repeats a matching-pennies pattern. Each item adds one to exactly one player's regret. Their summed regret is seven, hence their maximum is at least four. The returned profile splits losses three and four.

The frontier can grow exponentially. With F the maximum intermediate size, incremental dominance checks cost O(m 2^n F (n F + m)) including prefix copies. Each of two layers is capped at the smaller of 4,096 entries and floor(8,388,608 / m) entries. Exceeding this cap returns `memory_limit` with the supplied or empty incumbent. The guard bounds frontier storage only. Ordinary input and scoring limits still apply. Time is checked between vector extensions.

## Optional extensions

See [PLUGINS.md](PLUGINS.md) for game classes, interchangeable best-response optimizers and opt-in block scoring. The six original entry points retain their defaults.

## Welfare selection (R8)

Run make. With IPGLib in the sibling directory, try the following.

    bin/select ../IPGLib/data/type-c/a22 E 0.1
    python3 -c 'import ipgopt; print(ipgopt.select("../IPGLib/data/type-c/a22", config="E", seconds=0.1))'

This native solver maximizes summed payoffs over pure equilibria for the existing diagonal binary knapsack file format. It uses no external optimizer. Limits are eight players, 512 items and 20 million combined capacity-by-stage cells after weight normalization. Two full sets of 64-bit tables can require 320 MB at the limit. Avoid large player counts when possible. Each item has up to 2^n branches.

A uses item welfare bounds and leaf checks. B adds prefix replacement tests. C adds optimistic knapsack bounds to A. D combines B and C independently. E uses incremental response curves to restrict exact suffix weights before computing a welfare bound. The original solve() API and defaults remain unchanged.

An optimal result proves best equilibrium welfare. Infeasible means no pure equilibrium. A limit result can include a verified incumbent and a conservative upper bound (possibly the root bound). Null means unavailable. The CPU deadline is checked periodically and before accepting results. The process may exit after the limit. Counts for objective pruning, strategic rejection, impossible residual weights and leaf checks are reported separately. This is a computational search without an exported tree proof.

## Private resource propagation (R9)

Build with make. The original select command remains available. The new resources command accepts the same item game plus an optional plain text file of second private budgets. Its first row gives the n integer capacities, followed by m rows of n weights in item order, with no index column. All values must be nonnegative. Use a dash for one budget.

    bin/resources game.txt second.txt L 1
    bin/resources game.txt - T 1

In Python use ipgopt.resources("game.txt", second="second.txt", config="L", seconds=1). P tests replacement at used resources and at leaves. R filters the attainable suffix loads. L adds exchange conflicts. T also uses prices, negative-profit elimination and a fixed priced order. The default is T. L was more effective on the two-budget pilot. These are native search methods. The MIP plugins remain separate.

A timeout upper value is the root welfare bound, not an estimate of the current frontier. No root value is returned when initialization was interrupted. Returned profiles use original item order. The time limit includes setup, with polling between operations and every 16 nodes. The maximum is 8 players, 512 items, second capacities of 100000 and 12 million combined stage-by-capacity cells across players, using normalized primary weights. The two main tables can use 192 MB before vector overhead. The method is intended for small capacities and independent private constraints.

## Strategic presolve and backjumping (R10)

For single-resource binary games use the following after make.

    import ipgopt
    a = ipgopt.strategic("game.txt", config="J", seconds=20)
    b = ipgopt.strategic("game.txt", config="S", seconds=20,
                          start=a["profile"] or None, trace="tree.txt")

S uses failed-state probes and chronological search. J adds conflict-directed backjumping. W scores pair propagation without failed-state deletion. T invokes the earlier priced resource solver without internal discovery. Each start must be a complete pure equilibrium and is checked inside the proof budget. Omit start to search from scratch. The ordinary resources and select interfaces retain their defaults. Optimal means maximum total payoff among pure equilibria. Infeasible rules out every pure equilibrium. Limit can include a verified candidate but is inconclusive.

Native usage is bin/strategic FILE S SECONDS --trace OUTPUT [ROWS...] or bin/strategic FILE J SECONDS [ROWS...]. The trace option writes a new file or replaces its contents. Only completed S traces can be checked. The research distribution includes presolve/verify.cpp for the 100-item Type C data. S, W and J support up to three players, 128 columns, normalized weights at most 100000 and absolute unit profits at most one million in addition to the standard input limits. The solver is specific to independent private capacities and within-item effects. The jump counter counts decisions skipped with remaining siblings. Left is the total root domain size after filtering, zero on root contradiction and -1 when unavailable.

## Larger games and separation (R11)

The legacy methods are unchanged by default. Build with make. Try the following in Python.

    import ipgopt
    candidate = ipgopt.solve("game.txt", method="core", seconds=1, seed=17)
    proof = ipgopt.implicit("game.txt", config="P", seconds=1)

The first runs restarted best-response dynamics with exact reduced knapsack recursion. Regret zero certifies existence only. The second attempts maximum welfare selection with individual bits. B is basic capacity and sign propagation, D adds exchange and replacement tests, P adds one pass of root probes. No joint state masks are built. Search can still be exponential. A limit result proves neither existence nor nonexistence without a witness. The reported fixed count is the last recorded number of root decisions fixed, possibly before the probe pass completes. The implicit engine accepts up to 30,000 player-item decisions within the original game format limits. Valid optional starts must be pure equilibria.

The Python package ipgmodels now includes AssignmentGame, routing_bounds, assignment_bounds and inspection_bounds. The first takes a tuple of access-cost dictionaries and a tuple of server (base, slope) pairs. Pass a RoutingGame on an equal-length layered DAG to routing_bounds, an AssignmentGame to assignment_bounds or an InspectionGame to inspection_bounds. Delays are integral and nondecreasing for load propagation. These routines return necessary candidate restrictions. Keep deviation domains unrestricted for arbitrary profiles.

    from ipgmodels import AssignmentGame, assignment_bounds, separate
    game = AssignmentGame(({0:1, 1:8}, {0:2, 1:1}), ((1,2),(2,1)))
    bounds, choices = assignment_bounds(game)
    conflict = separate(game, 0, ((1,), None), backend="highs")

Use None for an unknown opponent. A returned conflict guarantees a strict gain on all completions agreeing with its fixed strategies. An inconclusive answer returns None. Use exchange_cut(game, i, profile, backend="highs") on a complete KnapsackGame profile to obtain an individual-bit cut. Its row(game) method returns coefficients indexed by player times m plus item, a relation and the RHS. It does not automatically modify a solver model. Backends are optional, see PLUGINS.md. Solver limits apply to the underlying optimization, excluding Python data handling and conflict shrinking.

## Joint repair and learned deviations (R12)

Use ipgopt.solve(path, method="prices", seconds=1, seed=17) for persistent prices or method="repair" for block repair. Both use the core best response for the initial 8% and for scoring, and support up to ten players. Prices caches all column patterns (up to 2000 items) and can use about 156 MiB at these limits. Use ipgopt.verify(path, profile) for independent full DP evaluation. A positive regret is an upper bound only.

For welfare selection use ipgopt.implicit(path, config="K", seconds=1). D is rank/pack search, P probes at the root, A projects jointly supported nonnegative choices, C learns deletion and exchange conflicts and K combines A and C. A and K support up to ten players. Hits count prunes by stored conflicts. Units and support count fixings across nodes. Probes are outside the node count. A limit leaves proof incomplete.

## Equilibrium polishing and slack bounds (R13)

Use ipgopt.solve(path, method="polish", seconds=1, seed=17) to start with the price heuristic and optimize short lists for pairs of columns. Up to ten players and 2,000 items are supported. Method "sparse" uses local descent and single flips in place of complete pattern lists and initializes with core BRD. It supports up to 100 players and 2,000 items within the parser limits. Both score feasible candidates by unrestricted responses.

Use ipgopt.slack_bound(path, mode="swap", seconds=1) to bound minimum maximum regret from below. Supported modes are local (drop/add checks), dual (load multipliers) and swap (load multipliers with exchange splits). Limited to ten players and 2,000 items. A positive lower value proves no pure equilibrium exists. A zero lower value is inconclusive. A timeout preserves completed exclusions. Time guards are periodic.

To regenerate a proof of lower bound L > 0 invoke bin/bound FILE swap 120 T with T=L-1, using the successful mode. Accept the stream only after exit status zero. For each subset in descending mask order the prefix tree uses E item, D followed by n nonnegative integer multipliers, or S player weight profit followed by two subtrees. The separate research archive contains a replay checker for the study coefficient and weight ranges. The generic solver normalizes weight gcds and caps capacity by total weight.

## R14 minimum-regret search

The Type C price solver accepts up to 10 players and 1,000 items, normalized weights up to 100 and absolute realized profits up to 1,000. The benchmarked pool uses NumPy 2.3.5 and OR-Tools 9.15.6755. Build the native tools with GCC and make. Run the following from this repository after extracting the research package with the original panels alongside IPGOpt.

```python
import ipgopt
game = "../scalable/games/4-200-8"
result = ipgopt.min_regret(game, seconds=6, method="combined")
print(result["lower"], result["regret"], result["status"])
assert ipgopt.verify(game, result["profile"])["regret"] == result["regret"]
```

The combined pipeline uses a restricted column pool and a verified integer response check, directly tests one below the incumbent, then uses secondary bounds and finite search as time allows. The reference uses polishing and fixed exchange bounds. Run in a dedicated POSIX process because the CPU meter includes waited-for children. Limits are periodic. The solver is exact on matching bounds or complete enumeration. A positive lower endpoint certifies nonexistence. The column pool is heuristic, and its CP-SAT objective alone certifies neither bound.

For proof-only calls use ipgopt.price_bound with mode box, adaptive, pack, pivot, deep or long. For adaptive exchange branching use ipgopt.slack_bound with mode exchange. To write a price proof use bin/cover FILE MODE SECONDS TARGET and accept a complete stream only after successful exit. The independent study checker and format notes are in deep in the research package. The checker covers raw Type C files with unit weight gcd, not every file accepted by the general parser.

### Changes since the R17 experiments

Version 0.1.0.dev2 recognizes weighted potential interactions in auto mode, including disconnected components and ratios whose products exceed machine integers. A spanning forest supplies candidate positive scales. Exact cross-products check every non-tree edge and every item. In that version only auto changes dispatch. Explicit brd and core keep their restart schedules. Earlier timings refer to the archived symmetric-only rule.

The combined method forwards seed (default 139) to CP-SAT. The direct field reports the first price-tree attempt as certified, time, open or not run. The overall status may still be optimal after a failed direct attempt if a later bound or enumeration closes the interval. A direct certificate is the only case that supplies a price tree. The package checks private capacities and all integer responses. The separate laptop proof programs replay supported study-format trees.

### Combining the core solver with weighted potential recognition

Version 0.1.0.dev3 adds an explicit method. Existing modes retain their behavior.

    result = ipgopt.solve(path, method="weighted-core", seconds=6, seed=17)
    assert result["selected"] in ("weighted-core", "core")
    checked = ipgopt.verify(path, result["profile"])
    assert checked["player_regrets"] == result["player_regrets"]

The same method is available as `ipgopt weighted-core FILE --seconds 6 --seed 17`. The selected field reports weighted-core on recognition or core on fallback. The budget includes detection and input. A zero regret profile establishes equilibrium. The method makes no claim about best welfare. A positive regret profile is an upper bound on minimum regret.
