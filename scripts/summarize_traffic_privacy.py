#!/usr/bin/env python3
"""Summarize DP traffic forecasting privacy-utility sweeps."""

from __future__ import annotations

import argparse
import csv
import os
from collections import defaultdict
from statistics import mean, stdev


METRICS = ["mae", "rmse", "utility", "adjusted_value", "privacy", "query_success", "runtime_ms"]


def fmt(x: object) -> str:
    return f"{x:.4f}" if isinstance(x, float) else str(x)


def table(headers: list[str], rows: list[list[object]]) -> str:
    lines = ["| " + " | ".join(headers) + " |", "| " + " | ".join("---" for _ in headers) + " |"]
    lines.extend("| " + " | ".join(fmt(v) for v in row) + " |" for row in rows)
    return "\n".join(lines)


def ci95(values: list[float]) -> float:
    if len(values) < 2:
        return 0.0
    return 1.96 * stdev(values) / (len(values) ** 0.5)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--input", default="results/traffic/traffic_dp_epsilon_sweep.csv")
    parser.add_argument("--out", default="results/traffic/traffic_dp_epsilon_summary.md")
    args = parser.parse_args()

    with open(args.input, newline="", encoding="utf-8") as handle:
        rows = list(csv.DictReader(handle))

    groups: dict[tuple[str, str, str, str, str], list[dict[str, str]]] = defaultdict(list)
    for row in rows:
        groups[(row["dataset"], row["scenario"], row["epsilon"], row["dp_mode"], row["method"])].append(row)

    agg = []
    for key, subset in sorted(groups.items()):
        dataset, scenario, epsilon, dp_mode, method = key
        rec: dict[str, object] = {
            "dataset": dataset,
            "scenario": scenario,
            "epsilon": epsilon,
            "dp_mode": dp_mode,
            "method": method,
            "runs": len(subset),
        }
        for metric in METRICS:
            vals = [float(row.get(metric, 0.0)) for row in subset]
            rec[metric] = mean(vals)
            rec[f"{metric}_ci95"] = ci95(vals)
        agg.append(rec)

    rapid_rows = [
        [
            r["dataset"],
            r["scenario"],
            r["epsilon"],
            r["dp_mode"],
            r["mae"],
            r["mae_ci95"],
            r["adjusted_value"],
            r["adjusted_value_ci95"],
            r["query_success"],
            r["runtime_ms"],
        ]
        for r in agg
        if r["method"] == "rapid_kd"
    ]

    best_rows = []
    for dataset in sorted({r["dataset"] for r in agg}):
        for scenario in sorted({r["scenario"] for r in agg if r["dataset"] == dataset}):
            for epsilon in sorted({r["epsilon"] for r in agg if r["dataset"] == dataset and r["scenario"] == scenario}, key=float):
                subset = [r for r in agg if r["dataset"] == dataset and r["scenario"] == scenario and r["epsilon"] == epsilon]
                best = max(subset, key=lambda r: float(r["adjusted_value"]))
                rapid = [r for r in subset if r["method"] == "rapid_kd"][0]
                best_rows.append([dataset, scenario, epsilon, best["method"], best["adjusted_value"], rapid["adjusted_value"], rapid["mae"]])

    content = f"""# DP Traffic Privacy-Utility Summary

Input: `{args.input}`

## RAPID-KD Across Privacy Budgets

{table(["dataset", "scenario", "epsilon", "mode", "MAE", "MAE_CI95", "adjusted", "adj_CI95", "success", "runtime_ms"], rapid_rows)}

## Best Policy by Epsilon

{table(["dataset", "scenario", "epsilon", "best", "best_adj", "rapid_adj", "rapid_MAE"], best_rows)}
"""
    os.makedirs(os.path.dirname(args.out), exist_ok=True)
    with open(args.out, "w", encoding="utf-8") as handle:
        handle.write(content)
    print(f"wrote {args.out}")


if __name__ == "__main__":
    main()
