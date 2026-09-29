#!/usr/bin/env python3
"""Summarize METR-LA/PEMS-BAY traffic owner experiments."""

from __future__ import annotations

import argparse
import csv
import os
from collections import defaultdict
from statistics import mean, stdev


METRICS = ["selected", "mae", "rmse", "utility", "adjusted_value", "privacy", "avg_reliability", "query_success", "avg_trust", "avg_latency", "runtime_ms"]


def table(headers: list[str], rows: list[list[object]]) -> str:
    def fmt(x: object) -> str:
        return f"{x:.4f}" if isinstance(x, float) else str(x)
    lines = ["| " + " | ".join(headers) + " |", "| " + " | ".join("---" for _ in headers) + " |"]
    lines.extend("| " + " | ".join(fmt(v) for v in row) + " |" for row in rows)
    return "\n".join(lines)


def ci95(values: list[float]) -> float:
    if len(values) < 2:
        return 0.0
    return 1.96 * stdev(values) / (len(values) ** 0.5)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--input", default="results/traffic/traffic_results.csv")
    parser.add_argument("--out", default="results/traffic/traffic_summary.md")
    args = parser.parse_args()
    with open(args.input, newline="", encoding="utf-8") as f:
        rows = list(csv.DictReader(f))
    groups: dict[tuple[str, str, str], list[dict[str, str]]] = defaultdict(list)
    for row in rows:
        groups[(row["dataset"], row["scenario"], row["method"])].append(row)
    agg = []
    for (dataset, scenario, method), subset in sorted(groups.items()):
        rec: dict[str, object] = {"dataset": dataset, "scenario": scenario, "method": method}
        for metric in METRICS:
            vals = [float(row.get(metric, 0.0)) for row in subset]
            rec[metric] = mean(vals)
            rec[f"{metric}_ci95"] = ci95(vals)
        agg.append(rec)
    main_rows = sorted([r for r in agg if r["scenario"] == "main"], key=lambda r: (r["dataset"], -float(r["adjusted_value"])))
    stress_rows = []
    for dataset in sorted({r["dataset"] for r in agg}):
        for scenario in sorted({r["scenario"] for r in agg if r["dataset"] == dataset}):
            subset = [r for r in agg if r["dataset"] == dataset and r["scenario"] == scenario]
            best = max(subset, key=lambda r: float(r["adjusted_value"]))
            rapid = [r for r in subset if r["method"] == "rapid_kd"][0]
            objective = [r for r in subset if r["method"] == "objective_greedy"]
            objective_adj = objective[0]["adjusted_value"] if objective else "n/a"
            stress_rows.append([dataset, scenario, best["method"], best["adjusted_value"], rapid["adjusted_value"], rapid["adjusted_value_ci95"], objective_adj, rapid["mae"], rapid["mae_ci95"], rapid["query_success"]])

    runtime_rows = [
        [r["dataset"], r["scenario"], r["method"], r["selected"], r["runtime_ms"], r["runtime_ms_ci95"]]
        for r in agg
        if r["method"] in {"rapid_kd", "objective_greedy", "lagrangian_knapsack"} and r["scenario"] in {"main", "observed_trace", "privacy_strict"}
    ]

    regime_rows = []
    for dataset in sorted({r["dataset"] for r in agg}):
        for scenario in ["main", "privacy_strict", "deadline_tight", "dropout_30", "observed_trace", "iot_network"]:
            subset = [r for r in agg if r["dataset"] == dataset and r["scenario"] == scenario]
            if not subset:
                continue
            best = max(subset, key=lambda r: float(r["adjusted_value"]))
            rapid = [r for r in subset if r["method"] == "rapid_kd"][0]
            rank = 1 + sum(float(r["adjusted_value"]) > float(rapid["adjusted_value"]) for r in subset)
            regime_rows.append([dataset, scenario, best["method"], rank, rapid["adjusted_value"], rapid["query_success"], rapid["privacy"]])

    network_rows = sorted(
        [r for r in agg if r["scenario"] == "iot_network"],
        key=lambda r: (r["dataset"], -float(r["adjusted_value"])),
    )

    # The IoT-network section appears only when the input contains that scenario.
    network_section = ""
    if network_rows:
        network_section = f"""## IoT Network Stress

The IoT network scenario combines bandwidth-limited transfer, device sleep-cycle unavailability, packet loss, and a tighter edge-server deadline.

{table(["dataset", "method", "adj", "adj_CI95", "MAE", "MAE_CI95", "success", "reliability", "latency", "runtime_ms"], [[r["dataset"], r["method"], r["adjusted_value"], r["adjusted_value_ci95"], r["mae"], r["mae_ci95"], r["query_success"], r["avg_reliability"], r.get("avg_latency", "n/a"), r["runtime_ms"]] for r in network_rows])}

"""

    content = f"""# Traffic Sensor Experiment Summary

Input: `{args.input}`

Each traffic sensor is simulated as one data owner. The forecasting task predicts one-step-ahead speed from the latest 12 speed windows.

## Main Scenario Baselines

{table(["dataset", "method", "adj", "adj_CI95", "MAE", "MAE_CI95", "RMSE", "success", "privacy"], [[r["dataset"], r["method"], r["adjusted_value"], r["adjusted_value_ci95"], r["mae"], r["mae_ci95"], r["rmse"], r["query_success"], r["privacy"]] for r in main_rows])}

## Stress Summary

{table(["dataset", "scenario", "best", "best_adj", "rapid_adj", "rapid_CI95", "objective_adj", "rapid_MAE", "MAE_CI95", "rapid_success"], stress_rows)}

## Regime Analysis

{table(["dataset", "scenario", "best", "rapid_rank", "rapid_adj", "rapid_success", "rapid_privacy"], regime_rows)}

{network_section}## Runtime

{table(["dataset", "scenario", "method", "selected", "runtime_ms", "runtime_CI95"], runtime_rows)}
"""
    os.makedirs(os.path.dirname(args.out), exist_ok=True)
    with open(args.out, "w", encoding="utf-8") as f:
        f.write(content)
    print(f"wrote {args.out}")


if __name__ == "__main__":
    main()
