# IPGOpt · experimental game and response API

The existing C++ interface and ipgopt.py remain available with their earlier defaults. Run make test to exercise installed adapters. Optional Python packages are highspy, pyscipopt, gurobipy and cplex. Commercial adapters require a suitable license. available() reports importable packages only. No solver distribution is bundled.

    from ipgmodels import RoutingGame, dynamics
    game = RoutingGame(2, 1, ((0,1,0,1), (0,1,0,1)))
    result = dynamics(game, ((0,), (0,)), backend="highs")
    print(result)
    assert result.equilibrium
    assert game.regret(result.profile, backend="highs") == 0

Each profile is a sequence of actions, one per player. Actions are tuples of zero-based item, arc or site indices. Models assume valid integer game data with independent private strategies. For additional examples see tests/test_models.py.

* KnapsackGame(capacity, weights, profit, effects) uses player-by-item arrays and effects[i][k][j] for overlapping choices.
* RoutingGame(players, sink, arcs) uses a topologically numbered DAG from 0 to sink. Each arc is (tail, head, intercept, slope). The solver maximizes negative delay.
* InspectionGame(owner, capacity, trips) uses a county per site, budgets per county, and (origin, destination, weight) with positive weight. Utility counts protected incoming trips.

A game supplies feasible, utility, model, decode and players. A response model is a binary maximization with <= and equality rows. Add a backend using register(name, fn), where fn(model, seconds) returns a binary vector in column order only on a proven optimum, and raises otherwise. Integrality, rows and utility are checked. The adapter trusts the external optimizer's optimality status. Set seconds per backend optimization, excluding model construction. A sweep limit without a stationary sweep is inconclusive. Dynamics seeks any equilibrium. Welfare bounds, branch-and-price and the research separator experiments are separate.

Native block scoring is opt-in with method="block" on ipgopt.solve. It computes a per-player table outside the union of at most seven items and enumerates those items exactly. Its validity requires changes confined to that union. The local method still recomputes from scratch. Compile with -DIPG_CHECK_BLOCK to cross-check each block score with the unmodified oracle. The API is an experimental in-tree module. No Timefold source or runtime is used.

The Python distribution also installs ipgmodels. AssignmentGame supports independent server choices. Third-party response adapters may return a sequence or a single-pass iterable. The checker consumes it once and tests all entries against the binary tolerance before decoding. A valid vector alone cannot certify the backend's optimality claim.
