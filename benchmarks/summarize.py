"""Recompute the historical profile counts and median paired speedups."""
import csv
from pathlib import Path
from statistics import median

panels = {}
with Path(__file__).with_name("timings.csv").open(newline="") as fp:
    for row in csv.DictReader(fp):
        runs = panels.setdefault(row["panel"], {}).setdefault(row["method"], {})
        if row["game"] in runs:
            raise ValueError("Duplicate result")
        runs[row["game"]] = float(row["successful_seconds"] or 0)
print("panel method comparator solved comparator_solved matched median_speedup")
for panel, methods in panels.items():
    name = dict(External="weighted-core", Public="weighted-core", SelectPublic="bzr",
                Scip="gurobi", ArcFirst="bzr", ArcProof="hybrid")[panel]
    a = methods[name]
    for other, b in methods.items():
        if name == other:
            continue
        if a.keys() != b.keys():
            raise ValueError("Unmatched inputs")
        ratios = [b[g] / a[g] for g in a if a[g] and b[g]]
        print(panel, name, other, sum(map(bool, a.values())), sum(map(bool, b.values())),
              len(ratios), round(median(ratios), 2))
