#!/usr/bin/env python3
"""Binding-regime Pareto analysis for traffic-owner selection.

The script reuses the traffic owner construction from run_traffic_experiment.py
and evaluates source-selection policies across joint privacy, deadline,
reliability, and budget regimes. It reports task-level, non-scalarized
statistics: Pareto-front membership over forecast quality and query success,
plus a balanced hypervolume-style score.
"""

from __future__ import annotations

import argparse
import csv
import math
import os
import random
from collections import defaultdict
from pathlib import Path

import numpy as np

from run_traffic_experiment import SensorOwner, build_owners, ensure_dataset, evaluate, feasible, select_greedy


def privet_density(o: SensorOwner) -> float:
    private_value = (0.62 * o.marginal_gain + 0.23 * o.quality + 0.15 * o.diversity) * o.reliability * o.trust
    private_value -= 0.010 * o.privacy + 0.006 * o.cost + 0.004 * o.latency
    return private_value / (1 + 0.70 * o.privacy + 0.45 * o.cost + 0.30 * o.latency)


METHODS = {
    "PRIVET": privet_density,
    "Objective": lambda o: (0.62 * o.marginal_gain + 0.23 * o.quality + 0.15 * o.diversity) * o.reliability * o.trust - 0.010 * o.privacy - 0.006 * o.cost - 0.004 * o.latency,
    "Lagrangian": lambda o: o.marginal_gain * o.reliability * o.trust - 0.035 * o.privacy - 0.020 * o.cost - 0.015 * o.latency,
    "Utility": lambda o: o.marginal_gain,
    "Reliability": lambda o: o.reliability,
    "Trust-util.": lambda o: o.marginal_gain * o.trust,
}


def parse_floats(raw: str) -> list[float]:
    return [float(x.strip()) for x in raw.split(",") if x.strip()]


def perturb_owners(base: list[SensorOwner], rel_mult: float, deadline: float, budget: float, run: int, seed: int) -> list[SensorOwner]:
    rng = random.Random(seed * 100_003 + run * 997 + int(rel_mult * 1000) + int(deadline * 1000) + int(budget * 100))
    owners = []
    for o in base:
        sleep = rng.uniform(0.00, 0.10) * (1.20 - min(o.reliability, 0.99))
        packet = rng.uniform(0.00, 0.08) * (1.10 + o.latency)
        deadline_pressure = 1.0 / (1.0 + math.exp(7.0 * (o.latency - deadline)))
        rel = max(0.01, min(0.99, o.reliability * rel_mult * (1.0 - sleep) * (1.0 - packet) * (0.65 + 0.35 * deadline_pressure)))
        cost = o.cost * (0.90 + 0.18 * rng.random()) + 0.04 * max(0.0, 18.0 - budget)
        latency = min(0.99, o.latency * (0.92 + 0.16 * rng.random()))
        trust = min(0.99, o.trust * (0.96 + 0.06 * rng.random()))
        owners.append(SensorOwner(o.sensor, o.train_x, o.train_y, o.val_x, o.val_y, o.test_x, o.test_y, o.quality, o.marginal_gain, o.diversity, o.privacy, cost, latency, rel, trust))
    return owners


def normalize_independent_metrics(rows: list[dict[str, object]]) -> None:
    by_dataset: dict[str, dict[str, list[float]]] = defaultdict(lambda: defaultdict(list))
    for row in rows:
        dataset = str(row["dataset"])
        by_dataset[dataset]["mae"].append(float(row["mae"]))
        by_dataset[dataset]["privacy"].append(float(row["privacy"]))
        by_dataset[dataset]["latency"].append(float(row["avg_latency"]))
    bounds = {}
    for dataset, metric_values in by_dataset.items():
        bounds[dataset] = {}
        for metric, vals in metric_values.items():
            lo, hi = min(vals), max(vals)
            bounds[dataset][metric] = (lo, hi if hi > lo else lo + 1.0)
    for row in rows:
        dataset = str(row["dataset"])
        lo, hi = bounds[dataset]["mae"]
        quality = (hi - float(row["mae"])) / (hi - lo)
        lo, hi = bounds[dataset]["privacy"]
        privacy_eff = (hi - float(row["privacy"])) / (hi - lo)
        lo, hi = bounds[dataset]["latency"]
        latency_eff = (hi - float(row["avg_latency"])) / (hi - lo)
        row["forecast_quality"] = max(0.0, min(1.0, quality))
        row["privacy_efficiency"] = max(0.0, min(1.0, privacy_eff))
        row["latency_efficiency"] = max(0.0, min(1.0, latency_eff))
        row["balanced_area"] = (
            float(row["query_success"])
            * float(row["forecast_quality"])
            * float(row["privacy_efficiency"])
            * float(row["latency_efficiency"])
        ) ** 0.25


PARETO_TOL = 1e-12


def mark_pareto(rows: list[dict[str, object]]) -> None:
    groups: dict[tuple[object, ...], list[dict[str, object]]] = defaultdict(list)
    for row in rows:
        key = (row["dataset"], row["run"], row["privacy_budget"], row["deadline"], row["rel_mult"], row["budget"])
        groups[key].append(row)
    for subset in groups.values():
        for row in subset:
            row["pareto"] = 1
            metrics = (
                float(row["forecast_quality"]),
                float(row["query_success"]),
                float(row["privacy_efficiency"]),
                float(row["latency_efficiency"]),
            )
            for other in subset:
                other_metrics = (
                    float(other["forecast_quality"]),
                    float(other["query_success"]),
                    float(other["privacy_efficiency"]),
                    float(other["latency_efficiency"]),
                )
                # Policies that select the same owners tie in every metric up to floating-point
                # noise; a tolerance keeps such ties from deciding dominance.
                if all(o >= m - PARETO_TOL for o, m in zip(other_metrics, metrics)) and any(
                    o > m + PARETO_TOL for o, m in zip(other_metrics, metrics)
                ):
                    row["pareto"] = 0
                    break
        best_area = max(float(row["balanced_area"]) for row in subset)
        for row in subset:
            row["area_gap"] = best_area - float(row["balanced_area"])


def aggregate(rows: list[dict[str, object]]) -> list[dict[str, object]]:
    groups: dict[tuple[str, str], list[dict[str, object]]] = defaultdict(list)
    for row in rows:
        groups[(str(row["dataset"]), str(row["method"]))].append(row)
    out = []
    for (dataset, method), vals in sorted(groups.items()):
        out.append(
            {
                "dataset": dataset,
                "method": method,
                "pareto_rate": np.mean([float(v["pareto"]) for v in vals]),
                "balanced_area": np.mean([float(v["balanced_area"]) for v in vals]),
                "area_gap": np.mean([float(v["area_gap"]) for v in vals]),
                "success": np.mean([float(v["query_success"]) for v in vals]),
                "forecast_quality": np.mean([float(v["forecast_quality"]) for v in vals]),
                "privacy_efficiency": np.mean([float(v["privacy_efficiency"]) for v in vals]),
                "latency_efficiency": np.mean([float(v["latency_efficiency"]) for v in vals]),
                "mae": np.mean([float(v["mae"]) for v in vals]),
                "adjusted_value": np.mean([float(v["adjusted_value"]) for v in vals]),
                "n": len(vals),
            }
        )
    return out


def heatmap(rows: list[dict[str, object]]) -> list[dict[str, object]]:
    groups: dict[tuple[str, float, float], list[dict[str, object]]] = defaultdict(list)
    for row in rows:
        groups[(str(row["dataset"]), float(row["privacy_budget"]), float(row["deadline"]))].append(row)
    out = []
    for (dataset, privacy, deadline), vals in sorted(groups.items()):
        by_method: dict[str, list[float]] = defaultdict(list)
        for row in vals:
            by_method[str(row["method"])].append(float(row["balanced_area"]))
        method_means = {m: float(np.mean(v)) for m, v in by_method.items()}
        best_method = max(method_means, key=method_means.get)
        privet = method_means.get("PRIVET", 0.0)
        best_other = max((v for m, v in method_means.items() if m != "PRIVET"), default=0.0)
        out.append(
            {
                "dataset": dataset,
                "privacy_budget": privacy,
                "deadline": deadline,
                "best_method": best_method,
                "privet_area": privet,
                "best_other_area": best_other,
                "privet_margin": privet - best_other,
                "privet_rank": 1 + sum(v > privet for v in method_means.values()),
            }
        )
    return out


def write_csv(path: str, rows: list[dict[str, object]]) -> None:
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)


def fmt(value: object) -> str:
    return f"{value:.4f}" if isinstance(value, float) else str(value)


def md_table(headers: list[str], rows: list[list[object]]) -> str:
    lines = ["| " + " | ".join(headers) + " |", "| " + " | ".join("---" for _ in headers) + " |"]
    for row in rows:
        lines.append("| " + " | ".join(fmt(x) for x in row) + " |")
    return "\n".join(lines)


def write_summary(path: str, agg_rows: list[dict[str, object]], heat_rows: list[dict[str, object]]) -> None:
    ranked = sorted(agg_rows, key=lambda r: (str(r["dataset"]), -float(r["pareto_rate"]), -float(r["balanced_area"])))
    heat_priv = [r for r in heat_rows if r["best_method"] == "PRIVET"]
    lines = [
        "# Binding-Regime Pareto Analysis",
        "",
        "This experiment sweeps privacy budget, edge deadline, reliability multiplier, and payment budget jointly. Metrics are independent of the scalarized adjusted-value objective: Pareto rate is computed over query success, normalized inverse MAE, privacy efficiency, and latency efficiency. The balanced area is their geometric mean.",
        "",
        "## Method Summary",
        "",
        md_table(
            ["dataset", "method", "pareto_rate", "area", "gap", "success", "quality", "priv_eff", "lat_eff", "n"],
            [[r["dataset"], r["method"], r["pareto_rate"], r["balanced_area"], r["area_gap"], r["success"], r["forecast_quality"], r["privacy_efficiency"], r["latency_efficiency"], r["n"]] for r in ranked],
        ),
        "",
        "## PRIVET-Win Heatmap Cells",
        "",
        md_table(
            ["dataset", "privacy", "deadline", "privet_area", "best_other", "margin"],
            [[r["dataset"], r["privacy_budget"], r["deadline"], r["privet_area"], r["best_other_area"], r["privet_margin"]] for r in heat_priv],
        ),
    ]
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as handle:
        handle.write("\n".join(lines) + "\n")


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--datasets", default="METR-LA,PEMS-BAY")
    parser.add_argument("--data-root", default="data/raw/traffic")
    parser.add_argument("--runs", type=int, default=3)
    parser.add_argument("--seed", type=int, default=41)
    parser.add_argument("--sensors", type=int, default=60)
    parser.add_argument("--train-rows", type=int, default=140)
    parser.add_argument("--val-rows", type=int, default=45)
    parser.add_argument("--test-rows", type=int, default=45)
    parser.add_argument("--max-selected", type=int, default=16)
    parser.add_argument("--privacy-budgets", default="10.5,14.0,18.0")
    parser.add_argument("--deadlines", default="0.50,0.62,0.75")
    parser.add_argument("--rel-mults", default="0.70,0.85,1.00")
    parser.add_argument("--budgets", default="12.0,15.0,18.0")
    parser.add_argument("--dp-traffic", action="store_true")
    parser.add_argument("--dp-mode", choices=["output", "sufficient"], default="output")
    parser.add_argument("--dp-epsilon", type=float, default=2.0)
    parser.add_argument("--dp-delta", type=float, default=1e-5)
    parser.add_argument("--dp-clip", type=float, default=3.0)
    parser.add_argument("--dp-y-clip", type=float, default=3.0)
    parser.add_argument("--dp-ridge-lambda", type=float, default=1.0)
    parser.add_argument("--out", default="results/traffic/binding_regime_sweep.csv")
    parser.add_argument("--summary", default="results/traffic/binding_regime_summary.md")
    parser.add_argument("--heatmap", default="results/traffic/binding_regime_heatmap.csv")
    args = parser.parse_args()

    rows: list[dict[str, object]] = []
    for dataset in [x.strip() for x in args.datasets.split(",") if x.strip()]:
        paths = ensure_dataset(dataset, Path(args.data_root))
        base = build_owners(dataset, paths, args, random.Random(args.seed + sum(ord(c) for c in dataset)))
        for run in range(args.runs):
            for privacy in parse_floats(args.privacy_budgets):
                for deadline in parse_floats(args.deadlines):
                    for rel_mult in parse_floats(args.rel_mults):
                        for budget in parse_floats(args.budgets):
                            owners = perturb_owners(base, rel_mult, deadline, budget, run, args.seed + sum(ord(c) for c in dataset))
                            for method, scorer in METHODS.items():
                                selected = select_greedy(owners, scorer, privacy, budget, deadline, args.max_selected)
                                result = evaluate(dataset, "binding_sweep", run, method, selected, owners, args)
                                rec = result.__dict__.copy()
                                rec.update({"method": method, "privacy_budget": privacy, "deadline": deadline, "rel_mult": rel_mult, "budget": budget})
                                rows.append(rec)
                            shuffled = owners[:]
                            random.Random(args.seed + run).shuffle(shuffled)
                            random_selected: list[SensorOwner] = []
                            for owner in shuffled:
                                if len(random_selected) >= args.max_selected:
                                    break
                                if feasible(random_selected, owner, privacy, budget, deadline):
                                    random_selected.append(owner)
                            result = evaluate(dataset, "binding_sweep", run, "Random", random_selected, owners, args)
                            rec = result.__dict__.copy()
                            rec.update({"method": "Random", "privacy_budget": privacy, "deadline": deadline, "rel_mult": rel_mult, "budget": budget})
                            rows.append(rec)

    normalize_independent_metrics(rows)
    mark_pareto(rows)
    write_csv(args.out, rows)
    agg_rows = aggregate(rows)
    heat_rows = heatmap(rows)
    write_csv(args.heatmap, heat_rows)
    write_summary(args.summary, agg_rows, heat_rows)
    print(f"wrote {args.out}")
    print(f"wrote {args.heatmap}")
    print(f"wrote {args.summary}")


if __name__ == "__main__":
    main()
