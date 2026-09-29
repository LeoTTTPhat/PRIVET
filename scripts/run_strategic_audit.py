#!/usr/bin/env python3
"""Strategic misreporting and audit-based deterrence for the PRIVET reward rule.

The PRIVET payment rule is budget balanced and individually rational but not
strategy-proof, so a selfish owner can try to raise its selection probability
and its reward share by misreporting its profile. This script quantifies three
manipulations and the deterrence obtained by random audits.

Manipulations (magnitude ``theta``):
  utility inflation      declared marginal gain  (1 + theta) * true
  reliability inflation  declared reliability    min(0.99, (1 + theta) * true)
  latency under-report   declared latency        (1 - theta) * true
  privacy over-report    declared privacy cost   (1 + theta) * true (reward share)
  combined               all of the above simultaneously

Deterrence: each selected owner is audited with probability ``p``; a misreport
of magnitude theta is detected with probability ``q(theta) = 1 - exp(-theta /
theta0)`` using edge-side latency measurement, the contribution trace, and
held-out residual tests. A detected owner loses its payment, forfeits a deposit
``D``, and receives a failed audit in its Beta reputation, which lowers the
lower-confidence-bound trust score used by later queries.

Example:
    python3 scripts/run_strategic_audit.py --datasets METR-LA,PEMS-BAY --runs 8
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

ATTACKS = ["none", "utility", "reliability", "latency", "privacy", "combined"]
DELTA_TRUST = 0.05


def trust_lcb(a: float, b: float, delta: float = DELTA_TRUST) -> float:
    n = a + b
    return max(0.0, a / n - math.sqrt(math.log(2.0 / delta) / (2.0 * n)))


def declare(owner: traffic.SensorOwner, attack: str, theta: float) -> traffic.SensorOwner:
    """Profile as reported to the edge server under a given manipulation."""
    if attack == "none" or theta <= 0.0:
        return owner
    gain = owner.marginal_gain
    quality = owner.quality
    reliability = owner.reliability
    latency = owner.latency
    privacy = owner.privacy
    if attack in ("utility", "combined"):
        gain = min(1.0, gain * (1.0 + theta))
        quality = min(1.0, quality * (1.0 + theta))
    if attack in ("reliability", "combined"):
        reliability = min(0.99, reliability * (1.0 + theta))
    if attack in ("latency", "combined"):
        latency = max(0.01, latency * (1.0 - theta))
    if attack in ("privacy", "combined"):
        privacy = privacy * (1.0 + theta)
    return dataclasses.replace(
        owner, marginal_gain=gain, quality=quality, reliability=reliability, latency=latency, privacy=privacy
    )


def reward_shares(selected: list[traffic.SensorOwner], declared: dict[int, traffic.SensorOwner], tau: float = 0.05) -> dict[int, float]:
    """PRIVET reward rule evaluated on declared profiles."""
    g = {}
    for o in selected:
        d = declared[o.sensor]
        g[o.sensor] = max(0.0, d.marginal_gain * d.reliability * d.trust + 0.02 * d.privacy)
    total = sum(g.values())
    if total <= 0:
        return {s: 0.0 for s in g}
    return {s: v / (total + tau) for s, v in g.items()}


def run(args: argparse.Namespace) -> list[dict]:
    rows: list[dict] = []
    targs = argparse.Namespace(
        data_root=args.data_root, seed=args.seed, sensors=args.sensors, train_rows=140,
        val_rows=45, test_rows=45, max_selected=args.max_selected, runs=args.runs,
        dp_traffic=False, dp_mode="output", dp_epsilon=2.0, dp_delta=1e-5,
        dp_clip=3.0, dp_y_clip=3.0, dp_ridge_lambda=1.0,
    )
    scenario = traffic.SCENARIOS[args.scenario]
    thetas = [float(v) for v in args.thetas.split(",")]
    audit_ps = [float(v) for v in args.audit_probs.split(",")]
    theta0s = [float(v) for v in args.theta0_list.split(",")] if args.theta0_list else [args.theta0]
    deposits = [float(v) for v in args.deposit_list.split(",")] if args.deposit_list else [args.deposit]

    for name in [d.strip() for d in args.datasets.split(",") if d.strip()]:
        paths = traffic.ensure_dataset(name, Path(targs.data_root))
        base_rng = random.Random(targs.seed + sum(ord(c) for c in name))
        base_owners = traffic.build_owners(name, paths, targs, base_rng)
        losses = local_losses(base_owners)
        y_all = np.concatenate([o.test_y for o in base_owners])
        mae_prior = float(np.abs(y_all - float(np.median(np.concatenate([o.train_y for o in base_owners])))).mean())

        for run_id in range(targs.runs):
            owners, _ = traffic.materialize_owners(base_owners, name, args.scenario, scenario, run_id, targs, None)
            ctx = ps.Ctx(
                privacy_bound=float(scenario["privacy"]), budget=float(scenario["budget"]),
                deadline=float(scenario["deadline"]), max_selected=targs.max_selected,
                weight_privacy=TRAFFIC_WEIGHTS[0], weight_cost=TRAFFIC_WEIGHTS[1], weight_latency=TRAFFIC_WEIGHTS[2],
            )
            picker = random.Random(targs.seed * 613 + run_id)
            strategic = {o.sensor for o in owners if picker.random() < args.strategic_fraction}

            for attack in ATTACKS:
              for theta0 in theta0s:
                for deposit in deposits:
                  for theta in ([0.0] if attack == "none" else thetas):
                    for p_audit in audit_ps:
                        rng = random.Random(targs.seed * 977 + run_id * 31 + int(theta * 100) + int(p_audit * 100)
                                            + int(theta0 * 1000) + int(deposit * 1000) + len(attack))
                        rep = {o.sensor: [1.0, 3.0] for o in owners}   # pessimistic Beta prior (a0, b0)
                        payoff = {o.sensor: 0.0 for o in owners}
                        selections = {o.sensor: 0 for o in owners}
                        platform_uav = []
                        detect_power = 1.0 - math.exp(-theta / theta0) if theta > 0 else 0.0

                        for _ in range(args.rounds):
                            current = []
                            declared_map = {}
                            for o in owners:
                                t_now = trust_lcb(*rep[o.sensor])
                                true_owner = dataclasses.replace(o, trust=min(o.trust, 0.2 + 0.8 * t_now))
                                d = declare(true_owner, attack if o.sensor in strategic else "none", theta)
                                declared_map[o.sensor] = d
                                current.append((true_owner, d))

                            declared_owners = [d for _, d in current]
                            true_by_sensor = {t.sensor: t for t, _ in current}
                            cands = traffic_candidates(declared_owners, losses)
                            chosen = ps.privet_adaptive(cands, ctx)
                            picked_declared = [declared_owners[c.idx] for c in chosen]
                            picked_true = [true_by_sensor[o.sensor] for o in picked_declared]

                            shares = reward_shares(picked_declared, declared_map)
                            res = traffic.evaluate(name, args.scenario, run_id, "PRIVET-A", picked_true, list(true_by_sensor.values()), targs)
                            latency_max = max((o.latency for o in picked_true), default=0.0)
                            unified = unified_metrics(
                                skill_score(res.mae, mae_prior), res.query_success, res.avg_trust,
                                res.privacy, res.cost, latency_max, ctx.privacy_bound, ctx.budget, ctx.deadline,
                            )
                            platform_uav.append(unified["uav"])

                            for o in picked_true:
                                selections[o.sensor] += 1
                                reward = args.reward_budget * shares.get(o.sensor, 0.0)
                                cost = args.cost_scale * o.cost
                                lying = o.sensor in strategic and attack != "none" and theta > 0
                                caught = lying and rng.random() < p_audit and rng.random() < detect_power
                                if caught:
                                    payoff[o.sensor] += -cost - deposit
                                    rep[o.sensor][1] += 1.0
                                else:
                                    payoff[o.sensor] += reward - cost
                                    rep[o.sensor][0] += 1.0

                        strat_payoff = [payoff[s] for s in strategic] or [0.0]
                        honest_payoff = [payoff[o.sensor] for o in owners if o.sensor not in strategic] or [0.0]
                        strat_sel = [selections[s] for s in strategic] or [0]
                        rows.append(
                            {
                                "dataset": name,
                                "run": run_id,
                                "attack": attack,
                                "theta": theta,
                                "audit_prob": p_audit,
                                "detect_power": detect_power,
                                "theta0": theta0,
                                "deposit": deposit,
                                "strategic_fraction": args.strategic_fraction,
                                "rounds": args.rounds,
                                "strategic_payoff": float(np.mean(strat_payoff)),
                                "honest_payoff": float(np.mean(honest_payoff)),
                                "strategic_selection_rate": float(np.mean(strat_sel)) / args.rounds,
                                "platform_uav": float(np.mean(platform_uav)),
                            }
                        )
    return rows


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--datasets", default="METR-LA,PEMS-BAY")
    parser.add_argument("--data-root", default="data/raw/traffic")
    parser.add_argument("--seed", type=int, default=41)
    parser.add_argument("--runs", type=int, default=8)
    parser.add_argument("--rounds", type=int, default=10)
    parser.add_argument("--sensors", type=int, default=60)
    parser.add_argument("--max-selected", type=int, default=16)
    parser.add_argument("--scenario", default="deadline_tight")
    parser.add_argument("--strategic-fraction", type=float, default=0.30)
    parser.add_argument("--thetas", default="0.1,0.2,0.3,0.5")
    parser.add_argument("--audit-probs", default="0.0,0.1,0.25,0.5,1.0")
    parser.add_argument("--theta0", type=float, default=0.25, help="detection scale: q(theta)=1-exp(-theta/theta0)")
    parser.add_argument("--theta0-list", default="", help="sweep of detection scales")
    parser.add_argument("--deposit-list", default="", help="sweep of deposit values")
    parser.add_argument("--reward-budget", type=float, default=1.0)
    parser.add_argument("--cost-scale", type=float, default=0.02)
    parser.add_argument("--deposit", type=float, default=0.10)
    parser.add_argument("--out", default="results/strategic/strategic_audit.csv")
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
