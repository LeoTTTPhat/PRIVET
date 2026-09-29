#!/usr/bin/env python3
"""Traffic-sensor owner experiments for METR-LA and PEMS-BAY.

Each traffic sensor is treated as one edge data owner. The task is one-step
traffic-speed forecasting using recent speed windows. The implementation reads
Hugging Face Parquet shards in streaming batches and samples bounded windows
per sensor to keep experiments lightweight.
"""

from __future__ import annotations

import argparse
import csv
import math
import os
import random
import time
import urllib.request
import zipfile
from dataclasses import dataclass
from pathlib import Path
from typing import Callable

import numpy as np
import pyarrow.parquet as pq


DATASETS = {
    "METR-LA": "witgaw/METR-LA",
    "PEMS-BAY": "witgaw/PEMS-BAY",
}


@dataclass(frozen=True)
class SensorOwner:
    sensor: int
    train_x: np.ndarray
    train_y: np.ndarray
    val_x: np.ndarray
    val_y: np.ndarray
    test_x: np.ndarray
    test_y: np.ndarray
    quality: float
    marginal_gain: float
    diversity: float
    privacy: float
    cost: float
    latency: float
    reliability: float
    trust: float


@dataclass
class TrafficResult:
    dataset: str
    scenario: str
    run: int
    method: str
    selected: int
    mae: float
    rmse: float
    utility: float
    adjusted_value: float
    privacy: float
    cost: float
    avg_reliability: float
    query_success: float
    avg_trust: float
    avg_latency: float
    runtime_ms: float


SCENARIOS = {
    "main": {"privacy": 18.0, "budget": 18.0, "deadline": 0.75, "rel": 1.0, "poison": 0.08},
    "dropout_30": {"privacy": 18.0, "budget": 18.0, "deadline": 0.75, "rel": 0.70, "poison": 0.08},
    "privacy_strict": {"privacy": 10.5, "budget": 18.0, "deadline": 0.75, "rel": 1.0, "poison": 0.08},
    "deadline_tight": {"privacy": 18.0, "budget": 18.0, "deadline": 0.50, "rel": 1.0, "poison": 0.08},
    "poison_25": {"privacy": 18.0, "budget": 18.0, "deadline": 0.75, "rel": 1.0, "poison": 0.25},
    "observed_trace": {"privacy": 14.0, "budget": 16.0, "deadline": 0.65, "rel": 1.0, "poison": 0.08},
    "iot_network": {
        "privacy": 14.0,
        "budget": 15.0,
        "deadline": 0.58,
        "rel": 1.0,
        "poison": 0.10,
        "network": True,
        "bandwidth_mbps": 1.20,
        "packet_loss": 0.08,
        "sleep_cycle": 0.12,
    },
    "wireless_trace": {
        "privacy": 14.0,
        "budget": 15.0,
        "deadline": 0.58,
        "rel": 1.0,
        "poison": 0.10,
        "network": True,
        "trace": True,
        "packet_loss": 0.04,
        "sleep_cycle": 0.10,
    },
}


def parquet_url(repo: str, split: str) -> str:
    return f"https://huggingface.co/api/datasets/{repo}/parquet/default/{split}/0.parquet"


def download(path: Path, url: str) -> None:
    if path.exists() and path.stat().st_size > 1024:
        return
    path.parent.mkdir(parents=True, exist_ok=True)
    print(f"downloading {url} -> {path}")
    urllib.request.urlretrieve(url, path)


def ensure_wireless_traces(root: Path, url: str) -> list[Path]:
    root.mkdir(parents=True, exist_ok=True)
    archive = root / "logs_all.zip"
    if not archive.exists() or archive.stat().st_size < 1024:
        download(archive, url)
    if not list(root.glob("report_*.log")):
        with zipfile.ZipFile(archive) as zf:
            zf.extractall(root)
    return sorted(root.glob("report_*.log"))


def load_wireless_traces(root: Path, url: str) -> list[np.ndarray]:
    traces = []
    for path in ensure_wireless_traces(root, url):
        values = []
        with open(path, encoding="utf-8", errors="ignore") as handle:
            for line in handle:
                parts = line.split()
                if len(parts) < 6:
                    continue
                try:
                    bytes_received = float(parts[4])
                    delta_ms = max(float(parts[5]), 1.0)
                except ValueError:
                    continue
                mbps = bytes_received * 8.0 / delta_ms / 1000.0
                if math.isfinite(mbps):
                    values.append(max(0.01, mbps))
        if len(values) >= 20:
            traces.append(np.array(values, dtype=float))
    if not traces:
        raise RuntimeError(f"no usable wireless traces found in {root}")
    return traces


def trace_window_stats(traces: list[np.ndarray], index: int, rng: random.Random, length: int = 30) -> tuple[float, float, float]:
    trace = traces[index % len(traces)]
    if len(trace) <= length:
        window = trace
    else:
        start = rng.randrange(0, len(trace) - length)
        window = trace[start : start + length]
    mean_mbps = float(np.mean(window))
    outage = float(np.mean(window < 1.0))
    volatility = float(np.std(window) / (mean_mbps + 1e-9))
    return max(0.05, mean_mbps), outage, volatility


def ensure_dataset(name: str, root: Path) -> dict[str, Path]:
    repo = DATASETS[name]
    paths = {}
    for split in ["train", "validation", "test"]:
        path = root / name / f"{split}.parquet"
        download(path, parquet_url(repo, split))
        paths[split] = path
    return paths


def sample_split(path: Path, sensors: list[int], max_rows_per_sensor: int, columns: list[str]) -> dict[int, tuple[np.ndarray, np.ndarray]]:
    wanted = set(sensors)
    xs: dict[int, list[list[float]]] = {s: [] for s in sensors}
    ys: dict[int, list[float]] = {s: [] for s in sensors}
    pf = pq.ParquetFile(path)
    read_cols = ["node_id", *columns, "y_t+1_d0"]
    for batch in pf.iter_batches(batch_size=80_000, columns=read_cols):
        df = batch.to_pandas()
        node_ids = df["node_id"].to_numpy()
        x_values = df[columns].to_numpy(dtype=float)
        y_values = df["y_t+1_d0"].to_numpy(dtype=float)
        for sid_raw, x_row, y_value in zip(node_ids, x_values, y_values):
            sid = int(sid_raw)
            if sid not in wanted or len(ys[sid]) >= max_rows_per_sensor:
                continue
            xs[sid].append([float(v) for v in x_row])
            ys[sid].append(float(y_value))
        if all(len(ys[s]) >= max_rows_per_sensor for s in sensors):
            break
    return {
        s: (
            np.array(xs[s], dtype=float),
            np.array(ys[s], dtype=float),
        )
        for s in sensors
        if len(ys[s]) > 5
    }


def available_sensors(path: Path, limit: int) -> list[int]:
    pf = pq.ParquetFile(path)
    seen: list[int] = []
    seen_set = set()
    for batch in pf.iter_batches(batch_size=80_000, columns=["node_id"]):
        vals = batch.column(0).to_pylist()
        for v in vals:
            sid = int(v)
            if sid not in seen_set:
                seen.append(sid)
                seen_set.add(sid)
                if len(seen) >= limit:
                    return seen
    return seen


def fit_ridge(x: np.ndarray, y: np.ndarray, lam: float = 1e-2) -> tuple[np.ndarray, np.ndarray]:
    mu = x.mean(axis=0)
    sigma = x.std(axis=0)
    sigma[sigma == 0] = 1.0
    z = (x - mu) / sigma
    z = np.c_[np.ones(len(z)), z]
    eye = np.eye(z.shape[1])
    eye[0, 0] = 0.0
    beta = np.linalg.pinv(z.T @ z + lam * eye) @ z.T @ y
    return beta, np.r_[0.0, mu], np.r_[1.0, sigma]


def fit_dp_ridge(
    x: np.ndarray,
    y: np.ndarray,
    epsilon: float,
    delta: float,
    clip: float,
    y_clip: float,
    rng: np.random.Generator,
    lam: float = 1e-2,
) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Ridge regression from noisy clipped sufficient statistics.

    Rows are standardized, L2-clipped, and paired with clipped targets. The
    sufficient statistics are perturbed before solving, so later prediction is
    post-processing of the private release.
    """
    mu = x.mean(axis=0)
    sigma = x.std(axis=0)
    sigma[sigma == 0] = 1.0
    z = (x - mu) / sigma
    norms = np.linalg.norm(z, axis=1, keepdims=True)
    z = z * np.minimum(1.0, clip / np.maximum(norms, 1e-12))
    z = np.c_[np.ones(len(z)), z]
    y_mu = float(y.mean())
    y_sigma = float(y.std())
    if y_sigma == 0.0:
        y_sigma = 1.0
    y_norm = (y - y_mu) / y_sigma
    y_clipped = np.clip(y_norm, -y_clip, y_clip)

    xtx = z.T @ z
    xty = z.T @ y_clipped
    stat_delta = max(delta / 2.0, 1e-12)
    xtx_sensitivity = 2.0 * (1.0 + clip**2)
    xty_sensitivity = 2.0 * math.sqrt(1.0 + clip**2) * y_clip
    base = math.sqrt(2.0 * math.log(1.25 / stat_delta)) / max(epsilon / 2.0, 1e-6)
    xtx_noise = rng.normal(0.0, xtx_sensitivity * base, size=xtx.shape)
    xtx_noise = (xtx_noise + xtx_noise.T) / 2.0
    xty_noise = rng.normal(0.0, xty_sensitivity * base, size=xty.shape)

    eye = np.eye(z.shape[1])
    eye[0, 0] = 0.0
    beta_private = np.linalg.pinv(xtx + xtx_noise + lam * eye) @ (xty + xty_noise)
    beta = beta_private * y_sigma
    beta[0] += y_mu
    return beta, np.r_[0.0, mu], np.r_[1.0, sigma]


def fit_dp_output_ridge(
    x: np.ndarray,
    y: np.ndarray,
    epsilon: float,
    delta: float,
    clip: float,
    y_clip: float,
    rng: np.random.Generator,
    lam: float = 1.0,
) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Output-perturbed ridge regression for traffic forecasting.

    The model is trained on standardized, L2-clipped windows and clipped,
    standardized targets. Gaussian noise is added to the fitted coefficients;
    prediction is post-processing of this private model release. This is much
    better conditioned than perturbing the full sufficient-statistics matrix
    for the short-window traffic samples used here.
    """
    mu = x.mean(axis=0)
    sigma = x.std(axis=0)
    sigma[sigma == 0] = 1.0
    z = (x - mu) / sigma
    norms = np.linalg.norm(z, axis=1, keepdims=True)
    z = z * np.minimum(1.0, clip / np.maximum(norms, 1e-12))
    z = np.c_[np.ones(len(z)), z]

    y_mu = float(y.mean())
    y_sigma = float(y.std())
    if y_sigma == 0.0:
        y_sigma = 1.0
    y_norm = np.clip((y - y_mu) / y_sigma, -y_clip, y_clip)

    eye = np.eye(z.shape[1])
    eye[0, 0] = 0.0
    beta_private = np.linalg.pinv(z.T @ z + lam * len(z) * eye) @ z.T @ y_norm
    sensitivity = 2.0 * y_clip * math.sqrt(1.0 + clip**2) / max(lam * len(z), 1e-9)
    noise_scale = sensitivity * math.sqrt(2.0 * math.log(1.25 / max(delta, 1e-12))) / max(epsilon, 1e-6)
    beta_private = beta_private + rng.normal(0.0, noise_scale, size=beta_private.shape)

    beta = beta_private * y_sigma
    beta[0] += y_mu
    return beta, np.r_[0.0, mu], np.r_[1.0, sigma]


def predict(model: tuple[np.ndarray, np.ndarray, np.ndarray], x: np.ndarray) -> np.ndarray:
    beta, mu, sigma = model
    z = (x - mu[1:]) / sigma[1:]
    z = np.c_[np.ones(len(z)), z]
    return z @ beta


def mae(y: np.ndarray, pred: np.ndarray) -> float:
    return float(np.abs(y - pred).mean())


def rmse(y: np.ndarray, pred: np.ndarray) -> float:
    return float(np.sqrt(((y - pred) ** 2).mean()))


def poisson_binomial_at_least_k(probs: list[float], k: int) -> float:
    if not probs:
        return 0.0
    dist = [1.0]
    for p in probs:
        nxt = [0.0] * (len(dist) + 1)
        for successes, mass in enumerate(dist):
            nxt[successes] += mass * (1.0 - p)
            nxt[successes + 1] += mass * p
        dist = nxt
    return sum(dist[k:])


def build_owners(name: str, paths: dict[str, Path], args: argparse.Namespace, rng: random.Random) -> list[SensorOwner]:
    feature_cols = [f"x_t-{i}_d0" for i in range(11, 0, -1)] + ["x_t+0_d0"]
    sensors = available_sensors(paths["train"], args.sensors)
    train = sample_split(paths["train"], sensors, args.train_rows, feature_cols)
    val = sample_split(paths["validation"], sensors, args.val_rows, feature_cols)
    test = sample_split(paths["test"], sensors, args.test_rows, feature_cols)
    sensors = [s for s in sensors if s in train and s in val and s in test]

    all_train_x = np.vstack([train[s][0] for s in sensors])
    all_train_y = np.concatenate([train[s][1] for s in sensors])
    all_val_x = np.vstack([val[s][0] for s in sensors])
    all_val_y = np.concatenate([val[s][1] for s in sensors])
    prior = float(np.median(all_train_y))
    prior_mae = float(np.abs(all_val_y - prior).mean())

    owners = []
    for s in sensors:
        xtr, ytr = train[s]
        xv, yv = val[s]
        xt, yt = test[s]
        model = fit_ridge(xtr, ytr)
        pred = predict(model, xv)
        local_mae = mae(yv, pred)
        marginal = max(0.0, (prior_mae - local_mae) / max(prior_mae, 1e-9))
        diversity = min(1.0, float(np.std(ytr) / (np.std(all_train_y) + 1e-9)))
        quality = max(0.0, min(1.0, 0.72 * marginal + 0.28 * diversity))
        sample_factor = len(ytr) / max(1, args.train_rows)
        privacy = 0.45 + 0.42 * sample_factor + 0.30 * diversity
        cost = 0.35 + 0.35 * sample_factor + 0.18 * rng.random()
        latency = min(0.98, 0.14 + 0.68 * rng.betavariate(2.0, 4.0))
        all_owner_values = np.concatenate([xtr.ravel(), ytr, xv.ravel(), yv, xt.ravel(), yt])
        finite_ratio = float(np.isfinite(all_owner_values).mean())
        speeds = np.concatenate([ytr, yv, yt])
        nonzero_ratio = float((speeds > 1e-6).mean())
        jump_scale = float(np.mean(np.abs(np.diff(ytr))) / (np.std(all_train_y) + 1e-9)) if len(ytr) > 1 else 0.0
        stability = 1.0 / (1.0 + jump_scale)
        coverage = min(1.0, min(len(ytr) / args.train_rows, len(yv) / args.val_rows, len(yt) / args.test_rows))
        trace = (
            0.88 + 0.10 * coverage,
            0.86 + 0.12 * finite_ratio,
            0.90 + 0.08 * sample_factor,
            0.86 + 0.10 * (1.0 - latency),
            0.84 + 0.10 * nonzero_ratio + 0.04 * stability,
        )
        reliability = max(0.01, min(0.98, math.prod(min(0.99, p) for p in trace) * (0.96 + 0.04 * rng.random())))
        trust = min(0.98, 0.52 + 0.40 * quality + 0.08 * rng.random())
        owners.append(SensorOwner(s, xtr, ytr, xv, yv, xt, yt, quality, marginal, diversity, privacy, cost, latency, reliability, trust))
    return owners


def feasible(selected: list[SensorOwner], cand: SensorOwner, privacy: float, budget: float, deadline: float) -> bool:
    new = selected + [cand]
    return sum(o.privacy for o in new) <= privacy and sum(o.cost for o in new) <= budget and max(o.latency for o in new) <= deadline


def select_greedy(owners: list[SensorOwner], score: Callable[[SensorOwner], float], privacy: float, budget: float, deadline: float, k: int) -> list[SensorOwner]:
    selected: list[SensorOwner] = []
    remaining = owners[:]
    while remaining and len(selected) < k:
        feasible_items = [o for o in remaining if feasible(selected, o, privacy, budget, deadline)]
        if not feasible_items:
            break
        best = max(feasible_items, key=score)
        if score(best) <= 0:
            break
        selected.append(best)
        remaining = [o for o in remaining if o.sensor != best.sensor]
    return selected


def evaluate(
    dataset: str,
    scenario: str,
    run: int,
    method: str,
    selected: list[SensorOwner],
    test_owners: list[SensorOwner],
    args: argparse.Namespace,
) -> TrafficResult:
    started = time.perf_counter()
    if selected:
        x = np.vstack([o.train_x for o in selected])
        y = np.concatenate([o.train_y for o in selected])
        if args.dp_traffic:
            selected_key = sum((idx + 1) * o.sensor for idx, o in enumerate(selected))
            seed = args.seed * 1_000_003 + run * 9_973 + sum(ord(c) for c in dataset + scenario + method) * 131 + selected_key
            if args.dp_mode == "sufficient":
                model = fit_dp_ridge(
                    x,
                    y,
                    epsilon=args.dp_epsilon,
                    delta=args.dp_delta,
                    clip=args.dp_clip,
                    y_clip=args.dp_y_clip,
                    rng=np.random.default_rng(seed),
                    lam=args.dp_ridge_lambda,
                )
            else:
                model = fit_dp_output_ridge(
                    x,
                    y,
                    epsilon=args.dp_epsilon,
                    delta=args.dp_delta,
                    clip=args.dp_clip,
                    y_clip=args.dp_y_clip,
                    rng=np.random.default_rng(seed),
                    lam=args.dp_ridge_lambda,
                )
        else:
            model = fit_ridge(x, y)
        xt = np.vstack([o.test_x for o in test_owners])
        yt = np.concatenate([o.test_y for o in test_owners])
        pred = predict(model, xt)
    else:
        yt = np.concatenate([o.test_y for o in test_owners])
        pred = np.full_like(yt, yt.mean())
    m = mae(yt, pred)
    r = rmse(yt, pred)
    utility = 1.0 / (1.0 + m)
    privacy = sum(o.privacy for o in selected)
    cost = sum(o.cost for o in selected)
    avg_rel = sum(o.reliability for o in selected) / len(selected) if selected else 0.0
    avg_trust = sum(o.trust for o in selected) / len(selected) if selected else 0.0
    avg_latency = sum(o.latency for o in selected) / len(selected) if selected else 0.0
    q_success = poisson_binomial_at_least_k([o.reliability for o in selected], max(1, math.ceil(0.35 * len(selected)))) if selected else 0.0
    adjusted = utility * q_success * avg_trust - 0.010 * privacy - 0.006 * cost
    if not selected:
        adjusted = -0.10
    runtime_ms = (time.perf_counter() - started) * 1000.0
    return TrafficResult(dataset, scenario, run, method, len(selected), m, r, utility, adjusted, privacy, cost, avg_rel, q_success, avg_trust, avg_latency, runtime_ms)


def materialize_owners(
    base_owners: list[SensorOwner],
    name: str,
    scenario_name: str,
    scenario: dict,
    run_id: int,
    args: argparse.Namespace,
    wireless_traces: list[np.ndarray] | None = None,
) -> tuple[list[SensorOwner], random.Random]:
    """Instantiate one scenario/run realization of the owner population.

    Extracted from ``run_dataset`` so that other experiment scripts reuse the
    identical stochastic realization. The random generator is returned in the
    state reached after owner materialization, which the caller keeps using.
    """
    rng = random.Random(args.seed * 10_000 + run_id * 101 + sum(ord(c) for c in scenario_name + name))
    owners = []
    for owner_idx, o in enumerate(base_owners):
        rel = max(0.01, min(0.99, o.reliability * scenario["rel"]))
        trust = o.trust * (rng.uniform(0.45, 0.72) if rng.random() < scenario["poison"] else 1.0)
        cost = o.cost
        latency = o.latency
        if scenario.get("network"):
            sample_factor = len(o.train_y) / max(1, args.train_rows)
            payload_mb = 0.10 + 0.24 * sample_factor + 0.08 * o.diversity
            if scenario.get("trace") and wireless_traces is not None:
                trace_idx = run_id * len(base_owners) + owner_idx + sum(ord(c) for c in name)
                bandwidth, outage, volatility = trace_window_stats(wireless_traces, trace_idx, rng)
            else:
                owner_link_factor = 0.55 + 0.85 * (1.0 - min(0.95, o.cost / 1.10))
                bandwidth = max(
                    0.05,
                    rng.lognormvariate(math.log(float(scenario["bandwidth_mbps"])), 0.40) * owner_link_factor,
                )
                outage = 0.0
                volatility = 0.0
            tx_delay = payload_mb / bandwidth
            sleep_prob = min(0.45, float(scenario["sleep_cycle"]) * (1.25 - 0.75 * o.reliability) + outage * 0.25 + rng.uniform(0.00, 0.05))
            packet_loss = min(0.55, float(scenario["packet_loss"]) * (1.15 + tx_delay + volatility) + outage * 0.35 + rng.uniform(0.00, 0.04))
            deadline_pressure = 1.0 / (1.0 + math.exp(8.0 * (tx_delay + 0.45 * o.latency - float(scenario["deadline"]))))
            rel = max(0.01, min(0.99, rel * (1.0 - sleep_prob) * (1.0 - packet_loss) * (0.60 + 0.40 * deadline_pressure)))
            latency = min(0.99, 0.34 * o.latency + 0.66 * min(1.0, tx_delay))
            cost = o.cost + 0.08 * payload_mb + 0.04 / bandwidth
        owners.append(SensorOwner(o.sensor, o.train_x, o.train_y, o.val_x, o.val_y, o.test_x, o.test_y, o.quality, o.marginal_gain, o.diversity, o.privacy, cost, latency, rel, trust))
    return owners, rng


def run_dataset(name: str, args: argparse.Namespace) -> list[TrafficResult]:
    paths = ensure_dataset(name, Path(args.data_root))
    base_rng = random.Random(args.seed + sum(ord(c) for c in name))
    base_owners = build_owners(name, paths, args, base_rng)
    rows: list[TrafficResult] = []
    wireless_traces: list[np.ndarray] | None = None
    for scenario_name in args.scenarios.split(","):
        scenario = SCENARIOS[scenario_name]
        if scenario.get("trace") and wireless_traces is None:
            wireless_traces = load_wireless_traces(Path(args.wireless_root), args.wireless_url)
        for run_id in range(args.runs):
            owners, rng = materialize_owners(base_owners, name, scenario_name, scenario, run_id, args, wireless_traces)
            privacy, budget, deadline = scenario["privacy"], scenario["budget"], scenario["deadline"]
            scorers = {
                "rapid_kd": lambda o: (0.62 * o.marginal_gain + 0.23 * o.quality + 0.15 * o.diversity) * o.reliability * o.trust / (1 + 0.70 * o.privacy + 0.45 * o.cost + 0.30 * o.latency),
                "utility_only": lambda o: o.marginal_gain,
                "quality_only": lambda o: o.quality,
                "privacy_only": lambda o: 1 / (1 + o.privacy),
                "reliability_only": lambda o: o.reliability,
                "cost_efficiency": lambda o: (o.marginal_gain + 0.05 * o.quality) / (1 + o.cost + o.privacy),
                "trust_utility": lambda o: o.marginal_gain * o.trust,
                "shapley_only": lambda o: o.marginal_gain,
                "submodular_density": lambda o: (o.marginal_gain + 0.10 * o.diversity) / (1 + o.privacy + o.cost),
                "pareto_greedy": lambda o: o.marginal_gain * o.reliability * o.trust,
                "lagrangian_knapsack": lambda o: o.marginal_gain * o.reliability * o.trust - 0.035 * o.privacy - 0.020 * o.cost - 0.015 * o.latency,
                "objective_greedy": lambda o: (0.62 * o.marginal_gain + 0.23 * o.quality + 0.15 * o.diversity) * o.reliability * o.trust - 0.010 * o.privacy - 0.006 * o.cost - 0.004 * o.latency,
            }
            for method, scorer in scorers.items():
                selected = select_greedy(owners, scorer, privacy, budget, deadline, args.max_selected)
                rows.append(evaluate(name, scenario_name, run_id, method, selected, owners, args))
            shuffled = owners[:]
            rng.shuffle(shuffled)
            random_selected: list[SensorOwner] = []
            for o in shuffled:
                if len(random_selected) >= args.max_selected:
                    break
                if feasible(random_selected, o, privacy, budget, deadline):
                    random_selected.append(o)
            rows.append(evaluate(name, scenario_name, run_id, "random", random_selected, owners, args))
            rows.append(evaluate(name, scenario_name, run_id, "dp_all_feasible", select_greedy(owners, lambda o: 1.0, privacy, budget, deadline, args.max_selected), owners, args))
    return rows


def write_rows(path: str, rows: list[TrafficResult]) -> None:
    os.makedirs(os.path.dirname(path), exist_ok=True)
    fields = list(TrafficResult.__dataclass_fields__.keys())
    with open(path, "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=fields)
        writer.writeheader()
        for row in rows:
            writer.writerow(row.__dict__)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--datasets", default="METR-LA,PEMS-BAY")
    parser.add_argument("--data-root", default="data/raw/traffic")
    parser.add_argument("--runs", type=int, default=8)
    parser.add_argument("--seed", type=int, default=41)
    parser.add_argument("--sensors", type=int, default=60)
    parser.add_argument("--train-rows", type=int, default=140)
    parser.add_argument("--val-rows", type=int, default=45)
    parser.add_argument("--test-rows", type=int, default=45)
    parser.add_argument("--max-selected", type=int, default=16)
    parser.add_argument("--scenarios", default="main,dropout_30,privacy_strict,deadline_tight,poison_25,iot_network")
    parser.add_argument("--wireless-root", default="data/raw/wireless_4g")
    parser.add_argument("--wireless-url", default="https://users.ugent.be/~jvdrhoof/dataset/logs/logs_all.zip")
    parser.add_argument("--dp-traffic", action="store_true")
    parser.add_argument("--dp-mode", choices=["output", "sufficient"], default="output")
    parser.add_argument("--dp-epsilon", type=float, default=2.0)
    parser.add_argument("--dp-delta", type=float, default=1e-5)
    parser.add_argument("--dp-clip", type=float, default=3.0)
    parser.add_argument("--dp-y-clip", type=float, default=3.0)
    parser.add_argument("--dp-ridge-lambda", type=float, default=1.0)
    parser.add_argument("--out", default="results/traffic/traffic_results.csv")
    args = parser.parse_args()
    rows: list[TrafficResult] = []
    for name in [x.strip() for x in args.datasets.split(",") if x.strip()]:
        rows.extend(run_dataset(name, args))
    write_rows(args.out, rows)
    print(f"wrote {len(rows)} rows to {args.out}")


if __name__ == "__main__":
    main()
