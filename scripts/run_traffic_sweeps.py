#!/usr/bin/env python3
"""Privacy-budget sweep of the DP traffic forecaster.

Runs ``run_traffic_experiment.py`` once per privacy budget with the
output-perturbed DP ridge release and writes the combined rows, each prefixed by
its epsilon and DP mode, to one CSV. Any further flags are passed through to
``run_traffic_experiment.py``.

Example:
    python3 scripts/run_traffic_sweeps.py --epsilons 0.5,1.0,2.0,4.0
"""

from __future__ import annotations

import argparse
import csv
import os
import subprocess
import sys
import tempfile


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--epsilons", default="0.5,1.0,2.0,4.0")
    parser.add_argument("--scenarios", default="main,privacy_strict")
    parser.add_argument("--dp-mode", choices=["output", "sufficient"], default="output")
    parser.add_argument("--out", default="results/traffic/traffic_dp_epsilon_sweep.csv")
    args, passthrough = parser.parse_known_args()

    runner = os.path.join(os.path.dirname(os.path.abspath(__file__)), "run_traffic_experiment.py")
    rows: list[dict] = []
    with tempfile.TemporaryDirectory() as tmp:
        for eps in args.epsilons.split(","):
            part = os.path.join(tmp, f"eps_{eps}.csv")
            subprocess.run(
                [sys.executable, runner, "--dp-traffic", "--dp-mode", args.dp_mode, "--dp-epsilon", eps,
                 "--scenarios", args.scenarios, "--out", part, *passthrough],
                check=True,
            )
            with open(part, newline="", encoding="utf-8") as handle:
                rows += [{"epsilon": eps, "dp_mode": args.dp_mode, **r} for r in csv.DictReader(handle)]

    os.makedirs(os.path.dirname(args.out) or ".", exist_ok=True)
    with open(args.out, "w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(rows[0].keys()))
        writer.writeheader()
        writer.writerows(rows)
    print(f"wrote {len(rows)} rows to {args.out}")


if __name__ == "__main__":
    main()
