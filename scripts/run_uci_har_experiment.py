#!/usr/bin/env python3
"""RAPID-KD experiment on UCI HAR.

Each UCI HAR training subject is treated as an edge data owner. A selector
chooses owners under privacy, budget, deadline, and cardinality constraints.
The selected owners train a NumPy nearest-centroid activity classifier, which
is evaluated on the official UCI HAR test split.
"""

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


@dataclass(frozen=True)
class Owner:
    subject: int
    indices: np.ndarray
    utility_est: float
    quality: float
    diversity: float
    privacy: float
    cost: float
    latency: float
    trust_base: float
    reliability_base: float


@dataclass
class Result:
    scenario: str
    run: int
    method: str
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


SCENARIOS = {
    "main": {"privacy_bound": 10.0, "budget": 10.0, "deadline": 0.72, "reliability_scale": 1.0, "adversarial_rate": 0.08},
    "privacy_tight": {"privacy_bound": 6.5, "budget": 10.0, "deadline": 0.72, "reliability_scale": 1.0, "adversarial_rate": 0.08},
    "dropout_medium": {"privacy_bound": 10.0, "budget": 10.0, "deadline": 0.72, "reliability_scale": 0.65, "adversarial_rate": 0.08},
    "deadline_strict": {"privacy_bound": 10.0, "budget": 10.0, "deadline": 0.48, "reliability_scale": 1.0, "adversarial_rate": 0.08},
    "adversarial_high": {"privacy_bound": 10.0, "budget": 10.0, "deadline": 0.72, "reliability_scale": 1.0, "adversarial_rate": 0.28},
}


def load_matrix(path: Path) -> np.ndarray:
    return np.loadtxt(path)


def load_vector(path: Path) -> np.ndarray:
    return np.loadtxt(path, dtype=int)


def load_uci_har(root: Path) -> tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray, np.ndarray, np.ndarray]:
    dataset = root / "UCI HAR Dataset"
    x_train = load_matrix(dataset / "train" / "X_train.txt")
    y_train = load_vector(dataset / "train" / "y_train.txt")
    s_train = load_vector(dataset / "train" / "subject_train.txt")
    x_test = load_matrix(dataset / "test" / "X_test.txt")
    y_test = load_vector(dataset / "test" / "y_test.txt")
    s_test = load_vector(dataset / "test" / "subject_test.txt")

    mean = x_train.mean(axis=0)
    std = x_train.std(axis=0)
    std[std == 0.0] = 1.0
    x_train = (x_train - mean) / std
    x_test = (x_test - mean) / std
    return x_train, y_train, s_train, x_test, y_test, s_test


def train_val_split(y: np.ndarray, rng: random.Random, val_fraction: float = 0.22) -> tuple[np.ndarray, np.ndarray]:
    train_idx = []
    val_idx = []
    for label in sorted(set(y.tolist())):
        label_indices = np.where(y == label)[0].tolist()
        rng.shuffle(label_indices)
        n_val = max(1, int(len(label_indices) * val_fraction))
        val_idx.extend(label_indices[:n_val])
        train_idx.extend(label_indices[n_val:])
    return np.array(sorted(train_idx)), np.array(sorted(val_idx))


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


def macro_f1(y_true: np.ndarray, y_pred: np.ndarray) -> float:
    scores = []
    for label in sorted(set(y_true.tolist())):
        tp = int(((y_true == label) & (y_pred == label)).sum())
        fp = int(((y_true != label) & (y_pred == label)).sum())
        fn = int(((y_true == label) & (y_pred != label)).sum())
        precision = tp / (tp + fp) if tp + fp else 0.0
        recall = tp / (tp + fn) if tp + fn else 0.0
        scores.append(2 * precision * recall / (precision + recall) if precision + recall else 0.0)
    return float(sum(scores) / len(scores))


def accuracy(y_true: np.ndarray, y_pred: np.ndarray) -> float:
    return float((y_true == y_pred).mean())


def entropy(labels: np.ndarray) -> float:
    counts = np.array([np.sum(labels == label) for label in sorted(set(labels.tolist()))], dtype=float)
    probs = counts / counts.sum()
    return float(-(probs * np.log(probs + 1e-12)).sum() / math.log(6))


def build_owners(
    x_train: np.ndarray,
    y_train: np.ndarray,
    subjects: np.ndarray,
    local_train_idx: np.ndarray,
    val_idx: np.ndarray,
    rng: random.Random,
) -> list[Owner]:
    owners = []
    for subject in sorted(set(subjects.tolist())):
        idx = np.intersect1d(np.where(subjects == subject)[0], local_train_idx)
        if len(idx) == 0:
            continue
        pred = nearest_centroid_predict(x_train[idx], y_train[idx], x_train[val_idx])
        utility_est = macro_f1(y_train[val_idx], pred)
        diversity = entropy(y_train[idx])
        quality = 0.55 * utility_est + 0.45 * diversity
        sample_factor = len(idx) / max(1, len(local_train_idx))
        privacy = 0.42 + 2.4 * sample_factor + 0.35 * diversity
        cost = 0.30 + 1.8 * sample_factor + 0.20 * rng.random()
        latency = min(0.98, 0.18 + 0.65 * rng.betavariate(2.0, 4.5) + 0.18 * sample_factor)
        trust_base = min(0.98, 0.48 + 0.46 * quality + 0.08 * rng.random())
        reliability_base = min(0.98, 0.35 + 0.45 * rng.betavariate(4.5, 2.2) + 0.12 * (1.0 - latency))
        owners.append(
            Owner(
                subject=subject,
                indices=idx,
                utility_est=utility_est,
                quality=quality,
                diversity=diversity,
                privacy=privacy,
                cost=cost,
                latency=latency,
                trust_base=trust_base,
                reliability_base=reliability_base,
            )
        )
    return owners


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


def feasible(selected: list[Owner], candidate: Owner, privacy_bound: float, budget: float, deadline: float) -> bool:
    new_set = selected + [candidate]
    return (
        sum(owner.privacy for owner in new_set) <= privacy_bound
        and sum(owner.cost for owner in new_set) <= budget
        and max(owner.latency for owner in new_set) <= deadline
    )


def select_greedy(
    owners: list[Owner],
    score_fn: Callable[[Owner, list[Owner]], float],
    privacy_bound: float,
    budget: float,
    deadline: float,
    max_selected: int,
) -> list[Owner]:
    selected: list[Owner] = []
    remaining = owners[:]
    while remaining and len(selected) < max_selected:
        best = None
        best_score = 0.0
        for owner in remaining:
            if not feasible(selected, owner, privacy_bound, budget, deadline):
                continue
            score = score_fn(owner, selected)
            if score > best_score:
                best = owner
                best_score = score
        if best is None:
            break
        selected.append(best)
        remaining = [owner for owner in remaining if owner.subject != best.subject]
    return selected


def jain(values: list[float]) -> float:
    if not values:
        return 0.0
    total = sum(values)
    denom = len(values) * sum(value * value for value in values)
    return (total * total / denom) if denom else 0.0


def evaluate_selection(
    scenario: str,
    run: int,
    method: str,
    selected: list[Owner],
    x_train: np.ndarray,
    y_train: np.ndarray,
    x_test: np.ndarray,
    y_test: np.ndarray,
    np_rng: np.random.Generator,
) -> Result:
    if selected:
        idx = np.concatenate([owner.indices for owner in selected])
    else:
        idx = np.array([], dtype=int)

    privacy = sum(owner.privacy for owner in selected)
    cost = sum(owner.cost for owner in selected)
    avg_rel = sum(owner.reliability_base for owner in selected) / len(selected) if selected else 0.0
    avg_trust = sum(owner.trust_base for owner in selected) / len(selected) if selected else 0.0
    avg_latency = sum(owner.latency for owner in selected) / len(selected) if selected else 0.0
    k = max(1, math.ceil(0.35 * len(selected))) if selected else 1
    query_success = poisson_binomial_at_least_k([owner.reliability_base for owner in selected], k)
    epsilon_proxy = max(0.8, 2.8 - privacy / 5.0)
    noise_scale = 0.015 / epsilon_proxy
    pred = nearest_centroid_predict(x_train[idx], y_train[idx], x_test, noise_scale=noise_scale, rng=np_rng)
    acc = accuracy(y_test, pred)
    f1 = macro_f1(y_test, pred)
    rewards = [
        max(0.0, owner.utility_est * owner.reliability_base * owner.trust_base - 0.025 * owner.privacy)
        for owner in selected
    ]
    adjusted = f1 * query_success * avg_trust - 0.018 * privacy - 0.010 * cost
    return Result(
        scenario=scenario,
        run=run,
        method=method,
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
    )


def run_experiment(args: argparse.Namespace) -> list[Result]:
    root = Path(args.data_root)
    x_train, y_train, subjects, x_test, y_test, _ = load_uci_har(root)
    split_rng = random.Random(args.seed)
    local_train_idx, val_idx = train_val_split(y_train, split_rng, args.val_fraction)
    results: list[Result] = []

    for scenario_name in args.scenarios.split(","):
        scenario_name = scenario_name.strip()
        if not scenario_name:
            continue
        scenario = SCENARIOS[scenario_name]
        for run in range(args.runs):
            rng = random.Random(args.seed * 100_000 + run * 97 + hash(scenario_name) % 10_000)
            np_rng = np.random.default_rng(args.seed * 100_000 + run * 193 + len(scenario_name))
            owners = build_owners(x_train, y_train, subjects, local_train_idx, val_idx, rng)

            for i, owner in enumerate(owners):
                reliability = max(0.01, min(0.99, owner.reliability_base * float(scenario["reliability_scale"])))
                trust = owner.trust_base
                if rng.random() < float(scenario["adversarial_rate"]):
                    trust *= rng.uniform(0.45, 0.75)
                owners[i] = Owner(
                    subject=owner.subject,
                    indices=owner.indices,
                    utility_est=owner.utility_est,
                    quality=owner.quality,
                    diversity=owner.diversity,
                    privacy=owner.privacy,
                    cost=owner.cost,
                    latency=owner.latency,
                    trust_base=trust,
                    reliability_base=reliability,
                )

            methods: dict[str, Callable[[Owner, list[Owner]], float]] = {
                "rapid_kd": lambda o, s: (
                    (o.utility_est + 0.10 * o.diversity)
                    * o.reliability_base
                    * o.trust_base
                    / (1.0 + 0.70 * o.privacy + 0.45 * o.cost + 0.30 * o.latency)
                ),
                "utility_only": lambda o, s: o.utility_est,
                "privacy_only": lambda o, s: 1.0 / (1.0 + o.privacy),
                "reliability_only": lambda o, s: o.reliability_base,
                "cost_efficiency": lambda o, s: (o.utility_est + 0.05 * o.diversity) / (1.0 + o.cost + o.privacy),
                "trust_utility": lambda o, s: o.utility_est * o.trust_base,
            }

            for method, scorer in methods.items():
                selected = select_greedy(
                    owners,
                    scorer,
                    float(scenario["privacy_bound"]),
                    float(scenario["budget"]),
                    float(scenario["deadline"]),
                    args.max_selected,
                )
                results.append(evaluate_selection(scenario_name, run, method, selected, x_train, y_train, x_test, y_test, np_rng))

            shuffled = owners[:]
            rng.shuffle(shuffled)
            random_selected: list[Owner] = []
            for owner in shuffled:
                if len(random_selected) >= args.max_selected:
                    break
                if feasible(random_selected, owner, float(scenario["privacy_bound"]), float(scenario["budget"]), float(scenario["deadline"])):
                    random_selected.append(owner)
            results.append(evaluate_selection(scenario_name, run, "random", random_selected, x_train, y_train, x_test, y_test, np_rng))

    return results


def write_results(path: str, results: list[Result]) -> None:
    os.makedirs(os.path.dirname(path), exist_ok=True)
    fieldnames = list(Result.__dataclass_fields__.keys())
    with open(path, "w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=fieldnames)
        writer.writeheader()
        for result in results:
            writer.writerow(result.__dict__)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--data-root", default="data/raw/uci_har")
    parser.add_argument("--runs", type=int, default=30)
    parser.add_argument("--seed", type=int, default=19)
    parser.add_argument("--val-fraction", type=float, default=0.22)
    parser.add_argument("--max-selected", type=int, default=10)
    parser.add_argument("--scenarios", default="main,privacy_tight,dropout_medium,deadline_strict,adversarial_high")
    parser.add_argument("--out", default="results/uci_har/uci_har_results.csv")
    args = parser.parse_args()

    results = run_experiment(args)
    write_results(args.out, results)
    print(f"wrote {len(results)} rows to {args.out}")


if __name__ == "__main__":
    main()

