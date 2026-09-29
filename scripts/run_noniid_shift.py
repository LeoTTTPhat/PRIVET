#!/usr/bin/env python3
"""Non-IID and distribution-shift robustness for PRIVET source selection.

Two shift families are evaluated.

* UCI HAR label skew: training samples are re-partitioned across virtual edge
  devices with a Dirichlet(alpha) class prior, so alpha -> 0 gives extreme
  label skew and alpha -> inf approaches an IID split.
* Traffic temporal shift: sensors profile their models on off-peak windows and
  the query is answered on peak-hour windows, so the marginal-utility estimate
  is formed under a different speed distribution than the one it is scored on.

For each setting the script measures (i) how well the marginal-utility estimate
used by the selector predicts the realized contribution, (ii) how stable the
selected set is across validation resamples, and (iii) the unified adjusted
value of PRIVET and comparator policies. A shrinkage/lower-confidence-bound
utility estimator (PRIVET-S) is evaluated as a mitigation.

Example:
    python3 scripts/run_noniid_shift.py --workloads har,traffic --runs 10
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
import run_uci_har_robustness as har
from privet_unified import add_within_cell_normalization, skill_score, unified_metrics
from run_sota_baselines import HAR_WEIGHTS, TRAFFIC_WEIGHTS
from run_uci_har_experiment import entropy, load_uci_har, macro_f1, train_val_split

ALPHAS = [0.1, 0.3, 1.0, 10.0]
Z_LCB = 1.0


def spearman(a: list[float], b: list[float]) -> float:
    if len(a) < 3:
        return float("nan")

    def ranks(v: list[float]) -> np.ndarray:
        order = np.argsort(np.argsort(np.array(v, dtype=float)))
        return order.astype(float)

    ra, rb = ranks(a), ranks(b)
    if ra.std() == 0 or rb.std() == 0:
        return float("nan")
    return float(np.corrcoef(ra, rb)[0, 1])


def jaccard(a: set[int], b: set[int]) -> float:
    if not a and not b:
        return 1.0
    return len(a & b) / max(1, len(a | b))


def shrinkage_lcb(samples: dict[int, list[float]]) -> dict[int, float]:
    """Empirical-Bayes shrinkage with a lower confidence bound.

    ``samples[i]`` holds bootstrap marginal-gain estimates for owner ``i``.
    Owners whose estimate is noisy (large bootstrap variance relative to the
    between-owner spread) are shrunk toward the population mean and then
    penalized by one standard error, which is the conservative choice under
    heterogeneous local distributions.
    """
    means = {i: float(np.mean(v)) for i, v in samples.items()}
    ses = {i: float(np.std(v, ddof=1) / math.sqrt(len(v))) if len(v) > 1 else 0.0 for i, v in samples.items()}
    grand = float(np.mean(list(means.values()))) if means else 0.0
    between = float(np.var(list(means.values()))) if means else 0.0
    within = float(np.mean([s**2 for s in ses.values()])) if ses else 0.0
    tau2 = max(between - within, 1e-9)
    out = {}
    for i, m in means.items():
        w = (ses[i] ** 2) / (ses[i] ** 2 + tau2)
        out[i] = max(0.0, (1.0 - w) * m + w * grand - Z_LCB * ses[i])
    return out


# --------------------------------------------------------------------------
# UCI HAR with Dirichlet label skew
# --------------------------------------------------------------------------

def dirichlet_partition(
    y: np.ndarray,
    pool_idx: np.ndarray,
    n_owners: int,
    alpha: float,
    rng: np.random.Generator,
) -> list[np.ndarray]:
    """Split ``pool_idx`` across owners with a Dirichlet(alpha) class prior."""
    parts: list[list[int]] = [[] for _ in range(n_owners)]
    for label in sorted(set(y[pool_idx].tolist())):
        label_idx = pool_idx[y[pool_idx] == label]
        rng.shuffle(label_idx)
        proportions = rng.dirichlet(np.repeat(alpha, n_owners))
        cuts = (np.cumsum(proportions) * len(label_idx)).astype(int)[:-1]
        for owner, chunk in enumerate(np.split(label_idx, cuts)):
            parts[owner].extend(chunk.tolist())
    return [np.array(sorted(p), dtype=int) for p in parts]


def har_profiles_from_partition(
    x: np.ndarray,
    y: np.ndarray,
    parts: list[np.ndarray],
    train_idx: np.ndarray,
    val_idx: np.ndarray,
    rng: random.Random,
) -> tuple[list[har.OwnerProfile], dict[int, list[float]]]:
    """Owner profiles plus bootstrap marginal-gain samples for each owner."""
    all_pred = har.nearest_centroid_predict(x[train_idx], y[train_idx], x[val_idx])
    all_f1 = macro_f1(y[val_idx], all_pred)
    total_train = max(1, len(train_idx))
    profiles: list[har.OwnerProfile] = []
    boot: dict[int, list[float]] = {}
    boot_rng = np.random.default_rng(rng.randrange(1 << 30))
    folds = [boot_rng.choice(val_idx, size=len(val_idx), replace=True) for _ in range(6)]

    for owner, idx in enumerate(parts):
        if len(idx) < 6:
            continue
        pred = har.nearest_centroid_predict(x[idx], y[idx], x[val_idx])
        standalone_f1 = macro_f1(y[val_idx], pred)
        without_idx = np.setdiff1d(train_idx, idx)
        without_pred = har.nearest_centroid_predict(x[without_idx], y[without_idx], x[val_idx])
        marginal_gain = max(0.0, all_f1 - macro_f1(y[val_idx], without_pred))
        samples = []
        for fold in folds:
            f_all = macro_f1(y[fold], har.nearest_centroid_predict(x[train_idx], y[train_idx], x[fold]))
            f_without = macro_f1(y[fold], har.nearest_centroid_predict(x[without_idx], y[without_idx], x[fold]))
            samples.append(max(0.0, f_all - f_without))
        boot[owner] = samples

        diversity = entropy(y[idx])
        local_quality = 0.50 * standalone_f1 + 0.30 * diversity + 0.20 * min(1.0, len(idx) / 350.0)
        sample_factor = len(idx) / total_train
        profiles.append(
            har.OwnerProfile(
                subject=owner,
                indices=idx,
                samples=len(idx),
                local_quality=local_quality,
                standalone_f1=standalone_f1,
                marginal_gain=marginal_gain,
                shapley_proxy=0.55 * marginal_gain + 0.30 * standalone_f1 + 0.15 * diversity,
                diversity=diversity,
                privacy_cost=0.38 + 2.25 * sample_factor + 0.36 * diversity,
                cost=0.26 + 1.7 * sample_factor + 0.18 * rng.random(),
                latency=min(0.98, 0.16 + 0.62 * rng.betavariate(2.0, 4.5) + 0.16 * sample_factor),
                reliability_trace=(0.90, 0.92, 0.93, 0.88, 0.94),
                reliability=max(0.01, min(0.99, math.prod((0.90, 0.92, 0.93, 0.88, 0.94)))),
                trust=min(0.98, 0.48 + 0.42 * local_quality + 0.09 * rng.random()),
            )
        )
    return profiles, boot


def har_cands(
    profiles: list[har.OwnerProfile],
    gains: dict[int, float] | None = None,
    hists: dict[int, tuple[float, ...]] | None = None,
) -> list[ps.Cand]:
    cands = []
    for i, p in enumerate(profiles):
        gain = p.shapley_proxy if gains is None else 0.55 * gains.get(p.subject, 0.0) + 0.30 * p.standalone_f1 + 0.15 * p.diversity
        base_gain = 0.62 * gain + 0.23 * p.local_quality + 0.15 * p.diversity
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
                hist=() if hists is None else hists.get(p.subject, ()),
            )
        )
    return cands


def run_har(args: argparse.Namespace) -> list[dict]:
    x_train, y_train, subjects, x_test, y_test, _ = load_uci_har(Path(args.har_root))
    split_rng = random.Random(args.seed)
    train_idx, val_idx = train_val_split(y_train, split_rng, 0.22)
    n_owners = len(set(subjects.tolist()))
    scenario = har.SCENARIOS["main"]
    rows: list[dict] = []

    for alpha in [float(a) for a in args.alphas.split(",")]:
        for run_id in range(args.runs):
            rng = random.Random(args.seed * 7919 + run_id * 331 + int(alpha * 100))
            np_rng = np.random.default_rng(args.seed * 104_729 + run_id * 977 + int(alpha * 100))
            parts = dirichlet_partition(y_train, train_idx, n_owners, alpha, np_rng)
            profiles, boot = har_profiles_from_partition(x_train, y_train, parts, train_idx, val_idx, rng)
            if len(profiles) < 4:
                continue
            ctx = ps.Ctx(
                privacy_bound=float(scenario["privacy"]),
                budget=float(scenario["budget"]),
                deadline=float(scenario["deadline"]),
                max_selected=args.har_max_selected,
                weight_privacy=HAR_WEIGHTS[0],
                weight_cost=HAR_WEIGHTS[1],
                weight_latency=HAR_WEIGHTS[2],
            )
            hists = {
                p.subject: tuple(float(v) for v in np.bincount(y_train[p.indices], minlength=7)[1:])
                for p in profiles
            }
            plain = har_cands(profiles)
            robust = har_cands(profiles, shrinkage_lcb(boot))
            covered = har_cands(profiles, None, hists)

            # estimation stability: overlap of selections across bootstrap folds
            fold_sets = []
            for b in range(len(next(iter(boot.values())))):
                fold_gains = {owner: samples[b] for owner, samples in boot.items()}
                fold_cands = har_cands(profiles, fold_gains)
                fold_sets.append({c.idx for c in ps.privet_adaptive(fold_cands, ctx)})
            overlaps = [jaccard(fold_sets[i], fold_sets[j]) for i in range(len(fold_sets)) for j in range(i + 1, len(fold_sets))]
            stability = float(np.mean(overlaps)) if overlaps else float("nan")

            policies = [
                ("PRIVET-A", plain, lambda c: ps.privet_adaptive(c, ctx)),
                ("PRIVET-S", robust, lambda c: ps.privet_adaptive(c, ctx)),
                ("PRIVET-C", covered, lambda c: ps.privet_coverage(c, ctx)),
                ("PRIVET", plain, lambda c: ps.privet(c, ctx)),
                ("MKG", plain, lambda c: ps.mkg(c, ctx)),
                ("Lagrangian", plain, lambda c: ps.lagrangian(c, ctx)),
                ("Oort", plain, lambda c: ps.oort(c, ctx, random.Random(run_id + 1))),
                ("FedCS", plain, lambda c: ps.fedcs(c, ctx)),
                ("Utility-only", plain, lambda c: ps.utility_only(c, ctx)),
                ("Random", plain, lambda c: ps.random_feasible(c, ctx, random.Random(run_id + 7))),
            ]
            for name, cands, policy in policies:
                chosen = policy(cands)
                selected = [profiles[c.idx] for c in chosen]
                row = har.evaluate(
                    f"dirichlet_{alpha:g}", run_id, name, "shift", selected,
                    x_train, y_train, x_test, y_test, args.seed,
                    "rapid" if name.startswith("PRIVET") else "shapley", args.dp_epsilon, 3.0, 1e-5,
                )
                latency_max = max((o.latency for o in selected), default=0.0)
                unified = unified_metrics(
                    row.macro_f1, row.query_success, row.avg_trust, row.privacy, row.cost,
                    latency_max, ctx.privacy_bound, ctx.budget, ctx.deadline,
                )
                # realized vs estimated contribution over the selected owners
                est, realized = [], []
                if len(selected) > 2 and name in ("PRIVET-A", "PRIVET-S"):
                    idx_all = np.concatenate([o.indices for o in selected])
                    full_f1 = macro_f1(y_test, har.nearest_centroid_predict(x_train[idx_all], y_train[idx_all], x_test))
                    for o in selected:
                        rest = [p for p in selected if p.subject != o.subject]
                        idx_rest = np.concatenate([p.indices for p in rest])
                        f1_rest = macro_f1(y_test, har.nearest_centroid_predict(x_train[idx_rest], y_train[idx_rest], x_test))
                        realized.append(full_f1 - f1_rest)
                        est.append(o.marginal_gain if name == "PRIVET-A" else float(np.mean(boot[o.subject])))
                rows.append(
                    {
                        "workload": "har",
                        "dataset": "UCI-HAR",
                        "shift": f"dirichlet_{alpha:g}",
                        "alpha": alpha,
                        "run": run_id,
                        "method": name,
                        "selected": row.selected,
                        "task_metric": row.macro_f1,
                        "adjusted_value": row.adjusted_value,
                        "query_success": row.query_success,
                        "selection_stability": stability,
                        "est_realized_spearman": spearman(est, realized) if est else float("nan"),
                        **unified,
                    }
                )
    return rows


# --------------------------------------------------------------------------
# Traffic temporal shift (off-peak profiling, peak-hour query)
# --------------------------------------------------------------------------

PEAK_HOURS = {7, 8, 9, 16, 17, 18}


def load_shift_split(path: Path, sensors: list[int], max_rows: int, columns: list[str]) -> tuple[dict, dict]:
    import pyarrow.parquet as pq

    wanted = set(sensors)
    off: dict[int, list[tuple[list[float], float]]] = {s: [] for s in sensors}
    peak: dict[int, list[tuple[list[float], float]]] = {s: [] for s in sensors}
    pf = pq.ParquetFile(path)
    for batch in pf.iter_batches(batch_size=80_000, columns=["node_id", "t0_timestamp", *columns, "y_t+1_d0"]):
        df = batch.to_pandas()
        hours = df["t0_timestamp"].str.slice(11, 13).astype(int).to_numpy()
        node_ids = df["node_id"].to_numpy()
        xs = df[columns].to_numpy(dtype=float)
        ys = df["y_t+1_d0"].to_numpy(dtype=float)
        for sid_raw, hour, x_row, y_val in zip(node_ids, hours, xs, ys):
            sid = int(sid_raw)
            if sid not in wanted:
                continue
            bucket = peak if int(hour) in PEAK_HOURS else off
            if len(bucket[sid]) >= max_rows:
                continue
            bucket[sid].append(([float(v) for v in x_row], float(y_val)))
        if all(len(off[s]) >= max_rows and len(peak[s]) >= max_rows for s in sensors):
            break

    def pack(store):
        return {
            s: (np.array([r[0] for r in v], dtype=float), np.array([r[1] for r in v], dtype=float))
            for s, v in store.items()
            if len(v) > 10
        }

    return pack(off), pack(peak)


def run_traffic(args: argparse.Namespace) -> list[dict]:
    feature_cols = [f"x_t-{i}_d0" for i in range(11, 0, -1)] + ["x_t+0_d0"]
    rows: list[dict] = []
    scenario = traffic.SCENARIOS["main"]
    for name in [d.strip() for d in args.datasets.split(",") if d.strip()]:
        root = Path(args.traffic_root) / name
        sensors = traffic.available_sensors(root / "train.parquet", args.sensors)
        off, peak = load_shift_split(root / "train.parquet", sensors, args.rows, feature_cols)
        sensors = [s for s in sensors if s in off and s in peak]
        for shift, (profile_store, query_store) in [
            ("iid_offpeak", (off, off)),
            ("temporal_peak", (off, peak)),
        ]:
            for run_id in range(args.runs):
                rng = random.Random(args.seed * 3301 + run_id * 89 + sum(ord(c) for c in name + shift))
                np_rng = np.random.default_rng(args.seed * 5501 + run_id * 131)
                owners = []
                boot: dict[int, list[float]] = {}
                pool_y = np.concatenate([profile_store[s][1] for s in sensors])
                prior = float(np.median(pool_y))
                for s in sensors:
                    xtr, ytr = profile_store[s]
                    half = max(8, len(ytr) // 2)
                    xq, yq = query_store[s]
                    model = traffic.fit_ridge(xtr[:half], ytr[:half])
                    val_x, val_y = xtr[half:], ytr[half:]
                    prior_mae = float(np.abs(val_y - prior).mean())
                    local_mae = traffic.mae(val_y, traffic.predict(model, val_x))
                    marginal = max(0.0, (prior_mae - local_mae) / max(prior_mae, 1e-9))
                    samples = []
                    for _ in range(6):
                        pick = np_rng.choice(len(val_y), size=len(val_y), replace=True)
                        pm = float(np.abs(val_y[pick] - prior).mean())
                        lm = traffic.mae(val_y[pick], traffic.predict(model, val_x[pick]))
                        samples.append(max(0.0, (pm - lm) / max(pm, 1e-9)))
                    boot[s] = samples
                    diversity = min(1.0, float(np.std(ytr) / (np.std(pool_y) + 1e-9)))
                    quality = max(0.0, min(1.0, 0.72 * marginal + 0.28 * diversity))
                    sample_factor = len(ytr) / max(1, args.rows)
                    owners.append(
                        traffic.SensorOwner(
                            s, xtr, ytr, val_x, val_y, xq, yq, quality, marginal, diversity,
                            0.45 + 0.42 * sample_factor + 0.30 * diversity,
                            0.35 + 0.35 * sample_factor + 0.18 * rng.random(),
                            min(0.98, 0.14 + 0.68 * rng.betavariate(2.0, 4.0)),
                            max(0.05, min(0.98, 0.86 + 0.10 * rng.random())),
                            min(0.98, 0.52 + 0.40 * quality + 0.08 * rng.random()),
                        )
                    )
                ctx = ps.Ctx(
                    privacy_bound=float(scenario["privacy"]), budget=float(scenario["budget"]),
                    deadline=float(scenario["deadline"]), max_selected=args.traffic_max_selected,
                    weight_privacy=TRAFFIC_WEIGHTS[0], weight_cost=TRAFFIC_WEIGHTS[1], weight_latency=TRAFFIC_WEIGHTS[2],
                )

                edges = np.quantile(pool_y, [0.125, 0.25, 0.375, 0.5, 0.625, 0.75, 0.875])
                regime_hist = {
                    o.sensor: tuple(float(v) for v in np.bincount(np.digitize(o.train_y, edges), minlength=8))
                    for o in owners
                }

                def make_cands(gains: dict[int, float] | None, with_hist: bool = False) -> list[ps.Cand]:
                    out = []
                    for i, o in enumerate(owners):
                        gain = o.marginal_gain if gains is None else gains.get(o.sensor, 0.0)
                        out.append(
                            ps.Cand(
                                idx=i, base_gain=0.62 * gain + 0.23 * o.quality + 0.15 * o.diversity,
                                utility=gain, quality=o.quality, diversity=o.diversity,
                                privacy=o.privacy, cost=o.cost, latency=o.latency,
                                reliability=o.reliability, trust=o.trust, samples=len(o.train_y),
                                loss_rms=1.0 - o.quality,
                                hist=regime_hist[o.sensor] if with_hist else (),
                            )
                        )
                    return out

                plain = make_cands(None)
                robust = make_cands(shrinkage_lcb(boot))
                covered = make_cands(None, with_hist=True)
                yq_all = np.concatenate([o.test_y for o in owners])
                mae_prior = float(np.abs(yq_all - prior).mean())

                fold_sets = []
                for b in range(6):
                    fold_cands = make_cands({s: boot[s][b] for s in boot})
                    fold_sets.append({c.idx for c in ps.privet_adaptive(fold_cands, ctx)})
                overlaps = [jaccard(fold_sets[i], fold_sets[j]) for i in range(len(fold_sets)) for j in range(i + 1, len(fold_sets))]
                stability = float(np.mean(overlaps)) if overlaps else float("nan")

                targs = argparse.Namespace(
                    dp_traffic=False, dp_mode="output", dp_epsilon=2.0, dp_delta=1e-5,
                    dp_clip=3.0, dp_y_clip=3.0, dp_ridge_lambda=1.0, seed=args.seed,
                )
                policies = [
                    ("PRIVET-A", plain, lambda c: ps.privet_adaptive(c, ctx)),
                    ("PRIVET-S", robust, lambda c: ps.privet_adaptive(c, ctx)),
                    ("PRIVET-C", covered, lambda c: ps.privet_coverage(c, ctx)),
                    ("PRIVET", plain, lambda c: ps.privet(c, ctx)),
                    ("MKG", plain, lambda c: ps.mkg(c, ctx)),
                    ("Lagrangian", plain, lambda c: ps.lagrangian(c, ctx)),
                    ("Oort", plain, lambda c: ps.oort(c, ctx, random.Random(run_id + 1))),
                    ("FedCS", plain, lambda c: ps.fedcs(c, ctx)),
                    ("Utility-only", plain, lambda c: ps.utility_only(c, ctx)),
                    ("Random", plain, lambda c: ps.random_feasible(c, ctx, random.Random(run_id + 7))),
                ]
                for method, cands, policy in policies:
                    chosen = policy(cands)
                    selected = [owners[c.idx] for c in chosen]
                    res = traffic.evaluate(name, shift, run_id, method, selected, owners, targs)
                    latency_max = max((o.latency for o in selected), default=0.0)
                    unified = unified_metrics(
                        skill_score(res.mae, mae_prior), res.query_success, res.avg_trust,
                        res.privacy, res.cost, latency_max, ctx.privacy_bound, ctx.budget, ctx.deadline,
                    )
                    est, realized = [], []
                    if method in ("PRIVET-A", "PRIVET-S") and len(selected) > 2:
                        x_all = np.vstack([o.train_x for o in selected])
                        y_all = np.concatenate([o.train_y for o in selected])
                        full = traffic.mae(yq_all, traffic.predict(traffic.fit_ridge(x_all, y_all), np.vstack([o.test_x for o in owners])))
                        for o in selected:
                            rest = [p for p in selected if p.sensor != o.sensor]
                            if not rest:
                                continue
                            xr = np.vstack([p.train_x for p in rest])
                            yr = np.concatenate([p.train_y for p in rest])
                            m_rest = traffic.mae(yq_all, traffic.predict(traffic.fit_ridge(xr, yr), np.vstack([p.test_x for p in owners])))
                            realized.append(m_rest - full)
                            est.append(o.marginal_gain if method == "PRIVET-A" else float(np.mean(boot[o.sensor])))
                    rows.append(
                        {
                            "workload": "traffic",
                            "dataset": name,
                            "shift": shift,
                            "alpha": float("nan"),
                            "run": run_id,
                            "method": method,
                            "selected": res.selected,
                            "task_metric": res.mae,
                            "adjusted_value": res.adjusted_value,
                            "query_success": res.query_success,
                            "selection_stability": stability,
                            "est_realized_spearman": spearman(est, realized) if est else float("nan"),
                            **unified,
                        }
                    )
    return rows


FIELDS = [
    "workload", "dataset", "shift", "alpha", "run", "method", "selected", "task_metric",
    "task_quality", "adjusted_value", "uav", "nav", "balanced_area", "query_success",
    "privacy_use", "cost_use", "latency_use", "selection_stability", "est_realized_spearman",
]


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--workloads", default="har,traffic")
    parser.add_argument("--datasets", default="METR-LA,PEMS-BAY")
    parser.add_argument("--har-root", default="data/raw/uci_har")
    parser.add_argument("--traffic-root", default="data/raw/traffic")
    parser.add_argument("--seed", type=int, default=41)
    parser.add_argument("--runs", type=int, default=10)
    parser.add_argument("--alphas", default="0.1,0.3,1.0,10.0")
    parser.add_argument("--sensors", type=int, default=60)
    parser.add_argument("--rows", type=int, default=120)
    parser.add_argument("--har-max-selected", type=int, default=10)
    parser.add_argument("--traffic-max-selected", type=int, default=16)
    parser.add_argument("--dp-epsilon", type=float, default=2.0)
    parser.add_argument("--out", default="results/shift/noniid_shift.csv")
    args = parser.parse_args()

    wanted = {w.strip() for w in args.workloads.split(",")}
    rows: list[dict] = []
    if "har" in wanted:
        rows.extend(run_har(args))
        print(f"har rows: {len(rows)}")
    if "traffic" in wanted:
        before = len(rows)
        rows.extend(run_traffic(args))
        print(f"traffic rows: {len(rows) - before}")
    add_within_cell_normalization(rows, ("dataset", "shift", "run"))
    os.makedirs(os.path.dirname(args.out), exist_ok=True)
    with open(args.out, "w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=FIELDS)
        writer.writeheader()
        for row in rows:
            writer.writerow({k: row.get(k, "") for k in FIELDS})
    print(f"wrote {len(rows)} rows to {args.out}")


if __name__ == "__main__":
    main()
