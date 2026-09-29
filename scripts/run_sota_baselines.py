#!/usr/bin/env python3
"""State-of-the-art constrained selection comparison for PRIVET.

Runs PRIVET, the constraint-adaptive PRIVET-A rule, and nine comparator
policies -- including Oort, FedCS, a hierarchical federated incentive
mechanism, a truthful budget-feasible reverse auction, partial-enumeration
knapsack greedy, lazy cost-effective greedy, and a multi-dimensional knapsack
density greedy -- on UCI HAR and on the METR-LA / PEMS-BAY traffic workloads.
All policies are component-matched: they consume the same utility, reliability,
trust, privacy, latency, and cost estimates. Results are reported with the
unified normalized metrics defined in ``privet_unified``.

Example:
    python3 scripts/run_sota_baselines.py --workloads har,traffic
"""

from __future__ import annotations

import argparse
import csv
import dataclasses
import math
import os
import random
import sys
import time
from pathlib import Path

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import privet_selectors as ps
from privet_unified import add_within_cell_normalization, skill_score, unified_metrics

import run_traffic_experiment as traffic
import run_uci_har_robustness as har
from run_uci_har_experiment import load_uci_har, train_val_split


HAR_SCENARIOS = ["main", "privacy_strict", "dropout_30", "deadline_tight", "budget_limited"]
TRAFFIC_SCENARIOS = ["main", "privacy_strict", "dropout_30", "deadline_tight", "observed_trace", "iot_network"]

HAR_WEIGHTS = (0.018, 0.010, 0.000)     # privacy, cost, latency weights in the HAR adjusted value
TRAFFIC_WEIGHTS = (0.010, 0.006, 0.004)

FIELDS = [
    "workload",
    "dataset",
    "scenario",
    "run",
    "method",
    "family",
    "selected",
    "task_metric",
    "task_quality",
    "adjusted_value",
    "uav",
    "nav",
    "balanced_area",
    "query_success",
    "avg_trust",
    "privacy",
    "privacy_use",
    "cost",
    "cost_use",
    "latency_max",
    "latency_use",
    "evaluations",
    "select_ms",
]

FAMILY = {
    "PRIVET": "proposed",
    "PRIVET-A": "proposed",
    "Oort": "fed-selection",
    "FedCS": "fed-selection",
    "HFEL-incentive": "incentive",
    "MSensing-auction": "incentive",
    "PE-Greedy": "submodular",
    "CELF": "submodular",
    "MKG": "submodular",
    "Objective-greedy": "constrained",
    "Lagrangian": "constrained",
    "Utility-only": "heuristic",
    "Random": "heuristic",
}


def build_policies(ctx: ps.Ctx, rng: random.Random, kappa_sweep: tuple[float, ...] = (), lam_sweep: tuple[float, ...] = (), qref: float = 0.25):
    """Return (name, callable) pairs; each callable takes (cands, trace)."""
    sweep = [
        (f"PRIVET-A(k={k:g})", (lambda kk: lambda c, t: ps.privet_adaptive(c, ctx, kappa=kk, trace=t))(k))
        for k in kappa_sweep
    ] + [
        (f"PRIVET-M(lam={l:g})", (lambda ll: lambda c, t: ps.privet_metric(c, ctx, t, q_ref_frac=qref, lam=ll))(l))
        for l in lam_sweep
    ]
    return sweep + [
        ("PRIVET", lambda c, t: ps.privet(c, ctx, t)),
        ("PRIVET-A", lambda c, t: ps.privet_adaptive(c, ctx, trace=t)),
        ("PRIVET-M", lambda c, t: ps.privet_metric(c, ctx, t, q_ref_frac=qref)),
        ("Oort", lambda c, t: ps.oort(c, ctx, rng, trace=t)),
        ("FedCS", lambda c, t: ps.fedcs(c, ctx, t)),
        ("HFEL-incentive", lambda c, t: ps.hfel(c, ctx, trace=t)),
        ("MSensing-auction", lambda c, t: ps.msensing(c, ctx, t)),
        ("PE-Greedy", lambda c, t: ps.pe_greedy(c, ctx, t)),
        ("CELF", lambda c, t: ps.celf(c, ctx, t)),
        ("MKG", lambda c, t: ps.mkg(c, ctx, t)),
        ("Objective-greedy", lambda c, t: ps.objective_greedy(c, ctx, t)),
        ("Lagrangian", lambda c, t: ps.lagrangian(c, ctx, t)),
        ("Utility-only", lambda c, t: ps.utility_only(c, ctx, t)),
        ("Random", lambda c, t: ps.random_feasible(c, ctx, rng)),
    ]


# --------------------------------------------------------------------------
# UCI HAR
# --------------------------------------------------------------------------



def apply_privacy_model(owners: list, field: str, model: str) -> list:
    """Re-instantiate the per-owner privacy cost under a different accounting model.

    ``volume``    keeps the default profile, in which privacy cost grows with the
                  number of local samples and with label/regime diversity;
    ``flat``      charges every owner the pool-mean privacy cost, removing any
                  dependence on what the owner holds;
    ``diversity`` keeps the diversity term but replaces the volume term by its
                  pool mean, so cost no longer grows with sample count.

    The ablation exists because the advantage of multi-constraint valuation over
    volume-driven client selection could otherwise be an artifact of privacy cost
    being correlated with sample count.
    """
    if model == "volume":
        return owners
    values = [getattr(o, field) for o in owners]
    mean_p = float(np.mean(values))
    out = []
    for o in owners:
        if model == "flat":
            new = mean_p
        elif model == "diversity":
            new = mean_p + 0.30 * (o.diversity - float(np.mean([x.diversity for x in owners])))
        else:
            raise ValueError(model)
        out.append(dataclasses.replace(o, **{field: max(0.05, new)}))
    return out


def noisy_utility(value: float, samples: int, epsilon: float, delta: float, rng: np.random.Generator) -> float:
    """Gaussian-mechanism release of a marginal-utility estimate clipped to [0, 1].

    The estimate is a mean over the owner's validation contribution, so its
    sensitivity to one record is ``1 / samples``; the released value is clipped
    back to [0, 1] as post-processing.
    """
    if epsilon <= 0:
        return value
    sensitivity = 1.0 / max(samples, 1)
    sigma = sensitivity * math.sqrt(2.0 * math.log(1.25 / delta)) / epsilon
    return float(min(1.0, max(0.0, value + rng.normal(0.0, sigma))))


def apply_scenario_unified(profile: har.OwnerProfile, scenario: dict, rng: random.Random) -> har.OwnerProfile:
    """HAR scenario perturbation with traffic-compatible dropout semantics.

    ``run_uci_har_robustness.apply_scenario`` multiplies the dropout factor into
    each of the five reliability stages, so a nominal 30% dropout scenario
    reduces end-to-end reliability by ``0.7**5``. The traffic pipeline scales
    end-to-end reliability once. For cross-dataset comparability the unified
    tables apply the multiplier to the end-to-end reliability on both
    workloads; stale and poisoning perturbations are unchanged.
    """
    neutral = dict(scenario)
    neutral["rel"] = 1.0
    perturbed = har.apply_scenario(profile, neutral, rng)
    scale = float(scenario["rel"])
    reliability = max(0.01, min(0.99, perturbed.reliability * scale))
    trace = tuple(max(0.01, min(0.99, p * scale ** 0.2)) for p in perturbed.reliability_trace)
    return dataclasses.replace(perturbed, reliability=reliability, reliability_trace=trace)


def har_candidates(profiles: list[har.OwnerProfile]) -> list[ps.Cand]:
    cands = []
    for i, p in enumerate(profiles):
        base_gain = 0.62 * p.shapley_proxy + 0.23 * p.local_quality + 0.15 * p.diversity
        cands.append(
            ps.Cand(
                idx=i,
                base_gain=base_gain,
                utility=p.standalone_f1,
                quality=p.local_quality,
                diversity=p.diversity,
                privacy=p.privacy_cost,
                cost=p.cost,
                latency=p.latency,
                reliability=p.reliability,
                trust=p.trust,
                samples=p.samples,
                loss_rms=max(0.0, 1.0 - p.standalone_f1),
            )
        )
    return cands


def run_har(args: argparse.Namespace) -> list[dict]:
    x_train, y_train, subjects, x_test, y_test, _ = load_uci_har(Path(args.har_root))
    split_rng = random.Random(args.seed)
    train_idx, val_idx = train_val_split(y_train, split_rng, 0.22)
    base_profiles = har.build_base_profiles(x_train, y_train, subjects, train_idx, val_idx, split_rng)

    rows: list[dict] = []
    for scenario_name in HAR_SCENARIOS:
        scenario = har.SCENARIOS[scenario_name]
        for run_id in range(args.har_runs):
            rng = random.Random(args.seed * 1_000_003 + run_id * 997 + sum(ord(c) for c in scenario_name))
            profiles = [apply_scenario_unified(p, scenario, rng) for p in base_profiles]
            profiles = apply_privacy_model(profiles, "privacy_cost", args.privacy_model)
            if args.dp_utility_eps > 0:
                unoise = np.random.default_rng(args.seed * 31 + run_id)
                profiles = [
                    dataclasses.replace(
                        p,
                        marginal_gain=noisy_utility(p.marginal_gain, p.samples, args.dp_utility_eps, 1e-5, unoise),
                        shapley_proxy=noisy_utility(p.shapley_proxy, p.samples, args.dp_utility_eps, 1e-5, unoise),
                    )
                    for p in profiles
                ]
            ctx = ps.Ctx(
                privacy_bound=float(scenario["privacy"]),
                budget=float(scenario["budget"]),
                deadline=float(scenario["deadline"]),
                max_selected=args.har_max_selected,
                weight_privacy=HAR_WEIGHTS[0],
                weight_cost=HAR_WEIGHTS[1],
                weight_latency=HAR_WEIGHTS[2],
            )
            cands = har_candidates(profiles)
            policy_rng = random.Random(args.seed * 7717 + run_id * 131 + len(scenario_name))
            for name, policy in build_policies(ctx, policy_rng, args.kappa_sweep, getattr(args, "lam_sweep", ()), qref=args.qref_har):
                trace = ps.SelectionTrace()
                started = time.perf_counter()
                chosen = policy(cands, trace)
                select_ms = (time.perf_counter() - started) * 1000.0
                selected = [profiles[c.idx] for c in chosen]
                row = har.evaluate(
                    scenario_name,
                    run_id,
                    name,
                    FAMILY.get(name, "proposed"),
                    selected,
                    x_train,
                    y_train,
                    x_test,
                    y_test,
                    args.seed,
                    "rapid" if name.startswith("PRIVET") else "shapley",
                    args.dp_epsilon,
                    3.0,
                    1e-5,
                )
                latency_max = max((o.latency for o in selected), default=0.0)
                unified = unified_metrics(
                    task_quality=row.macro_f1,
                    query_success=row.query_success,
                    avg_trust=row.avg_trust,
                    privacy_used=row.privacy,
                    cost_used=row.cost,
                    latency_max=latency_max,
                    privacy_bound=ctx.privacy_bound,
                    budget=ctx.budget,
                    deadline=ctx.deadline,
                )
                rows.append(
                    {
                        "workload": "har",
                        "dataset": "UCI-HAR",
                        "scenario": scenario_name,
                        "run": run_id,
                        "method": name,
                        "family": FAMILY.get(name, "proposed"),
                        "selected": row.selected,
                        "task_metric": row.macro_f1,
                        "adjusted_value": row.adjusted_value,
                        "query_success": row.query_success,
                        "avg_trust": row.avg_trust,
                        "privacy": row.privacy,
                        "cost": row.cost,
                        "latency_max": latency_max,
                        "evaluations": trace.evaluations,
                        "select_ms": select_ms,
                        **unified,
                    }
                )
    return rows


# --------------------------------------------------------------------------
# Traffic
# --------------------------------------------------------------------------

def traffic_candidates(owners: list[traffic.SensorOwner], losses: dict[int, float]) -> list[ps.Cand]:
    cands = []
    for i, o in enumerate(owners):
        base_gain = 0.62 * o.marginal_gain + 0.23 * o.quality + 0.15 * o.diversity
        cands.append(
            ps.Cand(
                idx=i,
                base_gain=base_gain,
                utility=o.marginal_gain,
                quality=o.quality,
                diversity=o.diversity,
                privacy=o.privacy,
                cost=o.cost,
                latency=o.latency,
                reliability=o.reliability,
                trust=o.trust,
                samples=len(o.train_y),
                loss_rms=losses[o.sensor],
            )
        )
    return cands


def local_losses(owners: list[traffic.SensorOwner]) -> dict[int, float]:
    losses = {}
    for o in owners:
        model = traffic.fit_ridge(o.train_x, o.train_y)
        pred = traffic.predict(model, o.val_x)
        losses[o.sensor] = float(np.sqrt(np.mean((o.val_y - pred) ** 2)))
    return losses


def run_traffic(args: argparse.Namespace) -> list[dict]:
    rows: list[dict] = []
    targs = argparse.Namespace(
        data_root=args.traffic_root,
        seed=args.seed,
        sensors=args.sensors,
        train_rows=140,
        val_rows=45,
        test_rows=45,
        max_selected=args.traffic_max_selected,
        runs=args.traffic_runs,
        wireless_root="data/raw/wireless_4g",
        wireless_url="https://users.ugent.be/~jvdrhoof/dataset/logs/logs_all.zip",
        dp_traffic=args.dp_traffic,
        dp_mode="output",
        dp_epsilon=args.dp_epsilon,
        dp_delta=1e-5,
        dp_clip=3.0,
        dp_y_clip=3.0,
        dp_ridge_lambda=1.0,
    )
    for name in [d.strip() for d in args.datasets.split(",") if d.strip()]:
        paths = traffic.ensure_dataset(name, Path(targs.data_root))
        base_rng = random.Random(targs.seed + sum(ord(c) for c in name))
        base_owners = traffic.build_owners(name, paths, targs, base_rng)
        losses = local_losses(base_owners)
        test_y = np.concatenate([o.test_y for o in base_owners])
        train_y = np.concatenate([o.train_y for o in base_owners])
        mae_prior = float(np.abs(test_y - float(np.median(train_y))).mean())
        for scenario_name in TRAFFIC_SCENARIOS:
            scenario = traffic.SCENARIOS[scenario_name]
            for run_id in range(targs.runs):
                owners, rng = traffic.materialize_owners(base_owners, name, scenario_name, scenario, run_id, targs, None)
                owners = apply_privacy_model(owners, "privacy", args.privacy_model)
                if args.dp_utility_eps > 0:
                    unoise = np.random.default_rng(args.seed * 37 + run_id)
                    owners = [
                        dataclasses.replace(
                            o,
                            marginal_gain=noisy_utility(o.marginal_gain, len(o.train_y), args.dp_utility_eps, 1e-5, unoise),
                            quality=noisy_utility(o.quality, len(o.train_y), args.dp_utility_eps, 1e-5, unoise),
                        )
                        for o in owners
                    ]
                ctx = ps.Ctx(
                    privacy_bound=float(scenario["privacy"]),
                    budget=float(scenario["budget"]),
                    deadline=float(scenario["deadline"]),
                    max_selected=targs.max_selected,
                    weight_privacy=TRAFFIC_WEIGHTS[0],
                    weight_cost=TRAFFIC_WEIGHTS[1],
                    weight_latency=TRAFFIC_WEIGHTS[2],
                )
                cands = traffic_candidates(owners, losses)
                policy_rng = random.Random(targs.seed * 7717 + run_id * 131 + len(scenario_name))
                for method, policy in build_policies(ctx, policy_rng, args.kappa_sweep, getattr(args, "lam_sweep", ()), qref=args.qref_traffic):
                    trace = ps.SelectionTrace()
                    started = time.perf_counter()
                    chosen = policy(cands, trace)
                    select_ms = (time.perf_counter() - started) * 1000.0
                    selected = [owners[c.idx] for c in chosen]
                    res = traffic.evaluate(name, scenario_name, run_id, method, selected, owners, targs)
                    latency_max = max((o.latency for o in selected), default=0.0)
                    unified = unified_metrics(
                        task_quality=skill_score(res.mae, mae_prior),
                        query_success=res.query_success,
                        avg_trust=res.avg_trust,
                        privacy_used=res.privacy,
                        cost_used=res.cost,
                        latency_max=latency_max,
                        privacy_bound=ctx.privacy_bound,
                        budget=ctx.budget,
                        deadline=ctx.deadline,
                    )
                    rows.append(
                        {
                            "workload": "traffic",
                            "dataset": name,
                            "scenario": scenario_name,
                            "run": run_id,
                            "method": method,
                            "family": FAMILY.get(method, "proposed"),
                            "selected": res.selected,
                            "task_metric": res.mae,
                            "adjusted_value": res.adjusted_value,
                            "query_success": res.query_success,
                            "avg_trust": res.avg_trust,
                            "privacy": res.privacy,
                            "cost": res.cost,
                            "latency_max": latency_max,
                            "evaluations": trace.evaluations,
                            "select_ms": select_ms,
                            **unified,
                        }
                    )
    return rows


def write_rows(path: str, rows: list[dict]) -> None:
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=FIELDS)
        writer.writeheader()
        for row in rows:
            writer.writerow({k: row.get(k, "") for k in FIELDS})


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--workloads", default="har,traffic")
    parser.add_argument("--datasets", default="METR-LA,PEMS-BAY")
    parser.add_argument("--har-root", default="data/raw/uci_har")
    parser.add_argument("--traffic-root", default="data/raw/traffic")
    parser.add_argument("--seed", type=int, default=41)
    parser.add_argument("--har-runs", type=int, default=20)
    parser.add_argument("--traffic-runs", type=int, default=8)
    parser.add_argument("--sensors", type=int, default=60)
    parser.add_argument("--har-max-selected", type=int, default=10)
    parser.add_argument("--traffic-max-selected", type=int, default=16)
    parser.add_argument("--dp-epsilon", type=float, default=2.0)
    parser.add_argument("--dp-traffic", action="store_true")
    parser.add_argument("--kappa-sweep", default="", help="comma-separated kappa values adding PRIVET-A variants")

    parser.add_argument("--lam-sweep", default="")
    parser.add_argument("--qref-har", type=float, default=0.40)
    parser.add_argument("--qref-traffic", type=float, default=0.25)
    parser.add_argument("--privacy-model", default="volume", choices=["volume", "flat", "diversity"],
                        help="how per-owner privacy cost is instantiated (ablation for the volume coupling)")
    parser.add_argument("--dp-utility-eps", type=float, default=0.0,
                        help="if > 0, every policy selects on Gaussian-DP marginal-utility estimates at this epsilon")
    parser.add_argument("--out", default="results/sota/sota_baselines.csv")
    args = parser.parse_args()
    args.kappa_sweep = tuple(float(v) for v in args.kappa_sweep.split(",") if v.strip())
    args.lam_sweep = tuple(float(v) for v in args.lam_sweep.split(",") if v.strip())

    wanted = {w.strip() for w in args.workloads.split(",")}
    rows: list[dict] = []
    if "har" in wanted:
        rows.extend(run_har(args))
        print(f"har rows: {len(rows)}")
    if "traffic" in wanted:
        before = len(rows)
        rows.extend(run_traffic(args))
        print(f"traffic rows: {len(rows) - before}")
    add_within_cell_normalization(rows, ("dataset", "scenario", "run"))
    write_rows(args.out, rows)
    print(f"wrote {len(rows)} rows to {args.out}")


if __name__ == "__main__":
    main()
