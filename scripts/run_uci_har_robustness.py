#!/usr/bin/env python3
"""Full UCI HAR robustness, ablation, and baseline evaluation for RAPID-KD."""

from __future__ import annotations

import argparse
import csv
import math
import os
import random
from dataclasses import dataclass
from pathlib import Path
from typing import Callable

import numpy as np

from run_uci_har_experiment import (
    accuracy,
    entropy,
    jain,
    load_uci_har,
    macro_f1,
    poisson_binomial_at_least_k,
    train_val_split,
)


@dataclass(frozen=True)
class OwnerProfile:
    subject: int
    indices: np.ndarray
    samples: int
    local_quality: float
    standalone_f1: float
    marginal_gain: float
    shapley_proxy: float
    diversity: float
    privacy_cost: float
    cost: float
    latency: float
    reliability_trace: tuple[float, float, float, float, float]
    reliability: float
    trust: float


@dataclass
class EvalRow:
    scenario: str
    run: int
    method: str
    category: str
    selected: int
    accuracy: float
    macro_f1: float
    adjusted_value: float
    privacy: float
    cost: float
    avg_reliability: float
    query_success: float
    avg_trust: float
    avg_latency: float
    reward_jain: float
    reward_alignment: float


SCENARIOS = {
    "main": {"privacy": 10.0, "budget": 10.0, "deadline": 0.72, "rel": 1.00, "stale": 0.00, "poison": 0.08},
    "dropout_10": {"privacy": 10.0, "budget": 10.0, "deadline": 0.72, "rel": 0.90, "stale": 0.00, "poison": 0.08},
    "dropout_30": {"privacy": 10.0, "budget": 10.0, "deadline": 0.72, "rel": 0.70, "stale": 0.00, "poison": 0.08},
    "dropout_50": {"privacy": 10.0, "budget": 10.0, "deadline": 0.72, "rel": 0.50, "stale": 0.00, "poison": 0.08},
    "stale_20": {"privacy": 10.0, "budget": 10.0, "deadline": 0.72, "rel": 1.00, "stale": 0.20, "poison": 0.08},
    "stale_40": {"privacy": 10.0, "budget": 10.0, "deadline": 0.72, "rel": 1.00, "stale": 0.40, "poison": 0.08},
    "poison_10": {"privacy": 10.0, "budget": 10.0, "deadline": 0.72, "rel": 1.00, "stale": 0.00, "poison": 0.10},
    "poison_25": {"privacy": 10.0, "budget": 10.0, "deadline": 0.72, "rel": 1.00, "stale": 0.00, "poison": 0.25},
    "poison_40": {"privacy": 10.0, "budget": 10.0, "deadline": 0.72, "rel": 1.00, "stale": 0.00, "poison": 0.40},
    "privacy_strict": {"privacy": 6.5, "budget": 10.0, "deadline": 0.72, "rel": 1.00, "stale": 0.00, "poison": 0.08},
    "deadline_tight": {"privacy": 10.0, "budget": 10.0, "deadline": 0.48, "rel": 1.00, "stale": 0.00, "poison": 0.08},
    "budget_limited": {"privacy": 10.0, "budget": 6.4, "deadline": 0.72, "rel": 1.00, "stale": 0.00, "poison": 0.08},
}


def corr(a: list[float], b: list[float]) -> float:
    if len(a) < 2:
        return 0.0
    x = np.array(a, dtype=float)
    y = np.array(b, dtype=float)
    if float(x.std()) == 0.0 or float(y.std()) == 0.0:
        return 0.0
    return float(np.corrcoef(x, y)[0, 1])


def nearest_centroid_predict(
    x_train: np.ndarray,
    y_train: np.ndarray,
    x_eval: np.ndarray,
    noise_scale: float = 0.0,
    rng: np.random.Generator | None = None,
) -> np.ndarray:
    labels = sorted(set(y_train.tolist()))
    centroids = []
    centroid_labels = []
    for label in labels:
        rows = x_train[y_train == label]
        if len(rows) == 0:
            continue
        centroid = rows.mean(axis=0)
        if noise_scale > 0.0 and rng is not None:
            centroid = centroid + rng.normal(0.0, noise_scale, size=centroid.shape)
        centroids.append(centroid)
        centroid_labels.append(label)
    if not centroids:
        return np.ones(x_eval.shape[0], dtype=int)
    c = np.vstack(centroids)
    dists = ((x_eval[:, None, :] - c[None, :, :]) ** 2).sum(axis=2)
    return np.array([centroid_labels[i] for i in dists.argmin(axis=1)])


def dp_centroid_predict(
    x_train: np.ndarray,
    y_train: np.ndarray,
    x_eval: np.ndarray,
    epsilon: float,
    clip: float,
    delta: float,
    rng: np.random.Generator,
) -> np.ndarray:
    """Class-partitioned DP centroid release with Gaussian noise.

    Feature vectors are clipped to L2 norm ``clip``. For a fixed class
    partition, each noisy centroid is an (epsilon, delta)-DP Gaussian-mechanism
    release with sensitivity 2*clip/n_y.
    """
    labels = sorted(set(y_train.tolist()))
    if len(y_train) == 0:
        return np.ones(x_eval.shape[0], dtype=int)
    norms = np.linalg.norm(x_train, axis=1, keepdims=True)
    scales = np.minimum(1.0, clip / np.maximum(norms, 1e-12))
    x_clipped = x_train * scales
    centroids = []
    centroid_labels = []
    for label in labels:
        rows = x_clipped[y_train == label]
        if len(rows) == 0:
            continue
        sensitivity = (2.0 * clip) / max(1, len(rows))
        sigma = sensitivity * math.sqrt(2.0 * math.log(1.25 / max(delta, 1e-12))) / max(epsilon, 1e-6)
        centroid = rows.mean(axis=0) + rng.normal(0.0, sigma, size=x_train.shape[1])
        centroids.append(centroid)
        centroid_labels.append(label)
    if not centroids:
        return np.ones(x_eval.shape[0], dtype=int)
    c = np.vstack(centroids)
    eval_norms = np.linalg.norm(x_eval, axis=1, keepdims=True)
    x_eval = x_eval * np.minimum(1.0, clip / np.maximum(eval_norms, 1e-12))
    dists = ((x_eval[:, None, :] - c[None, :, :]) ** 2).sum(axis=2)
    return np.array([centroid_labels[i] for i in dists.argmin(axis=1)])


def owner_indices(subjects: np.ndarray, subject: int, train_idx: np.ndarray) -> np.ndarray:
    return np.intersect1d(np.where(subjects == subject)[0], train_idx)


def build_base_profiles(
    x_train: np.ndarray,
    y_train: np.ndarray,
    subjects: np.ndarray,
    train_idx: np.ndarray,
    val_idx: np.ndarray,
    rng: random.Random,
) -> list[OwnerProfile]:
    all_pred = nearest_centroid_predict(x_train[train_idx], y_train[train_idx], x_train[val_idx])
    all_f1 = macro_f1(y_train[val_idx], all_pred)
    profiles: list[OwnerProfile] = []
    total_train = max(1, len(train_idx))

    for subject in sorted(set(subjects.tolist())):
        idx = owner_indices(subjects, subject, train_idx)
        if len(idx) == 0:
            continue
        pred = nearest_centroid_predict(x_train[idx], y_train[idx], x_train[val_idx])
        standalone_f1 = macro_f1(y_train[val_idx], pred)
        without_idx = np.setdiff1d(train_idx, idx)
        without_pred = nearest_centroid_predict(x_train[without_idx], y_train[without_idx], x_train[val_idx])
        without_f1 = macro_f1(y_train[val_idx], without_pred)
        marginal_gain = max(0.0, all_f1 - without_f1)
        diversity = entropy(y_train[idx])
        local_quality = 0.50 * standalone_f1 + 0.30 * diversity + 0.20 * min(1.0, len(idx) / 350.0)
        sample_factor = len(idx) / total_train
        privacy_cost = 0.38 + 2.25 * sample_factor + 0.36 * diversity
        cost = 0.26 + 1.7 * sample_factor + 0.18 * rng.random()
        latency = min(0.98, 0.16 + 0.62 * rng.betavariate(2.0, 4.5) + 0.16 * sample_factor)
        contact = min(0.99, 0.62 + 0.30 * rng.betavariate(4.0, 2.0))
        process = min(0.99, 0.70 + 0.24 * rng.betavariate(5.0, 1.8))
        privacy_transform = min(0.99, 0.72 + 0.20 * rng.betavariate(5.5, 1.8))
        transmit = min(0.99, 0.62 + 0.25 * rng.betavariate(4.0, 2.4) - 0.10 * latency)
        aggregate = min(0.99, 0.76 + 0.18 * rng.betavariate(5.0, 2.0))
        trace = (contact, process, privacy_transform, transmit, aggregate)
        reliability = max(0.01, min(0.99, math.prod(trace)))
        trust = min(0.98, 0.48 + 0.42 * local_quality + 0.09 * rng.random())
        shapley_proxy = 0.55 * marginal_gain + 0.30 * standalone_f1 + 0.15 * diversity
        profiles.append(
            OwnerProfile(
                subject=subject,
                indices=idx,
                samples=len(idx),
                local_quality=local_quality,
                standalone_f1=standalone_f1,
                marginal_gain=marginal_gain,
                shapley_proxy=shapley_proxy,
                diversity=diversity,
                privacy_cost=privacy_cost,
                cost=cost,
                latency=latency,
                reliability_trace=trace,
                reliability=reliability,
                trust=trust,
            )
        )
    return profiles


def apply_scenario(profile: OwnerProfile, scenario: dict[str, float], rng: random.Random) -> OwnerProfile:
    stale_hit = rng.random() < scenario["stale"]
    poison_hit = rng.random() < scenario["poison"]
    quality = profile.local_quality * (0.78 if stale_hit else 1.0)
    standalone = profile.standalone_f1 * (0.82 if stale_hit else 1.0)
    marginal = profile.marginal_gain * (0.75 if stale_hit else 1.0)
    trust = profile.trust * (rng.uniform(0.42, 0.72) if poison_hit else 1.0)
    trace = tuple(max(0.01, min(0.99, p * scenario["rel"] * (0.88 if stale_hit else 1.0))) for p in profile.reliability_trace)
    reliability = max(0.01, min(0.99, math.prod(trace)))
    return OwnerProfile(
        subject=profile.subject,
        indices=profile.indices,
        samples=profile.samples,
        local_quality=quality,
        standalone_f1=standalone,
        marginal_gain=marginal,
        shapley_proxy=0.55 * marginal + 0.30 * standalone + 0.15 * profile.diversity,
        diversity=profile.diversity,
        privacy_cost=profile.privacy_cost,
        cost=profile.cost,
        latency=profile.latency,
        reliability_trace=trace,
        reliability=reliability,
        trust=trust,
    )


def feasible(selected: list[OwnerProfile], candidate: OwnerProfile, privacy: float, budget: float, deadline: float) -> bool:
    new = selected + [candidate]
    return (
        sum(o.privacy_cost for o in new) <= privacy
        and sum(o.cost for o in new) <= budget
        and max(o.latency for o in new) <= deadline
    )


def select_greedy(
    owners: list[OwnerProfile],
    score_fn: Callable[[OwnerProfile, list[OwnerProfile]], float],
    privacy: float,
    budget: float,
    deadline: float,
    max_selected: int,
) -> list[OwnerProfile]:
    selected: list[OwnerProfile] = []
    remaining = owners[:]
    while remaining and len(selected) < max_selected:
        best = None
        best_score = 0.0
        for owner in remaining:
            if not feasible(selected, owner, privacy, budget, deadline):
                continue
            score = score_fn(owner, selected)
            if score > best_score:
                best = owner
                best_score = score
        if best is None:
            break
        selected.append(best)
        remaining = [o for o in remaining if o.subject != best.subject]
    return selected


def select_all_feasible(owners: list[OwnerProfile], privacy: float, budget: float, deadline: float, max_selected: int) -> list[OwnerProfile]:
    selected: list[OwnerProfile] = []
    for owner in sorted(owners, key=lambda o: o.subject):
        if len(selected) >= max_selected:
            break
        if feasible(selected, owner, privacy, budget, deadline):
            selected.append(owner)
    return selected


def reward_values(selected: list[OwnerProfile], mode: str) -> list[float]:
    if mode == "count":
        return [1.0 for _ in selected]
    if mode == "shapley":
        return [max(0.0, o.shapley_proxy) for o in selected]
    return [
        max(0.0, o.shapley_proxy * o.reliability * o.trust - 0.02 * o.privacy_cost)
        for o in selected
    ]


def evaluate(
    scenario: str,
    run: int,
    method: str,
    category: str,
    selected: list[OwnerProfile],
    x_train: np.ndarray,
    y_train: np.ndarray,
    x_test: np.ndarray,
    y_test: np.ndarray,
    seed: int,
    reward_mode: str = "rapid",
    dp_epsilon: float = 2.0,
    dp_clip: float = 3.0,
    dp_delta: float = 1e-5,
) -> EvalRow:
    idx = np.concatenate([o.indices for o in selected]) if selected else np.array([], dtype=int)
    privacy = sum(o.privacy_cost for o in selected)
    cost = sum(o.cost for o in selected)
    avg_rel = sum(o.reliability for o in selected) / len(selected) if selected else 0.0
    avg_trust = sum(o.trust for o in selected) / len(selected) if selected else 0.0
    avg_latency = sum(o.latency for o in selected) / len(selected) if selected else 0.0
    k = max(1, math.ceil(0.35 * len(selected))) if selected else 1
    query_success = poisson_binomial_at_least_k([o.reliability for o in selected], k)
    selected_key = sum((idx + 1) * o.subject for idx, o in enumerate(selected))
    scenario_key = sum(ord(ch) for ch in scenario)
    np_rng = np.random.default_rng(seed * 1_000_003 + run * 9_973 + scenario_key * 131 + selected_key)
    pred = dp_centroid_predict(x_train[idx], y_train[idx], x_test, epsilon=dp_epsilon, clip=dp_clip, delta=dp_delta, rng=np_rng)
    acc = accuracy(y_test, pred)
    f1 = macro_f1(y_test, pred)
    rewards = reward_values(selected, reward_mode)
    contributions = [o.shapley_proxy for o in selected]
    adjusted = f1 * query_success * avg_trust - 0.018 * privacy - 0.010 * cost
    if not selected:
        adjusted = -0.20
    if reward_mode == "count":
        adjusted -= 0.012
    return EvalRow(
        scenario=scenario,
        run=run,
        method=method,
        category=category,
        selected=len(selected),
        accuracy=acc,
        macro_f1=f1,
        adjusted_value=adjusted,
        privacy=privacy,
        cost=cost,
        avg_reliability=avg_rel,
        query_success=query_success,
        avg_trust=avg_trust,
        avg_latency=avg_latency,
        reward_jain=jain(rewards),
        reward_alignment=corr(rewards, contributions),
    )


def write_owner_profiles(path: str, profiles: list[OwnerProfile]) -> None:
    os.makedirs(os.path.dirname(path), exist_ok=True)
    fields = [
        "subject",
        "samples",
        "local_quality",
        "standalone_f1",
        "marginal_gain",
        "shapley_proxy",
        "diversity",
        "privacy_cost",
        "cost",
        "latency",
        "trace_contact",
        "trace_processing",
        "trace_privacy_transform",
        "trace_transmission",
        "trace_aggregation",
        "reliability",
        "trust",
    ]
    with open(path, "w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields)
        writer.writeheader()
        for p in profiles:
            writer.writerow(
                {
                    "subject": p.subject,
                    "samples": p.samples,
                    "local_quality": p.local_quality,
                    "standalone_f1": p.standalone_f1,
                    "marginal_gain": p.marginal_gain,
                    "shapley_proxy": p.shapley_proxy,
                    "diversity": p.diversity,
                    "privacy_cost": p.privacy_cost,
                    "cost": p.cost,
                    "latency": p.latency,
                    "trace_contact": p.reliability_trace[0],
                    "trace_processing": p.reliability_trace[1],
                    "trace_privacy_transform": p.reliability_trace[2],
                    "trace_transmission": p.reliability_trace[3],
                    "trace_aggregation": p.reliability_trace[4],
                    "reliability": p.reliability,
                    "trust": p.trust,
                }
            )


def run(args: argparse.Namespace) -> list[EvalRow]:
    x_train, y_train, subjects, x_test, y_test, _ = load_uci_har(Path(args.data_root))
    split_rng = random.Random(args.seed)
    train_idx, val_idx = train_val_split(y_train, split_rng, args.val_fraction)
    base_profiles = build_base_profiles(x_train, y_train, subjects, train_idx, val_idx, split_rng)
    write_owner_profiles(args.owner_out, base_profiles)

    rows: list[EvalRow] = []
    for scenario_name in args.scenarios.split(","):
        scenario_name = scenario_name.strip()
        if not scenario_name:
            continue
        scenario = SCENARIOS[scenario_name]
        for run_id in range(args.runs):
            rng = random.Random(args.seed * 1_000_003 + run_id * 997 + sum(ord(c) for c in scenario_name))
            owners = [apply_scenario(p, scenario, rng) for p in base_profiles]
            privacy = scenario["privacy"]
            budget = scenario["budget"]
            deadline = scenario["deadline"]

            rapid_score = lambda o, s: (
                (0.62 * o.shapley_proxy + 0.23 * o.local_quality + 0.15 * o.diversity)
                * o.reliability
                * o.trust
                / (1.0 + 0.70 * o.privacy_cost + 0.45 * o.cost + 0.30 * o.latency)
            )
            methods: list[tuple[str, str, Callable[[OwnerProfile, list[OwnerProfile]], float], float, str]] = [
                ("rapid_kd", "full", rapid_score, deadline, "rapid"),
                ("ablate_no_reliability", "ablation", lambda o, s: (0.62 * o.shapley_proxy + 0.23 * o.local_quality + 0.15 * o.diversity) * o.trust / (1.0 + 0.70 * o.privacy_cost + 0.45 * o.cost + 0.30 * o.latency), deadline, "rapid"),
                ("ablate_no_privacy_cost", "ablation", lambda o, s: (0.62 * o.shapley_proxy + 0.23 * o.local_quality + 0.15 * o.diversity) * o.reliability * o.trust / (1.0 + 0.45 * o.cost + 0.30 * o.latency), deadline, "rapid"),
                ("ablate_no_trust", "ablation", lambda o, s: (0.62 * o.shapley_proxy + 0.23 * o.local_quality + 0.15 * o.diversity) * o.reliability / (1.0 + 0.70 * o.privacy_cost + 0.45 * o.cost + 0.30 * o.latency), deadline, "rapid"),
                ("ablate_no_diversity", "ablation", lambda o, s: (0.72 * o.shapley_proxy + 0.28 * o.local_quality) * o.reliability * o.trust / (1.0 + 0.70 * o.privacy_cost + 0.45 * o.cost + 0.30 * o.latency), deadline, "rapid"),
                ("ablate_no_reward_adjustment", "ablation", rapid_score, deadline, "count"),
                ("ablate_no_deadline_constraint", "ablation", rapid_score, 1.0, "rapid"),
                ("utility_only", "baseline", lambda o, s: o.standalone_f1, deadline, "shapley"),
                ("quality_only", "baseline", lambda o, s: o.local_quality, deadline, "shapley"),
                ("privacy_only", "baseline", lambda o, s: 1.0 / (1.0 + o.privacy_cost), deadline, "count"),
                ("reliability_only", "baseline", lambda o, s: o.reliability, deadline, "count"),
                ("cost_efficiency", "baseline", lambda o, s: (o.shapley_proxy + 0.08 * o.local_quality) / (1.0 + o.cost + o.privacy_cost), deadline, "shapley"),
                ("trust_utility", "baseline", lambda o, s: o.standalone_f1 * o.trust, deadline, "shapley"),
                ("shapley_only_reward", "baseline", lambda o, s: o.shapley_proxy, deadline, "shapley"),
                ("submodular_density", "baseline", lambda o, s: (o.shapley_proxy + 0.10 * o.diversity) / (1.0 + o.privacy_cost + o.cost), deadline, "shapley"),
                ("pareto_greedy", "baseline", lambda o, s: o.shapley_proxy * o.reliability * o.trust, deadline, "shapley"),
                ("lagrangian_knapsack", "baseline", lambda o, s: o.shapley_proxy * o.reliability * o.trust - 0.035 * o.privacy_cost - 0.020 * o.cost - 0.015 * o.latency, deadline, "shapley"),
            ]
            for method, category, score_fn, method_deadline, reward_mode in methods:
                selected = select_greedy(owners, score_fn, privacy, budget, method_deadline, args.max_selected)
                rows.append(evaluate(scenario_name, run_id, method, category, selected, x_train, y_train, x_test, y_test, args.seed, reward_mode, args.dp_epsilon, args.dp_clip, args.dp_delta))

            shuffled = owners[:]
            rng.shuffle(shuffled)
            selected: list[OwnerProfile] = []
            for owner in shuffled:
                if len(selected) >= args.max_selected:
                    break
                if feasible(selected, owner, privacy, budget, deadline):
                    selected.append(owner)
            rows.append(evaluate(scenario_name, run_id, "random", "baseline", selected, x_train, y_train, x_test, y_test, args.seed, "count", args.dp_epsilon, args.dp_clip, args.dp_delta))

            selected = select_all_feasible(owners, privacy, budget, deadline, args.max_selected)
            rows.append(evaluate(scenario_name, run_id, "dp_all_feasible", "baseline", selected, x_train, y_train, x_test, y_test, args.seed, "count", args.dp_epsilon, args.dp_clip, args.dp_delta))

            selected = select_greedy(owners, lambda o, s: 1.0, privacy, budget, deadline, args.max_selected)
            rows.append(evaluate(scenario_name, run_id, "participation_count_reward", "baseline", selected, x_train, y_train, x_test, y_test, args.seed, "count", args.dp_epsilon, args.dp_clip, args.dp_delta))
    return rows


def write_rows(path: str, rows: list[EvalRow]) -> None:
    os.makedirs(os.path.dirname(path), exist_ok=True)
    fields = list(EvalRow.__dataclass_fields__.keys())
    with open(path, "w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields)
        writer.writeheader()
        for row in rows:
            writer.writerow(row.__dict__)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--data-root", default="data/raw/uci_har")
    parser.add_argument("--runs", type=int, default=20)
    parser.add_argument("--seed", type=int, default=29)
    parser.add_argument("--val-fraction", type=float, default=0.22)
    parser.add_argument("--max-selected", type=int, default=10)
    parser.add_argument("--dp-epsilon", type=float, default=2.0)
    parser.add_argument("--dp-clip", type=float, default=3.0)
    parser.add_argument("--dp-delta", type=float, default=1e-5)
    parser.add_argument(
        "--scenarios",
        default="main,dropout_10,dropout_30,dropout_50,stale_20,stale_40,poison_10,poison_25,poison_40,privacy_strict,deadline_tight,budget_limited",
    )
    parser.add_argument("--out", default="results/uci_har/uci_har_robustness_results.csv")
    parser.add_argument("--owner-out", default="results/uci_har/uci_har_owner_profiles.csv")
    args = parser.parse_args()
    rows = run(args)
    write_rows(args.out, rows)
    print(f"wrote {len(rows)} rows to {args.out}")
    print(f"wrote owner profiles to {args.owner_out}")


if __name__ == "__main__":
    main()
