#!/usr/bin/env python3
"""Closed-loop operation of the PRIVET management layer over a query stream.

The single-query experiments give the selector oracle profiles. This script runs
the loop as an operator would: nothing about an owner is known in advance, and
every estimate the selector uses is produced by the loop itself.

Each round the server (i) reads its current estimates -- a Beta reputation per
owner updated only by audits, a completion-probability estimate updated only by
observed executions, and a privacy ledger that never refills -- (ii) selects a
feasible set, (iii) executes, with completion sampled from the owner's true
reliability and with the transmission stage driven by public 4G/LTE bandwidth
traces, and (iv) audits a fraction of accepted contributions, updates the
reputation, and charges the ledger.

A quarter of the owners are dishonest: they usually fail audits and the data they
contribute is corrupted, so trust is tied to realized task damage rather than
being decorative. Four policies are compared: the full loop, the same loop with
auditing disabled, a loop that never updates anything, and an oracle that is
handed the true profiles.

Example:
    python3 scripts/run_closed_loop.py --datasets METR-LA,PEMS-BAY --runs 6 --rounds 40
"""

from __future__ import annotations

import argparse
import csv
import dataclasses
import math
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

DELTA_TRUST = 0.05
POLICIES = ["closed-loop", "closed-loop+explore", "no-audit", "static-prior", "oracle-profile"]


def trust_lcb(a: float, b: float, delta: float = DELTA_TRUST) -> float:
    n = a + b
    return max(0.0, a / n - math.sqrt(math.log(2.0 / delta) / (2.0 * n)))


def run(args: argparse.Namespace) -> list[dict]:
    rows: list[dict] = []
    targs = argparse.Namespace(
        data_root=args.data_root, seed=args.seed, sensors=args.sensors, train_rows=140,
        val_rows=45, test_rows=45, max_selected=args.max_selected, runs=args.runs,
        wireless_root=args.wireless_root, wireless_url=args.wireless_url,
        dp_traffic=False, dp_mode="output", dp_epsilon=2.0, dp_delta=1e-5,
        dp_clip=3.0, dp_y_clip=3.0, dp_ridge_lambda=1.0,
    )
    scenario = traffic.SCENARIOS[args.scenario]
    traces = traffic.load_wireless_traces(Path(args.wireless_root), args.wireless_url)

    for name in [d.strip() for d in args.datasets.split(",") if d.strip()]:
        paths = traffic.ensure_dataset(name, Path(targs.data_root))
        base_rng = random.Random(targs.seed + sum(ord(c) for c in name))
        base_owners = traffic.build_owners(name, paths, targs, base_rng)
        losses = local_losses(base_owners)
        test_x = np.vstack([o.test_x for o in base_owners])
        test_y = np.concatenate([o.test_y for o in base_owners])
        mae_prior = float(np.abs(test_y - float(np.median(np.concatenate([o.train_y for o in base_owners])))).mean())

        for run_id in range(args.runs):
            world = random.Random(targs.seed * 7919 + run_id)
            np_world = np.random.default_rng(targs.seed * 104_729 + run_id)
            n = len(base_owners)
            dishonest = {o.sensor for o in base_owners if world.random() < args.dishonest_fraction}
            honesty = {o.sensor: (world.uniform(0.15, 0.45) if o.sensor in dishonest else world.uniform(0.90, 0.99))
                       for o in base_owners}
            true_rel = {o.sensor: max(0.35, min(0.99, o.reliability * world.uniform(0.85, 1.0)))
                        for o in base_owners}
            # Dishonest owners contribute miscalibrated data: a systematic offset
            # plus noise, which is what a faulty or tampered sensor looks like and
            # what a held-out residual audit is able to detect.
            corrupt = {}
            for o in base_owners:
                if o.sensor in dishonest:
                    bias = np_world.normal(0.0, args.corruption)
                    corrupt[o.sensor] = bias + np_world.normal(0.0, args.corruption / 2.0, size=o.train_y.shape)
                else:
                    corrupt[o.sensor] = np.zeros_like(o.train_y)

            for policy in POLICIES:
                rng = random.Random(targs.seed * 3301 + run_id * 17 + len(policy))
                np_rng = np.random.default_rng(targs.seed * 5501 + run_id * 29 + len(policy))
                rep = {o.sensor: [1.0, 3.0] for o in base_owners}          # pessimistic Beta prior
                comp = {o.sensor: [1.0, 1.0] for o in base_owners}         # completion Beta prior
                ledger = {o.sensor: args.owner_privacy_cap for o in base_owners}
                audit_rate = 0.0 if policy in ("no-audit", "static-prior") else args.audit_rate
                explore_frac = args.explore_fraction if policy == "closed-loop+explore" else 0.0

                for round_id in range(args.rounds):
                    owners = []
                    for idx, o in enumerate(base_owners):
                        bandwidth, outage, volatility = traffic.trace_window_stats(
                            traces, round_id * n + idx + sum(ord(c) for c in name), rng)
                        tx_delay = (0.10 + 0.24 * len(o.train_y) / targs.train_rows) / max(bandwidth, 0.05)
                        realized_rel = max(0.05, min(0.99, true_rel[o.sensor] * (1.0 - min(0.4, outage))))
                        latency = min(0.99, 0.34 * o.latency + 0.66 * min(1.0, tx_delay))
                        if policy == "oracle-profile":
                            est_rel, est_trust = realized_rel, honesty[o.sensor]
                        elif policy == "static-prior":
                            est_rel, est_trust = 0.5, trust_lcb(1.0, 3.0)
                        else:
                            est_rel = comp[o.sensor][0] / (comp[o.sensor][0] + comp[o.sensor][1])
                            est_trust = trust_lcb(*rep[o.sensor])
                        owners.append(dataclasses.replace(
                            o, reliability=est_rel, trust=max(0.05, est_trust), latency=latency))

                    ctx = ps.Ctx(
                        privacy_bound=float(scenario["privacy"]), budget=float(scenario["budget"]),
                        deadline=float(scenario["deadline"]), max_selected=targs.max_selected,
                        weight_privacy=TRAFFIC_WEIGHTS[0], weight_cost=TRAFFIC_WEIGHTS[1],
                        weight_latency=TRAFFIC_WEIGHTS[2],
                    )
                    affordable = [i for i, o in enumerate(owners) if ledger[o.sensor] >= o.privacy]
                    cands = [c for c in traffic_candidates(owners, losses) if c.idx in set(affordable)]
                    if not cands:
                        chosen = []
                    elif explore_frac > 0:
                        # Reserve a share of the slots for the least-audited feasible owners, so
                        # that trust evidence keeps arriving for sources the loop has never used.
                        n_explore = max(1, int(round(explore_frac * ctx.max_selected)))
                        audited = {c.idx: rep[owners[c.idx].sensor][0] + rep[owners[c.idx].sensor][1] for c in cands}
                        explore_sel: list[ps.Cand] = []
                        for c in sorted(cands, key=lambda c: (audited[c.idx], -c.base_gain)):
                            if len(explore_sel) >= n_explore:
                                break
                            if ps.feasible(explore_sel, c, ctx):
                                explore_sel.append(c)
                        residual = ps.Ctx(
                            privacy_bound=ctx.privacy_bound - sum(c.privacy for c in explore_sel),
                            budget=ctx.budget - sum(c.cost for c in explore_sel),
                            deadline=ctx.deadline,
                            max_selected=ctx.max_selected - len(explore_sel),
                            weight_privacy=ctx.weight_privacy, weight_cost=ctx.weight_cost,
                            weight_latency=ctx.weight_latency,
                        )
                        taken = {c.idx for c in explore_sel}
                        chosen = explore_sel + ps.mkg([c for c in cands if c.idx not in taken], residual)
                    else:
                        chosen = ps.mkg(cands, ctx)
                    selected = [owners[c.idx] for c in chosen]

                    completed, failed = [], []
                    for o in selected:
                        ledger[o.sensor] -= o.privacy
                        if rng.random() < true_rel[o.sensor]:
                            completed.append(o)
                            comp[o.sensor][0] += 1
                        else:
                            failed.append(o)
                            comp[o.sensor][1] += 1
                        if rng.random() < audit_rate:
                            if rng.random() < honesty[o.sensor]:
                                rep[o.sensor][0] += 1
                            else:
                                rep[o.sensor][1] += 1

                    if completed:
                        x = np.vstack([base_owners[[b.sensor for b in base_owners].index(o.sensor)].train_x
                                       for o in completed])
                        y = np.concatenate([
                            base_owners[[b.sensor for b in base_owners].index(o.sensor)].train_y + corrupt[o.sensor]
                            for o in completed])
                        model = traffic.fit_ridge(x, y)
                        mae = traffic.mae(test_y, traffic.predict(model, test_x))
                    else:
                        mae = mae_prior

                    q_success = len(completed) / max(1, len(selected))
                    true_trust_sel = float(np.mean([honesty[o.sensor] for o in selected])) if selected else 0.0
                    unified = unified_metrics(
                        skill_score(mae, mae_prior), q_success, true_trust_sel,
                        sum(o.privacy for o in selected), sum(o.cost for o in selected),
                        max((o.latency for o in selected), default=0.0),
                        ctx.privacy_bound, ctx.budget, ctx.deadline,
                    )
                    trust_err = float(np.mean([
                        abs(rep[o.sensor][0] / (rep[o.sensor][0] + rep[o.sensor][1]) - honesty[o.sensor])
                        for o in base_owners]))
                    trust_lcb_err = float(np.mean([abs(trust_lcb(*rep[o.sensor]) - honesty[o.sensor])
                                                   for o in base_owners]))
                    audits_per_owner = float(np.mean([rep[o.sensor][0] + rep[o.sensor][1] - 4.0
                                                      for o in base_owners]))
                    rows.append({
                        "dataset": name, "run": run_id, "policy": policy, "round": round_id,
                        "audit_rate": audit_rate, "explore_fraction": explore_frac,
                        "selected": len(selected), "completed": len(completed),
                        "dishonest_selected": sum(1 for o in selected if o.sensor in dishonest),
                        "dishonest_share": (sum(1 for o in selected if o.sensor in dishonest) / len(selected)) if selected else 0.0,
                        "mae": mae, "uav": unified["uav"], "task_quality": unified["task_quality"],
                        "query_success": q_success, "trust_error": trust_err,
                        "trust_lcb_error": trust_lcb_err, "audits_per_owner": audits_per_owner,
                        "ledger_left": float(np.mean(list(ledger.values()))),
                        "owners_audited": sum(1 for o in base_owners if rep[o.sensor][0] + rep[o.sensor][1] > 4.0),
                    })
    return rows


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--datasets", default="METR-LA,PEMS-BAY")
    parser.add_argument("--data-root", default="data/raw/traffic")
    parser.add_argument("--wireless-root", default="data/raw/wireless_4g")
    parser.add_argument("--wireless-url", default="https://users.ugent.be/~jvdrhoof/dataset/logs/logs_all.zip")
    parser.add_argument("--seed", type=int, default=41)
    parser.add_argument("--runs", type=int, default=6)
    parser.add_argument("--rounds", type=int, default=40)
    parser.add_argument("--sensors", type=int, default=60)
    parser.add_argument("--max-selected", type=int, default=12)
    parser.add_argument("--scenario", default="main")
    parser.add_argument("--audit-rate", type=float, default=0.35)
    parser.add_argument("--explore-fraction", type=float, default=0.25,
                        help="share of slots reserved for the least-audited feasible owners")
    parser.add_argument("--dishonest-fraction", type=float, default=0.25)
    parser.add_argument("--corruption", type=float, default=8.0, help="scale of the miscalibration injected by dishonest owners (mph)")
    parser.add_argument("--owner-privacy-cap", type=float, default=12.0, help="per-owner privacy ledger capacity")
    parser.add_argument("--out", default="results/closed_loop/closed_loop.csv")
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
