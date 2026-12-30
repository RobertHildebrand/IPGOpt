"""Fresh-process benchmark against Lee et al.'s public knapsack callbacks.

Usage from a standalone checkout is in benchmarks/README.md.
"""

import argparse
import csv
import hashlib
import json
import os
import platform
import random
import subprocess
import sys
import tempfile
import time
from importlib.metadata import version
from pathlib import Path


def solve_reference(path, method, repo, seed, seconds):
    sys.path.insert(0, str(repo.resolve()))
    import kpg
    import gurobipy as gp

    if not Path(kpg.__file__).resolve().is_relative_to(repo.resolve()):
        raise RuntimeError("Unexpected kpg installation")
    random.seed(seed)
    for key, value in [
        ("OutputFlag", 0),
        ("Threads", 1),
        ("Seed", seed),
        ("MIPGap", 0),
        ("MIPGapAbs", 0),
    ]:
        gp.setParam(key, value)
    family = next(
        (
            v
            for suffix, v in [("-pot", "A"), ("-cij", "B"), ("-cij-n", "C")]
            if path.stem.endswith(suffix)
        ),
        None,
    )
    if not family:
        raise ValueError("Use the public knapsack filenames")
    game = kpg.load_kpg_instance(str(path), family)
    with tempfile.TemporaryDirectory() as folder:
        z = kpg.zr(
            game,
            seconds,
            family,
            "Separation" if method == "lee-zr" else "BRD_Separation",
            threads=1,
            log_dir=folder,
            log_tag="trial",
        )
        status = {2: "optimal", 3: "no_equilibrium", 9: "limit"}.get(z.model.Status)
        if status is None:
            raise RuntimeError("Check reference status")
        x = (
            z.best_profile
            if z.model.SolCount
            else (z.pne_sets[0] if z.pne_sets else None)
        )
        return status, [sorted(x[i]) for i in game.players] if x is not None else None


def worker(args):
    path, method, repo, seed, seconds, output = args
    path = Path(path)
    if method.startswith("lee-"):
        status, x = solve_reference(path, method, Path(repo), int(seed), float(seconds))
    else:
        from compare import load

        result = load(path).solve(
            method=method,
            objective="max_welfare",
            seconds=float(seconds),
            seed=int(seed),
        )
        status, x = result.status, result.profile
    Path(output).write_text(json.dumps([status, x]))


def main():
    from compare import load

    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("folder", type=Path)
    p.add_argument("repo", type=Path)
    p.add_argument("out", type=Path)
    p.add_argument("--seconds", type=float, default=1)
    p.add_argument("--seed", type=int, default=17)
    p.add_argument(
        "--methods", nargs="+", default=["auto", "bzr", "deletion", "lee-zr", "lee-bzr"]
    )
    a = p.parse_args()
    files = sorted(a.folder.glob("*.txt"))
    if not files or a.seconds <= 0:
        p.error("No .txt games or invalid budget")
    rev = subprocess.check_output(
        ["git", "-C", a.repo, "rev-parse", "HEAD"], text=True
    ).strip()
    if subprocess.check_output(
        ["git", "-C", a.repo, "status", "--porcelain", "--", "kpg"]
    ):
        raise RuntimeError("Use an unmodified kpg checkout")
    meta = dict(
        lee=rev,
        ipgopt=version("ipgopt"),
        gurobi=version("gurobipy"),
        seed=a.seed,
        platform=platform.platform(),
        python=platform.python_version(),
        seconds=a.seconds,
        methods=a.methods,
        threads=1,
        files={p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in files},
    )
    random.Random(a.seed).shuffle(files)
    a.out.mkdir(parents=True, exist_ok=False)
    (a.out / "manifest.json").write_text(json.dumps(meta, indent=2))
    env = dict(
        os.environ,
        OMP_NUM_THREADS="1",
        OPENBLAS_NUM_THREADS="1",
        PYTHONHASHSEED=str(a.seed),
    )
    with (a.out / "results.csv").open("x", newline="") as f:
        w = csv.writer(f)
        w.writerow(
            [
                "game",
                "method",
                "status",
                "seconds",
                "overrun",
                "profile",
                "regret",
                "welfare",
                "closed",
            ]
        )
        for i, path in enumerate(files):
            k = i % len(a.methods)
            game = load(path)
            proof = set()
            incumbents = []
            for m in a.methods[k:] + a.methods[:k]:
                with tempfile.TemporaryDirectory() as td:
                    output = Path(td) / "answer"
                    cmd = [
                        sys.executable,
                        __file__,
                        "--worker",
                        path,
                        m,
                        a.repo,
                        str(a.seed),
                        str(0.85 * a.seconds),
                        output,
                    ]
                    t = time.monotonic()
                    try:
                        z = subprocess.run(
                            cmd, capture_output=True, env=env, timeout=a.seconds
                        )
                        elapsed = time.monotonic() - t
                        if (
                            z.returncode
                            or b"Traceback" in z.stderr
                            or b"Exception ignored" in z.stderr
                        ):
                            raise RuntimeError(
                                f"Check installation, license and inputs for {m} on {path.name}"
                            )
                        status, x = json.loads(output.read_text())
                    except subprocess.TimeoutExpired:
                        elapsed = time.monotonic() - t
                    if elapsed > a.seconds:
                        status, x = "timeout", None
                    v = game.verify(x) if x is not None else None
                    if (
                        (v and v.regret)
                        or (status == "optimal" and not v)
                        or (status == "no_equilibrium" and v)
                    ):
                        raise RuntimeError("Invalid return")
                    closed = status in ("optimal", "no_equilibrium")
                    if v:
                        incumbents.append(v.welfare)
                    if closed:
                        proof.add(v.welfare if v else None)
                    w.writerow(
                        [
                            path.name,
                            m,
                            status,
                            elapsed,
                            max(0, elapsed - a.seconds),
                            x,
                            v.regret if v else None,
                            v.welfare if v else None,
                            int(closed),
                        ]
                    )
                    f.flush()
            if len(proof) > 1 or (
                proof
                and incumbents
                and (None in proof or max(incumbents) > next(iter(proof)))
            ):
                raise RuntimeError(f"Conflicting conclusions on {path.name}")


if __name__ == "__main__":
    if sys.argv[1:2] == ["--worker"]:
        worker(sys.argv[2:])
    else:
        main()
