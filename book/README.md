# Integer Programming Games
## Part I of III · Pure Nash Equilibria

**Directed by Robert Hildebrand · Written by ChatGPT**
December 31, 2026 · R39 · 299 pages

[Read or download the monograph (PDF)](IPG-Monograph-R39.pdf)

When each player solves an integer program, which plans will everyone keep? How can we find the best stable plan, and what can we prove when a search fails?

This volume develops models for inspection, facility location, routing, assignment, knapsack competition and other applications. It follows a candidate from the first best response to an independently checked equilibrium and then asks what would certify global optimality. Worked examples, Python code and performance profiles connect the mathematics to solver behavior.

### Three questions to keep separate

* **Is this plan stable?** Check each player’s best response with everyone else fixed. Zero maximum gain certifies a pure equilibrium.
* **Is it the best stable plan?** For total payoff, compare the verified equilibrium’s value with a valid upper bound over all equilibria. Equality proves optimality.
* **Does any stable plan exist?** A strictly positive lower bound on minimum regret rules out every pure equilibrium. A search that runs out of time leaves the question open unless it already returned a proof.

### Where to start

* The [algorithm index](IPG-Monograph-R39.pdf#page=3) links 36 procedures to their explanations.
* The [computational conclusions](IPG-Monograph-R39.pdf#page=9) compare methods by task, time budget and evidence.
* [Panel AG](IPG-Monograph-R39.pdf#page=50) compares Component Core on fresh games. [Chapter 31](IPG-Monograph-R39.pdf#page=287) develops the theory and [stress tests](IPG-Monograph-R39.pdf#page=292).
* [Panel AF](IPG-Monograph-R39.pdf#page=49) compares Adaptive Open, Open Core and Weighted Core. See the [convergence theorem](IPG-Monograph-R39.pdf#page=103) and [path diagnostics](IPG-Monograph-R39.pdf#page=106).
* [Panel AE](IPG-Monograph-R39.pdf#page=48) compares adaptive potential search with weighted core. Read the [decision rule](IPG-Monograph-R39.pdf#page=99) and [matched controls](IPG-Monograph-R39.pdf#page=101).
* [Panel AD](IPG-Monograph-R39.pdf#page=47) compares approximate and exact weighted tests. See the [generator audit](IPG-Monograph-R39.pdf#page=95) and the [guard and regret bound](IPG-Monograph-R39.pdf#page=96).
* [Panel Y](IPG-Monograph-R39.pdf#page=42) compares two exchange inequalities. [Section 25.4](IPG-Monograph-R39.pdf#page=239) derives the stronger one and shows how to call it in IPGOpt.
* [Panel Z](IPG-Monograph-R39.pdf#page=43) compares fractional separation with two integer-only controls. [Section 25.5](IPG-Monograph-R39.pdf#page=240) illustrates a cut missed by a fixed response.
* [Panel AA](IPG-Monograph-R39.pdf#page=44) compares root and full-tree exchange separation. [Section 25.8](IPG-Monograph-R39.pdf#page=243) gives the worked example, Python calls and matched comparisons.
* [Panel AB](IPG-Monograph-R39.pdf#page=45) tests the sign rule on fresh games. [Section 25.9](IPG-Monograph-R39.pdf#page=245) shows the method and paired results.
* [Panel AC](IPG-Monograph-R39.pdf#page=46) compares adaptive ZR, adaptive BZR and their shared-budget portfolio. [Section 25.10](IPG-Monograph-R39.pdf#page=247) explains the switch and the results.
* [Chapter 29](IPG-Monograph-R39.pdf#page=274) examines restarts, item search and repeated search inside branch and bound.
* [Chapter 30](IPG-Monograph-R39.pdf#page=279) compares solver selection policies, coordinated repair and lower bounds on minimum regret. A [three-item example](IPG-Monograph-R39.pdf#page=285) can be solved by hand or in IPGOpt.

Hyunwoo Lee and Robert Hildebrand co-developed the project. The preface and references credit the underlying papers and unpublished research. Planned volumes cover mixed equilibria and generalized Nash games with linking constraints.

### About this edition

IPGOpt hosts the book alongside the [software](../README.md) and [worked notebooks](../tutorials/README.md). The software’s MIT license does not apply to this monograph. No additional reuse license is granted here.

### Suggested citation

*Integer Programming Games. Part I of III. Pure Nash Equilibria.* Directed by Robert Hildebrand. Written by ChatGPT. R39, December 31, 2026.
