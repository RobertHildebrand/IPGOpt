"""Compare installed methods with a separate clock for every game and method."""

import argparse
import csv
import hashlib
import json
import platform
import random
import time
from pathlib import Path
from importlib.metadata import version
import ipgopt as ipg


def load(path):
    (n, m), cap, *data = [
        list(map(int, s.split())) for s in path.read_text().splitlines() if s.strip()
    ]
    if len(data) != m or any(
        len(r) != 1 + n * (n + 1) or r[0] != j for j, r in enumerate(data)
    ):
        raise ValueError(f"Invalid knapsack file {path}")
    effects = tuple(
        tuple(
            tuple(
                0 if i == h else r[1 + 2 * n + i * (n - 1) + h - int(h > i)]
                for r in data
            )
            for h in range(n)
        )
        for i in range(n)
    )
    return ipg.KnapsackGame(
        tuple(cap),
        tuple(tuple(r[2 + 2 * i] for r in data) for i in range(n)),
        tuple(tuple(r[1 + 2 * i] for r in data) for i in range(n)),
        effects,
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path)
    parser.add_argument("out", type=Path)
    parser.add_argument("--methods", nargs="+", default=["auto", "exact"])
    parser.add_argument("--objective", default="max_welfare")
    parser.add_argument("--seconds", type=float, default=1.0)
    parser.add_argument("--seed", type=int, default=17)
    a = parser.parse_args()
    files = sorted(p for p in a.folder.iterdir() if p.suffix in (".ipg", ".txt"))
    if not files or a.seconds <= 0:
        parser.error("Use a nonempty input folder and positive seconds")
    games = [(p, load(p)) for p in files]
    random.Random(a.seed).shuffle(games)
    a.out.mkdir(parents=True, exist_ok=False)
    meta = dict(
        platform=platform.platform(),
        python=platform.python_version(),
        ipgopt=version("ipgopt"),
        methods=a.methods,
        objective=a.objective,
        seconds=a.seconds,
        seed=a.seed,
        files={p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in files},
    )
    (a.out / "manifest.json").write_text(json.dumps(meta, indent=2))
    with (a.out / "results.csv").open("x", newline="") as f:
        writer = csv.writer(f)
        writer.writerow(
            [
                "game",
                "method",
                "used",
                "status",
                "profile",
                "payoffs",
                "regret",
                "welfare",
                "bound",
                "seconds",
                "overrun",
                "pure_in_time",
                "certified_in_time",
            ]
        )
        for i, (p, g) in enumerate(games):
            k = i % len(a.methods)
            for m in a.methods[k:] + a.methods[:k]:
                t = time.monotonic()
                r = g.solve(
                    method=m,
                    objective=a.objective,
                    seed=a.seed,
                    seconds=0.85 * a.seconds,
                )
                elapsed = time.monotonic() - t
                if r.profile is not None:
                    r.verify()
                writer.writerow(
                    [
                        p.name,
                        m,
                        r.method,
                        r.status,
                        r.profile,
                        r.payoffs,
                        r.regret,
                        r.welfare,
                        r.best_bound,
                        elapsed,
                        max(0, elapsed - a.seconds),
                        int(r.is_equilibrium and elapsed <= a.seconds),
                        int(r.is_certified and elapsed <= a.seconds),
                    ]
                )
                f.flush()


if __name__ == "__main__":
    main()
