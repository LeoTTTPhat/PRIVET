#!/usr/bin/env python3
"""Group-privacy accounting and cost measurement for DP traffic forecasting.

The record-level guarantee of the output-perturbed ridge forecaster protects a
single 13-step traffic window. Two coarser units matter in deployment:

* one raw 5-minute speed reading, which appears in up to ``W = 13`` windows
  (12 lags plus the one-step target), and
* one sensor owner's full history, which is ``n_i`` windows.

Both require group privacy. This script (i) reports the analytic group-privacy
cost under three accountants -- linear sensitivity scaling, the black-box
(eps, delta) group bound, and zCDP -- and (ii) measures the empirical
forecasting cost of buying an owner-level guarantee, comparing naive group
privacy against an owner-level clipped model-averaging mechanism whose noise
does not scale with the number of windows.

Example:
    python3 scripts/run_group_privacy.py --datasets METR-LA,PEMS-BAY --runs 8
"""

from __future__ import annotations

import argparse
import csv
import math
import os
import random
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import privet_selectors as ps
import run_traffic_experiment as traffic
from run_sota_baselines import TRAFFIC_WEIGHTS, local_losses, traffic_candidates


def gaussian_epsilon(sensitivity: float, sigma: float, delta: float) -> float:
    """Classical Gaussian-mechanism epsilon for a given sensitivity and sigma."""
    if sigma <= 0:
        return float("inf")
    return sensitivity * math.sqrt(2.0 * math.log(1.25 / delta)) / sigma


def gaussian_sigma(sensitivity: float, epsilon: float, delta: float) -> float:
    return sensitivity * math.sqrt(2.0 * math.log(1.25 / delta)) / max(epsilon, 1e-12)


def output_ridge_components(
    x: np.ndarray,
    y: np.ndarray,
    clip: float,
    y_clip: float,
    lam: float,
    scaler: tuple[np.ndarray, np.ndarray] | None = None,
    y_scaler: tuple[float, float] | None = None,
) -> dict:
    """Deterministic part of the output-perturbed ridge release.

    Factored out of ``run_traffic_experiment.fit_dp_output_ridge`` so that a
    single fit can be reused across many privacy levels and noise draws; the
    arithmetic is identical.
    """
    if scaler is None:
        mu = x.mean(axis=0)
        sigma = x.std(axis=0)
        sigma[sigma == 0] = 1.0
    else:
        mu, sigma = scaler
    z = (x - mu) / sigma
    norms = np.linalg.norm(z, axis=1, keepdims=True)
    z = z * np.minimum(1.0, clip / np.maximum(norms, 1e-12))
    z = np.c_[np.ones(len(z)), z]
    if y_scaler is None:
        y_mu = float(y.mean())
        y_sigma = float(y.std()) or 1.0
    else:
        y_mu, y_sigma = y_scaler
    y_norm = np.clip((y - y_mu) / y_sigma, -y_clip, y_clip)
    eye = np.eye(z.shape[1])
    eye[0, 0] = 0.0
    beta = np.linalg.pinv(z.T @ z + lam * len(z) * eye) @ z.T @ y_norm
    sensitivity = 2.0 * y_clip * math.sqrt(1.0 + clip**2) / max(lam * len(z), 1e-9)
    return {
        "beta": beta,
        "mu": mu,
        "sigma": sigma,
        "y_mu": y_mu,
        "y_sigma": y_sigma,
        "sensitivity": sensitivity,
    }


def release_model(comp: dict, noise: np.ndarray) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    beta = (comp["beta"] + noise) * comp["y_sigma"]
    beta = beta.copy()
    beta[0] += comp["y_mu"]
    return beta, np.r_[0.0, comp["mu"]], np.r_[1.0, comp["sigma"]]


def owner_level_components(
    owners: list,
    clip: float,
    y_clip: float,
    gamma: float,
    lam: float,
    scaler: tuple[np.ndarray, np.ndarray],
) -> dict:
    """Clipped per-owner model average; sensitivity is owner-level by construction."""
    mu, sigma_x = scaler
    betas, y_mus, y_sigmas = [], [], []
    for o in owners:
        z = (o.train_x - mu) / sigma_x
        norms = np.linalg.norm(z, axis=1, keepdims=True)
        z = z * np.minimum(1.0, clip / np.maximum(norms, 1e-12))
        z = np.c_[np.ones(len(z)), z]
        y_mu = float(o.train_y.mean())
        y_sigma = float(o.train_y.std()) or 1.0
        y_norm = np.clip((o.train_y - y_mu) / y_sigma, -y_clip, y_clip)
        eye = np.eye(z.shape[1])
        eye[0, 0] = 0.0
        beta = np.linalg.pinv(z.T @ z + lam * len(z) * eye) @ z.T @ y_norm
        norm = float(np.linalg.norm(beta))
        if norm > gamma:
            beta = beta * (gamma / norm)
        betas.append(beta)
        y_mus.append(y_mu)
        y_sigmas.append(y_sigma)
    return {
        "beta": np.mean(np.vstack(betas), axis=0),
        "mu": mu,
        "sigma": sigma_x,
        "y_mu": float(np.mean(y_mus)),
        "y_sigma": float(np.mean(y_sigmas)),
        "sensitivity": 2.0 * gamma / max(len(owners), 1),
    }


def zcdp_epsilon(rho: float, delta: float) -> float:
    return rho + 2.0 * math.sqrt(max(rho, 0.0) * math.log(1.0 / delta))


def accounting_rows(eps_record: float, delta: float, groups: list[int]) -> list[dict]:
    """Analytic group-privacy cost for a record-level (eps, delta) release."""
    rows = []
    # A unit-sensitivity Gaussian release with record-level epsilon eps_record
    # has sigma = sqrt(2 ln(1.25/delta)) / eps_record and rho = 1 / (2 sigma^2).
    sigma = gaussian_sigma(1.0, eps_record, delta)
    rho_record = 1.0 / (2.0 * sigma**2)
    for k in groups:
        eps_linear = k * eps_record
        # Black-box group privacy for (eps, delta)-DP.
        log_delta_blackbox = math.log(delta) + math.log(k) + (k - 1) * eps_record
        delta_blackbox = math.exp(log_delta_blackbox) if log_delta_blackbox < 300 else float("inf")
        # zCDP group privacy: rho_k = k^2 rho_1.
        rho_group = (k**2) * rho_record
        eps_zcdp = zcdp_epsilon(rho_group, delta)
        rows.append(
            {
                "eps_record": eps_record,
                "delta": delta,
                "group_size": k,
                "eps_linear_sensitivity": eps_linear,
                "delta_blackbox": min(delta_blackbox, 1.0),
                "log10_delta_blackbox": log_delta_blackbox / math.log(10.0),
                "rho_record": rho_record,
                "rho_group": rho_group,
                "eps_zcdp": eps_zcdp,
            }
        )
    return rows


def run(args: argparse.Namespace) -> tuple[list[dict], list[dict]]:
    delta = args.delta
    windows_per_reading = 13  # 12 lag features + one-step-ahead target
    account = []
    for eps_record in [float(x) for x in args.record_epsilons.split(",")]:
        account.extend(accounting_rows(eps_record, delta, [1, windows_per_reading, args.train_rows]))

    targs = argparse.Namespace(
        data_root=args.data_root,
        seed=args.seed,
        sensors=args.sensors,
        train_rows=args.train_rows,
        val_rows=45,
        test_rows=45,
        max_selected=args.max_selected,
        runs=args.runs,
        dp_traffic=True,
        dp_mode="output",
        dp_epsilon=2.0,
        dp_delta=delta,
        dp_clip=3.0,
        dp_y_clip=3.0,
        dp_ridge_lambda=1.0,
    )

    rows: list[dict] = []
    for name in [d.strip() for d in args.datasets.split(",") if d.strip()]:
        paths = traffic.ensure_dataset(name, Path(targs.data_root))
        base_rng = random.Random(targs.seed + sum(ord(c) for c in name))
        base_owners = traffic.build_owners(name, paths, targs, base_rng)
        losses = local_losses(base_owners)
        scenario = traffic.SCENARIOS["main"]
        # Public calibration statistics: computed once from a held-out calibration
        # slice of the sensor pool that the queries never select from, so the
        # standardizer is not a data-dependent release of the answering set.
        calib = base_owners[: max(4, len(base_owners) // 5)]
        query_pool = base_owners[max(4, len(base_owners) // 5):]
        pool_x = np.vstack([o.train_x for o in calib])
        pool_y = np.concatenate([o.train_y for o in calib])
        scaler_mu = pool_x.mean(axis=0)
        scaler_sigma = pool_x.std(axis=0)
        scaler_sigma[scaler_sigma == 0] = 1.0
        public_y = (float(pool_y.mean()), float(pool_y.std()) or 1.0)

        for run_id in range(targs.runs):
            owners, _ = traffic.materialize_owners(query_pool, name, "main", scenario, run_id, targs, None)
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
            chosen = ps.privet(cands, ctx)
            selected = [owners[c.idx] for c in chosen]
            if not selected:
                continue
            x = np.vstack([o.train_x for o in selected])
            y = np.concatenate([o.train_y for o in selected])
            xt = np.vstack([o.test_x for o in owners])
            yt = np.concatenate([o.test_y for o in owners])
            n_rows = len(y)
            windows_per_owner = int(np.median([len(o.train_y) for o in selected]))

            def record(mechanism: str, unit: str, eps_unit: float, eps_record_equiv: float, mae_mean: float, mae_sd: float) -> None:
                rows.append(
                    {
                        "dataset": name,
                        "run": run_id,
                        "mechanism": mechanism,
                        "privacy_unit": unit,
                        "epsilon_unit": eps_unit,
                        "epsilon_record": eps_record_equiv,
                        "selected": len(selected),
                        "train_rows": n_rows,
                        "windows_per_owner": windows_per_owner,
                        "mae": mae_mean,
                        "mae_sd": mae_sd,
                    }
                )

            base_seed = targs.seed * 1_000_003 + run_id * 9_973 + sum(ord(c) for c in name)
            noise_rng = np.random.default_rng(base_seed)
            repeats = args.dp_repeats

            model = traffic.fit_ridge(x, y)
            record("non_private", "none", float("inf"), float("inf"), traffic.mae(yt, traffic.predict(model, xt)), 0.0)

            pooled = output_ridge_components(
                x, y, targs.dp_clip, targs.dp_y_clip, targs.dp_ridge_lambda,
                scaler=(scaler_mu, scaler_sigma) if args.public_scaler else None,
                y_scaler=public_y if args.public_scaler else None,
            )
            gammas = [float(g) for g in args.gamma_list.split(",")] if args.gamma_list else [args.gamma]
            owner_comps = {
                g: owner_level_components(
                    selected, targs.dp_clip, targs.dp_y_clip, g, targs.dp_ridge_lambda, (scaler_mu, scaler_sigma)
                )
                for g in gammas
            }
            owner_comp = owner_comps[args.gamma]

            def averaged_mae(comp: dict, epsilon: float) -> tuple[float, float]:
                scale = gaussian_sigma(comp["sensitivity"], epsilon, delta)
                maes = []
                for _ in range(repeats):
                    noise = noise_rng.normal(0.0, scale, size=comp["beta"].shape)
                    maes.append(traffic.mae(yt, traffic.predict(release_model(comp, noise), xt)))
                return float(np.mean(maes)), float(np.std(maes))

            for eps_record in [float(v) for v in args.record_epsilons.split(",")]:
                m, sd = averaged_mae(pooled, eps_record)
                record("record_dp", "window", eps_record, eps_record, m, sd)

            zero = np.zeros_like(owner_comp["beta"])
            record(
                "owner_level_avg_noiseless", "owner", float("inf"), float("nan"),
                traffic.mae(yt, traffic.predict(release_model(owner_comp, zero), xt)), 0.0,
            )

            for eps_owner in [float(v) for v in args.owner_epsilons.split(",")]:
                eps_rec_equiv = eps_owner / max(windows_per_owner, 1)
                m, sd = averaged_mae(pooled, eps_rec_equiv)
                record("group_privacy_naive", "owner", eps_owner, eps_rec_equiv, m, sd)

                for g, comp in owner_comps.items():
                    m, sd = averaged_mae(comp, eps_owner)
                    label = "owner_level_avg" if g == args.gamma else f"owner_level_avg_gamma{g:g}"
                    record(label, "owner", eps_owner, float("nan"), m, sd)

                eps_reading = eps_owner / windows_per_reading
                m, sd = averaged_mae(pooled, eps_reading)
                record("group_privacy_reading", "reading", eps_owner, eps_reading, m, sd)
    return account, rows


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
    parser.add_argument("--train-rows", type=int, default=140)
    parser.add_argument("--max-selected", type=int, default=16)
    parser.add_argument("--delta", type=float, default=1e-5)
    parser.add_argument("--gamma", type=float, default=1.0, help="per-owner coefficient clipping norm")
    parser.add_argument("--dp-repeats", type=int, default=20, help="noise draws averaged per privacy level")
    parser.add_argument("--gamma-list", default="", help="sweep of per-owner clipping norms")
    parser.add_argument("--public-scaler", action="store_true",
                        help="standardize the record-level release with public calibration statistics")
    parser.add_argument("--record-epsilons", default="0.5,1.0,2.0,4.0,8.0")
    parser.add_argument("--owner-epsilons", default="1.0,2.0,4.0,8.0")
    parser.add_argument("--account-out", default="results/privacy/group_privacy_accounting.csv")
    parser.add_argument("--out", default="results/privacy/group_privacy_cost.csv")
    args = parser.parse_args()
    account, rows = run(args)
    write_csv(args.account_out, account)
    write_csv(args.out, rows)
    print(f"wrote {len(account)} accounting rows to {args.account_out}")
    print(f"wrote {len(rows)} measurement rows to {args.out}")


if __name__ == "__main__":
    main()
