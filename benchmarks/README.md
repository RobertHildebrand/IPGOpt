# Compare like with like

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
