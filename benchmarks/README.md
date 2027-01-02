# Reproduce the reported speedups

Run `python benchmarks/summarize.py` on the [per-game timing table](timings.csv). Each row identifies a panel, input and implementation. A blank time means the method did not reach the panel’s endpoint in budget. The script counts every input and takes the median ratio only on shared successes. These are the endpoint times used in the historical profiles. The table omits private solver traces and machine logs.

- External uses 48 knapsack inputs and a three-second cap. Public and SelectPublic use 72 public games and a one-second cap.
- Scip compares solver integrations on the pilot panel.
- ArcFirst and ArcProof measure discovery and proof separately on 150 games with 1,800 seconds each. ARC IDs are instance hashes.

## How fast is IPGOpt?

**Weighted core returned a verified pure equilibrium 22.47× faster than RRR-BRD at the median.** With three seconds per program on 48 knapsack games, weighted core succeeded on 43 games and RRR-BRD on 42. Weighted core finished first on all 42 they both solved. On a separate public collection, it won all 54 shared successes.

| Task | Methods in order | Solved | Shared | Median speedup |
| --- | --- | ---: | ---: | ---: |
| Find a pure equilibrium · 48 games, 3 s | Weighted core vs RRR-BRD | 43 vs 42 | 42 | **22.47×** |
| Same test | Weighted core vs adapted Zero Regrets | 43 vs 34 | 34 | **28.29×** |
| Same test | Weighted core vs our Cut-and-Play implementation | 43 vs 12 | 12 | **83.61×** |
| Find a pure equilibrium · 72 public games, 1 s | Weighted core vs RRR-BRD | 57 vs 54 | 54 | **22.95×** |
| Prove best welfare or absence · 72 public games, 1 s | BZR vs open-source ZERO | 39 vs 24 | 24 | **2.32×** |
| Same proof task | Lee BZR vs Lee ZR | 39 vs 35 | 32 | **1.09×** |
| Same proof task | Deletion (S) vs Lee BZR | 33 vs 39 | 16 | **2.79×** |
| Same proof task | Warm-started deletion vs Lee BZR | 33 vs 39 | 16 | **2.23×** |
| First equilibrium · 150 ARC games, 1,800 s | BZR vs ZR | 119 vs 114 | 114 | **12.35×** |

On the 72 public games, Lee’s BZR closed 39 cases and deletion closed 33. Deletion was faster at the median on the 16 games both closed. The `zr` entry uses Lee’s callback, while `zero` uses the ZERO project’s implementation. The summary script lists BZR first. For the two deletion rows above we compute the median in the reverse direction from individual times. With an even number of observations, the reciprocal of a median can differ from the median of the reciprocals.

For each game both methods solved, we divided the second method’s wall time by the first method’s wall time. The table reports the median of these ratios. The short tests include startup. Adapted Zero Regrets can keep working after finding an equilibrium, and only pure returns count for Cut-and-Play.

**Discovery and proof are different tasks.** On Virginia Tech’s ARC cluster, the hybrid of deletion and BZR proved optimality or nonexistence on 140 games to BZR’s 125, but took **2.09× as long** at the median on their 125 shared proofs.

[Explore the performance profiles](https://roberthildebrand.github.io/IPGOpt/#profiles) for all games, including timeouts, or [read the benchmark protocols](https://github.com/RobertHildebrand/IPGOpt/blob/main/book/IPG-Monograph-R39.pdf#page=9). These comparisons cover specific implementations and game families.

## Run new comparisons

Install the package first. From the standalone project root run

    python benchmarks/compare.py examples trial --seconds 1 --methods auto exact
    python benchmarks/compare.py examples discovery --objective equilibrium --methods brd weighted_core

For an optional selection comparison use the [public knapsack files](https://github.com/gdragotto/ZeroRegretsAlgorithm/tree/a1d45e96c672c92c5908860742793d8ab8a2d69f/instance_generators/instances_kp/generated). Give the script the path to the generated folder and a new output folder. With a Gurobi license and the Gurobi extra installed run

    python benchmarks/compare.py generated selection --methods deletion zr bzr auto --seconds 1

Each output directory contains a version and input manifest and a flushed row per completed call. Loading files is separate. The wall clock includes solving and the package's final checks. Search receives 85 percent of the common allowance. Calls may finish late. The script records overruns and excludes late results from both success columns. A second profile check runs outside the clock. Keep the machine idle and run one study at a time. Record hardware and optional solver versions with any published results.

For an external implementation, match the same files by SHA-256, use the same objective, thread count and clock boundary and export the same fields. Report a pure return only after checking the converted selected-index profile with game.verify(). A callback's internal discovery time is different from time to return. Keep no-equilibrium proofs distinct from proven best equilibria. The package's zr and bzr are local implementations. For a direct comparison use the original [ZERO](https://github.com/ds4dm/ZERO) and [Lee et al.](https://github.com/HyunwooLee0429/Best-response-dynamics-IPG) programs and identify the exact source revisions. No external implementation or result is bundled here.

## Compare against the original callbacks

Use a trusted local checkout of [Best-response-dynamics-IPG](https://github.com/HyunwooLee0429/Best-response-dynamics-IPG/tree/9f6d042354d07b282fa9ce44b0ca17b9636e0634) with its dependencies and a licensed Gurobi installation. The following runs original Lee ZR and BZR alongside local methods. It imports and executes the supplied checkout. Run in an isolated environment.

    python benchmarks/head_to_head.py generated ../Best-response-dynamics-IPG results --seconds 1

This second protocol uses fresh processes. It charges startup and model loading to one wall-clock budget with an 85% solver target, drops late answers, records the exact checkout revision and checks all returned equilibria outside the clock. Both implementations may also spend time on internal checks. The task is maximum welfare over pure equilibria. A solver's infeasibility status and a global optimum both count as closed. These are solver claims, with checks for contradictory conclusions. The harness does not replay an external solver's branch proof.

### Smoke test on three public files

Two players, 25 items, budget code 2. Each of the five methods received two wall seconds in a separate process on an Apple M4 Pro with Python 3.12.12 and Gurobi 14, one thread, seed 17. All 15 calls finished in time. The ten returned profiles had zero regret. The two commercial-solver implementations share Gurobi, so agreement alone is not an independent proof.

| Public input | Conclusion shared by auto, deletion, local BZR, Lee ZR and Lee BZR |
|---|---|
| 2-25-2-pot.txt | Best welfare 1,884 |
| 2-25-2-cij.txt | Best welfare 1,609 |
| 2-25-2-cij-n.txt | No pure equilibrium |

This verifies the adapter on a small sample. Use a larger preregistered test set before drawing conclusions about speed.
