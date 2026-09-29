#!/usr/bin/env python3
"""Summarize full UCI HAR robustness and ablation results."""

from __future__ import annotations

import argparse
import csv
import os
from collections import defaultdict
from statistics import mean


METRICS = [
    "selected",
    "accuracy",
    "macro_f1",
    "adjusted_value",
    "privacy",
    "cost",
    "avg_reliability",
    "query_success",
    "avg_trust",
    "avg_latency",
    "reward_jain",
    "reward_alignment",
]


def fmt(x: object) -> str:
    return f"{x:.4f}" if isinstance(x, float) else str(x)


def table(headers: list[str], rows: list[list[object]]) -> str:
    lines = ["| " + " | ".join(headers) + " |", "| " + " | ".join("---" for _ in headers) + " |"]
    lines.extend("| " + " | ".join(fmt(v) for v in row) + " |" for row in rows)
    return "\n".join(lines)


def aggregate(rows: list[dict[str, str]]) -> list[dict[str, object]]:
    groups: dict[tuple[str, str, str], list[dict[str, str]]] = defaultdict(list)
    for row in rows:
        groups[(row["scenario"], row["method"], row["category"])].append(row)
    out = []
    for (scenario, method, category), subset in sorted(groups.items()):
        record: dict[str, object] = {"scenario": scenario, "method": method, "category": category}
        for metric in METRICS:
            record[metric] = mean(float(row[metric]) for row in subset)
        out.append(record)
    return out


def write_summary(input_path: str, owner_path: str, out_path: str) -> None:
    with open(input_path, newline="", encoding="utf-8") as handle:
        rows = list(csv.DictReader(handle))
    with open(owner_path, newline="", encoding="utf-8") as handle:
        owners = list(csv.DictReader(handle))
    agg = aggregate(rows)

    main = sorted([r for r in agg if r["scenario"] == "main"], key=lambda r: float(r["adjusted_value"]), reverse=True)
    ablations = sorted([r for r in main if r["category"] in {"full", "ablation"}], key=lambda r: float(r["adjusted_value"]), reverse=True)
    baselines = sorted([r for r in main if r["category"] in {"full", "baseline"}], key=lambda r: float(r["adjusted_value"]), reverse=True)

    scenario_rows = []
    for scenario in sorted({r["scenario"] for r in agg}):
        subset = [r for r in agg if r["scenario"] == scenario]
        best = max(subset, key=lambda r: float(r["adjusted_value"]))
        rapid = [r for r in subset if r["method"] == "rapid_kd"][0]
        utility = [r for r in subset if r["method"] == "utility_only"][0]
        reliability = [r for r in subset if r["method"] == "reliability_only"][0]
        privacy = [r for r in subset if r["method"] == "privacy_only"][0]
        scenario_rows.append(
            [
                scenario,
                best["method"],
                best["adjusted_value"],
                rapid["adjusted_value"],
                rapid["macro_f1"],
                rapid["query_success"],
                utility["macro_f1"],
                reliability["query_success"],
                privacy["privacy"],
            ]
        )

    owner_rows = []
    for owner in owners:
        owner_rows.append(
            [
                owner["subject"],
                float(owner["samples"]),
                float(owner["local_quality"]),
                float(owner["marginal_gain"]),
                float(owner["privacy_cost"]),
                float(owner["reliability"]),
                float(owner["trust"]),
            ]
        )
    owner_rows = sorted(owner_rows, key=lambda row: row[3], reverse=True)[:8]

    content = f"""# UCI HAR Robustness and Ablation Summary

Input: `{input_path}`

Owner profile file: `{owner_path}`

Each UCI HAR training subject is simulated as one private edge data owner. For every owner, the pipeline estimates local quality, marginal validation gain, privacy cost, reliability trace, and trust score.

## Top Owner Profiles by Marginal Gain

{table(["subject", "samples", "quality", "marginal_gain", "privacy_cost", "reliability", "trust"], owner_rows)}

## Main Scenario: Ablations

{table(
    ["method", "adjusted", "macro_f1", "success", "privacy", "trust", "reward_align"],
    [[r["method"], r["adjusted_value"], r["macro_f1"], r["query_success"], r["privacy"], r["avg_trust"], r["reward_alignment"]] for r in ablations],
)}

## Main Scenario: Baselines

{table(
    ["method", "adjusted", "accuracy", "macro_f1", "success", "privacy", "reward_align"],
    [[r["method"], r["adjusted_value"], r["accuracy"], r["macro_f1"], r["query_success"], r["privacy"], r["reward_alignment"]] for r in baselines],
)}

## Stress Tests

{table(
    ["scenario", "best_method", "best_adjusted", "rapid_adjusted", "rapid_f1", "rapid_success", "utility_f1", "reliability_success", "privacy_used"],
    scenario_rows,
)}

## Interpretation

The expanded evaluation includes the requested baselines, ablations, and stress tests. RAPID-KD should be interpreted as a balanced valuation policy: it is expected to trade a small amount of raw predictive performance for better combined reliability, trust, privacy, and reward-aware value. The ablation table shows which components are active in a given data regime. The stress table shows whether reliability, privacy, deadline, stale-data, poisoning, and budget constraints change the best policy.
"""
    os.makedirs(os.path.dirname(out_path), exist_ok=True)
    with open(out_path, "w", encoding="utf-8") as handle:
        handle.write(content)
    print(f"wrote {out_path}")


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--input", default="results/uci_har/uci_har_robustness_results.csv")
    parser.add_argument("--owners", default="results/uci_har/uci_har_owner_profiles.csv")
    parser.add_argument("--out", default="results/uci_har/uci_har_robustness_summary.md")
    args = parser.parse_args()
    write_summary(args.input, args.owners, args.out)


if __name__ == "__main__":
    main()

