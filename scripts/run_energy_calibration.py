#!/usr/bin/env python3
"""Energy-model calibration and sensitivity for PRIVET source selection.

PRIVET charges each contribution a modeled energy cost

    E_i = e_tx b_i + e_rx a_i + e_cpu f_i + e_idle L_i^wait ,

with coefficients taken from published measurement studies rather than from a
wattmeter attached to every traffic sensor. This script quantifies the
consequences of that modeling choice:

1. per-device-class energy per contribution (wearable/BLE, smartphone/LTE,
   vehicle OBU, roadside NB-IoT node);
2. a coefficient-uncertainty sweep, in which every coefficient is perturbed by a
   log-uniform factor inside a band (default 1/3x to 3x) and the resulting
   selection is compared with the nominal selection (Jaccard overlap, Kendall
   rank correlation of the value density, and unified-adjusted-value change);
3. a class-mismatch study, in which the platform calibrates for the wrong device
   class, which is the failure mode that calibration is meant to prevent.

Example:
    python3 scripts/run_energy_calibration.py --datasets METR-LA,PEMS-BAY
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

try:
    from scipy.stats import kendalltau
except Exception:  # pragma: no cover - scipy is optional
    kendalltau = None


# Nominal coefficients are order-of-magnitude anchors from published radio and
# compute energy measurements; the sweep below is what carries the conclusion.
#   e_tx, e_rx  : J per transmitted / received bit
#   e_cpu       : J per local floating-point operation
#   e_idle      : W drawn while the radio or processor waits
DEVICE_CLASSES = {
    "wearable_ble": {"e_tx": 0.15e-6, "e_rx": 0.10e-6, "e_cpu": 100e-12, "e_idle": 15e-3},
    "smartphone_lte": {"e_tx": 0.45e-6, "e_rx": 0.12e-6, "e_cpu": 20e-12, "e_idle": 600e-3},
    "vehicle_obu": {"e_tx": 0.25e-6, "e_rx": 0.10e-6, "e_cpu": 10e-12, "e_idle": 1200e-3},
    "roadside_nbiot": {"e_tx": 28e-6, "e_rx": 8e-6, "e_cpu": 200e-12, "e_idle": 5e-3},
}

QUERY_BROADCAST_BYTES = 256
ACK_BYTES = 64
PROFILE_BYTES = 64
ROUND_SECONDS = 2.0


# Release payloads: a DP ridge coefficient vector is a few hundred bytes, while a
# DP class-centroid release for the 561-dimensional HAR features is ~13 kB.
PAYLOADS = {
    "coefficient_release": {"uplink_bytes": None, "flop_scale": 1.0},
    "centroid_release": {"uplink_bytes": 6 * 561 * 4, "flop_scale": 6 * 561 / 169.0},
}


def contribution_bits(owner: traffic.SensorOwner, dim: int, payload: str = "coefficient_release") -> tuple[float, float, float]:
    """Uplink bits, downlink bits, and local FLOPs for one private contribution."""
    spec = PAYLOADS[payload]
    uplink_bytes = spec["uplink_bytes"] if spec["uplink_bytes"] else PROFILE_BYTES + 4 * (dim + 1)
    downlink_bytes = QUERY_BROADCAST_BYTES + ACK_BYTES
    n = len(owner.train_y)
    flops = (n * dim * dim + dim**3 / 3.0) * spec["flop_scale"]
    return 8.0 * uplink_bytes, 8.0 * downlink_bytes, flops


def energy_joules(owner: traffic.SensorOwner, coeff: dict[str, float], dim: int, payload: str = "coefficient_release") -> float:
    b, a, f = contribution_bits(owner, dim, payload)
    wait = owner.latency * ROUND_SECONDS
    return coeff["e_tx"] * b + coeff["e_rx"] * a + coeff["e_cpu"] * f + coeff["e_idle"] * wait


def with_energy(owners: list[traffic.SensorOwner], coeff: dict[str, float], dim: int, weight: float, payload: str = "coefficient_release") -> list[traffic.SensorOwner]:
    """Fold the modeled energy into the owner cost term.

    Energy is charged relative to the median energy of the candidate pool, so the
    absolute level of a device class cancels and only the relative energy profile
    across owners -- which is what a selector can act on -- enters the cost. The
    absolute levels are reported separately in the energy profile table.
    """
    energies = [energy_joules(o, coeff, dim, payload) for o in owners]
    reference = float(np.median(energies)) or 1.0
    return [
        dataclasses.replace(o, cost=o.cost + weight * (e / reference))
        for o, e in zip(owners, energies)
    ]


def perturb(coeff: dict[str, float], band: float, rng: random.Random) -> dict[str, float]:
    log_band = math.log(band)
    return {k: v * math.exp(rng.uniform(-log_band, log_band)) for k, v in coeff.items()}


def jaccard(a: set[int], b: set[int]) -> float:
    if not a and not b:
        return 1.0
    return len(a & b) / max(1, len(a | b))


def rank_corr(a: list[float], b: list[float]) -> float:
    if kendalltau is None or len(a) < 3:
        return float("nan")
    tau = kendalltau(a, b).statistic
    return float(tau) if tau == tau else float("nan")


def run(args: argparse.Namespace) -> tuple[list[dict], list[dict]]:
    targs = argparse.Namespace(
        data_root=args.data_root, seed=args.seed, sensors=args.sensors, train_rows=140,
        val_rows=45, test_rows=45, max_selected=args.max_selected, runs=args.runs,
        dp_traffic=False, dp_mode="output", dp_epsilon=2.0, dp_delta=1e-5,
        dp_clip=3.0, dp_y_clip=3.0, dp_ridge_lambda=1.0,
    )
    scenario = traffic.SCENARIOS[args.scenario]
    profile_rows: list[dict] = []
    sweep_rows: list[dict] = []

    for name in [d.strip() for d in args.datasets.split(",") if d.strip()]:
        paths = traffic.ensure_dataset(name, Path(targs.data_root))
        base_rng = random.Random(targs.seed + sum(ord(c) for c in name))
        base_owners = traffic.build_owners(name, paths, targs, base_rng)
        losses = local_losses(base_owners)
        dim = base_owners[0].train_x.shape[1]
        y_all = np.concatenate([o.test_y for o in base_owners])
        mae_prior = float(np.abs(y_all - float(np.median(np.concatenate([o.train_y for o in base_owners])))).mean())
        ctx = ps.Ctx(
            privacy_bound=float(scenario["privacy"]), budget=float(scenario["budget"]),
            deadline=float(scenario["deadline"]), max_selected=targs.max_selected,
            weight_privacy=TRAFFIC_WEIGHTS[0], weight_cost=TRAFFIC_WEIGHTS[1], weight_latency=TRAFFIC_WEIGHTS[2],
        )

        for run_id in range(targs.runs):
            owners, _ = traffic.materialize_owners(base_owners, name, args.scenario, scenario, run_id, targs, None)

            for payload in [p.strip() for p in args.payloads.split(",") if p.strip()]:
              for cls, coeff in DEVICE_CLASSES.items():
                nominal_owners = with_energy(owners, coeff, dim, args.energy_weight, payload)
                nominal_cands = traffic_candidates(nominal_owners, losses)
                nominal_sel = ps.privet_adaptive(nominal_cands, ctx)
                nominal_ids = {c.idx for c in nominal_sel}
                nominal_scores = [ps.privet_adaptive_factory(ctx)(c, []) for c in nominal_cands]
                picked = [nominal_owners[c.idx] for c in nominal_sel]
                res = traffic.evaluate(name, args.scenario, run_id, "PRIVET-A", picked, nominal_owners, targs)
                nominal_uav = unified_metrics(
                    skill_score(res.mae, mae_prior), res.query_success, res.avg_trust, res.privacy, res.cost,
                    max((o.latency for o in picked), default=0.0), ctx.privacy_bound, ctx.budget, ctx.deadline,
                )["uav"]
                energies = [energy_joules(o, coeff, dim, payload) * 1e3 for o in owners]
                profile_rows.append(
                    {
                        "dataset": name, "run": run_id, "device_class": cls, "payload": payload,
                        "energy_mj_mean": float(np.mean(energies)),
                        "energy_mj_selected": float(np.mean([energy_joules(o, coeff, dim, payload) * 1e3 for o in picked])) if picked else 0.0,
                        "tx_share": float(np.mean([coeff["e_tx"] * contribution_bits(o, dim, payload)[0] / max(energy_joules(o, coeff, dim, payload), 1e-18) for o in owners])),
                        "idle_share": float(np.mean([coeff["e_idle"] * o.latency * ROUND_SECONDS / max(energy_joules(o, coeff, dim, payload), 1e-18) for o in owners])),
                        "cpu_share": float(np.mean([coeff["e_cpu"] * contribution_bits(o, dim, payload)[2] / max(energy_joules(o, coeff, dim, payload), 1e-18) for o in owners])),
                        "selected": len(picked), "uav": nominal_uav,
                    }
                )

                rng = random.Random(targs.seed * 4409 + run_id * 71 + sum(ord(c) for c in cls))
                for trial in range(args.trials):
                    noisy = perturb(coeff, args.band, rng)
                    noisy_owners = with_energy(owners, noisy, dim, args.energy_weight, payload)
                    noisy_cands = traffic_candidates(noisy_owners, losses)
                    noisy_sel = ps.privet_adaptive(noisy_cands, ctx)
                    noisy_ids = {c.idx for c in noisy_sel}
                    noisy_scores = [ps.privet_adaptive_factory(ctx)(c, []) for c in noisy_cands]
                    picked_noisy = [nominal_owners[c.idx] for c in noisy_sel]
                    res_n = traffic.evaluate(name, args.scenario, run_id, "PRIVET-A", picked_noisy, nominal_owners, targs)
                    uav_n = unified_metrics(
                        skill_score(res_n.mae, mae_prior), res_n.query_success, res_n.avg_trust, res_n.privacy, res_n.cost,
                        max((o.latency for o in picked_noisy), default=0.0), ctx.privacy_bound, ctx.budget, ctx.deadline,
                    )["uav"]
                    sweep_rows.append(
                        {
                            "dataset": name, "run": run_id, "device_class": cls, "payload": payload, "trial": trial,
                            "mode": "coefficient_noise", "band": args.band,
                            "jaccard": jaccard(nominal_ids, noisy_ids),
                            "kendall_tau": rank_corr(nominal_scores, noisy_scores),
                            "uav_nominal": nominal_uav, "uav_perturbed": uav_n,
                            "uav_delta": uav_n - nominal_uav,
                        }
                    )

                for other, other_coeff in DEVICE_CLASSES.items():
                    if other == cls:
                        continue
                    mis_owners = with_energy(owners, other_coeff, dim, args.energy_weight, payload)
                    mis_cands = traffic_candidates(mis_owners, losses)
                    mis_sel = ps.privet_adaptive(mis_cands, ctx)
                    picked_mis = [nominal_owners[c.idx] for c in mis_sel]
                    res_m = traffic.evaluate(name, args.scenario, run_id, "PRIVET-A", picked_mis, nominal_owners, targs)
                    uav_m = unified_metrics(
                        skill_score(res_m.mae, mae_prior), res_m.query_success, res_m.avg_trust, res_m.privacy, res_m.cost,
                        max((o.latency for o in picked_mis), default=0.0), ctx.privacy_bound, ctx.budget, ctx.deadline,
                    )["uav"]
                    sweep_rows.append(
                        {
                            "dataset": name, "run": run_id, "device_class": cls, "payload": payload, "trial": -1,
                            "mode": f"mismatch_{other}", "band": float("nan"),
                            "jaccard": jaccard(nominal_ids, {c.idx for c in mis_sel}),
                            "kendall_tau": rank_corr(nominal_scores, [ps.privet_adaptive_factory(ctx)(c, []) for c in mis_cands]),
                            "uav_nominal": nominal_uav, "uav_perturbed": uav_m,
                            "uav_delta": uav_m - nominal_uav,
                        }
                    )
    return profile_rows, sweep_rows


def write_csv(path: str, rows: list[dict]) -> None:
    if not rows:
        return
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(rows[0].keys()))
        writer.writeheader()
        writer.writerows(rows)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--datasets", default="METR-LA,PEMS-BAY")
    parser.add_argument("--data-root", default="data/raw/traffic")
    parser.add_argument("--seed", type=int, default=41)
    parser.add_argument("--runs", type=int, default=8)
    parser.add_argument("--sensors", type=int, default=60)
    parser.add_argument("--max-selected", type=int, default=16)
    parser.add_argument("--scenario", default="iot_network")
    parser.add_argument("--trials", type=int, default=25)
    parser.add_argument("--payloads", default="coefficient_release,centroid_release")
    parser.add_argument("--band", type=float, default=3.0, help="log-uniform perturbation band (1/band .. band)")
    parser.add_argument("--energy-weight", type=float, default=0.30, help="cost units charged per unit of median-normalized energy")
    parser.add_argument("--profile-out", default="results/energy/energy_profile.csv")
    parser.add_argument("--out", default="results/energy/energy_sensitivity.csv")
    args = parser.parse_args()
    profile_rows, sweep_rows = run(args)
    write_csv(args.profile_out, profile_rows)
    write_csv(args.out, sweep_rows)
    print(f"wrote {len(profile_rows)} profile rows to {args.profile_out}")
    print(f"wrote {len(sweep_rows)} sensitivity rows to {args.out}")


if __name__ == "__main__":
    main()
