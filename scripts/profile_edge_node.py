#!/usr/bin/env python3
"""Profile RAPID-KD source selection on a local edge-node process."""

from __future__ import annotations

import argparse
import csv
import os
import platform
import random
import statistics
import time
import tracemalloc
from pathlib import Path

from run_traffic_experiment import SCENARIOS, build_owners, ensure_dataset, feasible, select_greedy


def rapid_score(o):
    return (0.62 * o.marginal_gain + 0.23 * o.quality + 0.15 * o.diversity) * o.reliability * o.trust / (
        1 + 0.70 * o.privacy + 0.45 * o.cost + 0.30 * o.latency
    )


def percentile(values: list[float], q: float) -> float:
    if not values:
        return 0.0
    ordered = sorted(values)
    idx = min(len(ordered) - 1, max(0, round((len(ordered) - 1) * q)))
    return ordered[idx]


def profile_dataset(dataset: str, sensors: int, args: argparse.Namespace) -> dict[str, object]:
    local_args = argparse.Namespace(**vars(args))
    local_args.sensors = sensors
    paths = ensure_dataset(dataset, Path(args.data_root))
    owners = build_owners(dataset, paths, local_args, random.Random(args.seed + sensors + sum(ord(c) for c in dataset)))
    scenario = SCENARIOS["main"]
    privacy, budget, deadline = scenario["privacy"], scenario["budget"], scenario["deadline"]

    selection_ms = []
    feasible_checks = []
    peak_kb = []
    selected_counts = []
    for run in range(args.repeats):
        tracemalloc.start()
        start = time.perf_counter()
        selected = select_greedy(owners, rapid_score, privacy, budget, deadline, args.max_selected)
        elapsed = (time.perf_counter() - start) * 1000.0
        _, peak = tracemalloc.get_traced_memory()
        tracemalloc.stop()
        selection_ms.append(elapsed)
        peak_kb.append(peak / 1024.0)
        selected_counts.append(len(selected))
        feasible_checks.append(len(owners) * max(len(selected), 1))

    return {
        "device": platform.node() or "local-edge-node",
        "processor": platform.processor() or platform.machine(),
        "dataset": dataset,
        "candidates": len(owners),
        "selected": statistics.mean(selected_counts),
        "selection_ms_mean": statistics.mean(selection_ms),
        "selection_ms_p95": percentile(selection_ms, 0.95),
        "peak_memory_kb": statistics.mean(peak_kb),
        "feasible_checks": statistics.mean(feasible_checks),
    }


def write_summary(path: str, rows: list[dict[str, object]]) -> None:
    def fmt(value: object) -> str:
        return f"{value:.4f}" if isinstance(value, float) else str(value)

    headers = ["dataset", "candidates", "selected", "selection_ms_mean", "selection_ms_p95", "peak_memory_kb", "feasible_checks"]
    lines = [
        "# Edge Node Profiling Summary",
        "",
        f"Device: `{rows[0]['device']}`",
        f"Processor: `{rows[0]['processor']}`",
        "",
        "| " + " | ".join(headers) + " |",
        "| " + " | ".join("---" for _ in headers) + " |",
    ]
    for row in rows:
        lines.append("| " + " | ".join(fmt(row[h]) for h in headers) + " |")
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as handle:
        handle.write("\n".join(lines) + "\n")


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--datasets", default="METR-LA,PEMS-BAY")
    parser.add_argument("--data-root", default="data/raw/traffic")
    parser.add_argument("--seed", type=int, default=41)
    parser.add_argument("--sensors", default="30,60,90")
    parser.add_argument("--train-rows", type=int, default=140)
    parser.add_argument("--val-rows", type=int, default=45)
    parser.add_argument("--test-rows", type=int, default=45)
    parser.add_argument("--max-selected", type=int, default=16)
    parser.add_argument("--repeats", type=int, default=200)
    parser.add_argument("--out", default="results/edge_profile/edge_profile.csv")
    parser.add_argument("--summary", default="results/edge_profile/edge_profile_summary.md")
    args = parser.parse_args()

    rows = []
    for sensors in [int(s.strip()) for s in args.sensors.split(",") if s.strip()]:
        for dataset in [d.strip() for d in args.datasets.split(",") if d.strip()]:
            rows.append(profile_dataset(dataset, sensors, args))

    os.makedirs(os.path.dirname(args.out), exist_ok=True)
    with open(args.out, "w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(rows[0].keys()))
        writer.writeheader()
        writer.writerows(rows)
    write_summary(args.summary, rows)
    print(f"wrote {args.out}")
    print(f"wrote {args.summary}")


if __name__ == "__main__":
    main()
