#!/usr/bin/env python3
"""Exact optimum on small instances: how much does the greedy rule actually lose?

The selection problem is NP-hard in general, but for small candidate pools it can
be solved exactly by enumeration. This script draws small instances from the real
traffic pools, enumerates every feasible subset, and reports two gaps for each
policy:

* the *surrogate* gap, against the subset that maximizes the objective the
  policies optimize, which measures the quality of the greedy search itself;
* the *metric* gap, against the subset that maximizes the unified adjusted value,
  which additionally measures what the submodular-plus-modular surrogate loses
  relative to the quantity we actually report.

Example:
    python3 scripts/run_exact_gap.py --datasets METR-LA,PEMS-BAY --runs 8
"""

from __future__ import annotations

import argparse
import csv
import itertools
import os
import random
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import privet_selectors as ps
import run_traffic_experiment as traffic
from privet_unified import skill_score, unified_metrics
from run_sota_baselines import TRAFFIC_WEIGHTS, local_losses, traffic_candidates


def feasible_subset(items: list[ps.Cand], ctx: ps.Ctx) -> bool:
    return (
        sum(c.privacy for c in items) <= ctx.privacy_bound
        and sum(c.cost for c in items) <= ctx.budget
        and max((c.latency for c in items), default=0.0) <= ctx.deadline
        and len(items) <= ctx.max_selected
    )


def run(args: argparse.Namespace) -> list[dict]:
    rows: list[dict] = []
    targs = argparse.Namespace(
        data_root=args.data_root, seed=args.seed, sensors=args.sensors, train_rows=140,
        val_rows=45, test_rows=45, max_selected=args.max_selected, runs=args.runs,
        dp_traffic=False, dp_mode="output", dp_epsilon=2.0, dp_delta=1e-5,
        dp_clip=3.0, dp_y_clip=3.0, dp_ridge_lambda=1.0,
    )
    scenario = dict(traffic.SCENARIOS[args.scenario])
    # tighten the budgets so that the constraints bind on a small pool
    scenario["privacy"] = args.privacy_bound
    scenario["budget"] = args.budget

    for name in [d.strip() for d in args.datasets.split(",") if d.strip()]:
        paths = traffic.ensure_dataset(name, Path(targs.data_root))
        base_rng = random.Random(targs.seed + sum(ord(c) for c in name))
        base_owners = traffic.build_owners(name, paths, targs, base_rng)
        losses = local_losses(base_owners)
        mae_prior = float(np.abs(np.concatenate([o.test_y for o in base_owners])
                                 - float(np.median(np.concatenate([o.train_y for o in base_owners])))).mean())

        for run_id in range(targs.runs):
            owners_all, _ = traffic.materialize_owners(base_owners, name, args.scenario, scenario, run_id, targs, None)
            picker = random.Random(targs.seed * 17 + run_id)
            owners = picker.sample(owners_all, args.pool)
            ctx = ps.Ctx(
                privacy_bound=scenario["privacy"], budget=scenario["budget"],
                deadline=scenario["deadline"], max_selected=args.max_selected,
                weight_privacy=TRAFFIC_WEIGHTS[0], weight_cost=TRAFFIC_WEIGHTS[1],
                weight_latency=TRAFFIC_WEIGHTS[2],
            )
            cands = traffic_candidates(owners, losses)

            def metric_of(chosen: list[ps.Cand]) -> tuple[float, float]:
                picked = [owners[c.idx] for c in chosen]
                res = traffic.evaluate(name, args.scenario, run_id, "enum", picked, owners, targs)
                lat = max((o.latency for o in picked), default=0.0)
                u = unified_metrics(skill_score(res.mae, mae_prior), res.query_success, res.avg_trust,
                                    res.privacy, res.cost, lat, ctx.privacy_bound, ctx.budget, ctx.deadline)
                return u["uav"], sum(ps.private_value(c, ctx) for c in chosen)

            best_surrogate, best_surrogate_val = [], -1e9
            best_metric, best_metric_val = [], -1e9
            n_feasible = 0
            for size in range(1, args.max_selected + 1):
                for combo in itertools.combinations(cands, size):
                    items = list(combo)
                    if not feasible_subset(items, ctx):
                        continue
                    n_feasible += 1
                    sur = sum(ps.private_value(c, ctx) for c in items)
                    if sur > best_surrogate_val:
                        best_surrogate, best_surrogate_val = items, sur
                    uav, _ = metric_of(items)
                    if uav > best_metric_val:
                        best_metric, best_metric_val = items, uav

            opt_surrogate_uav, _ = metric_of(best_surrogate)
            policies = {
                "PRIVET-N": ps.mkg(cands, ctx),
                "PRIVET-A": ps.privet_adaptive(cands, ctx),
                "PRIVET-M": ps.privet_metric(cands, ctx),
                "PRIVET": ps.privet(cands, ctx),
                "Objective-greedy": ps.objective_greedy(cands, ctx),
                "PE-Greedy": ps.pe_greedy(cands, ctx),
                "Oort": ps.oort(cands, ctx, random.Random(run_id + 3)),
                "FedCS": ps.fedcs(cands, ctx),
            }
            for method, chosen in policies.items():
                uav, sur = metric_of(chosen)
                rows.append({
                    "dataset": name, "run": run_id, "pool": args.pool, "feasible_subsets": n_feasible,
                    "method": method, "selected": len(chosen),
                    "surrogate": sur, "surrogate_opt": best_surrogate_val,
                    "surrogate_ratio": sur / best_surrogate_val if best_surrogate_val > 0 else float("nan"),
                    "uav": uav, "uav_opt_metric": best_metric_val,
                    "uav_opt_surrogate": opt_surrogate_uav,
                    "uav_gap_to_metric_opt": best_metric_val - uav,
                })
    return rows


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--datasets", default="METR-LA,PEMS-BAY")
    parser.add_argument("--data-root", default="data/raw/traffic")
    parser.add_argument("--seed", type=int, default=41)
    parser.add_argument("--runs", type=int, default=8)
    parser.add_argument("--sensors", type=int, default=60)
    parser.add_argument("--pool", type=int, default=16, help="candidate pool size per instance")
    parser.add_argument("--max-selected", type=int, default=5)
    parser.add_argument("--scenario", default="main")
    parser.add_argument("--privacy-bound", type=float, default=4.5)
    parser.add_argument("--budget", type=float, default=4.0)
    parser.add_argument("--out", default="results/exact/exact_gap.csv")
    args = parser.parse_args()
    rows = run(args)
    os.makedirs(os.path.dirname(args.out), exist_ok=True)
    with open(args.out, "w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(rows[0].keys()))
        writer.writeheader()
        writer.writerows(rows)
    print(f"wrote {len(rows)} rows to {args.out}")


if __name__ == "__main__":
    main()
