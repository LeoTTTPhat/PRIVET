#!/usr/bin/env python3
"""Summarize the robustness, exactness, and closed-loop studies.

Covers the robustness questions of the constrained-selection experiments:
whether the measured advantage depends on how
privacy cost is instantiated, whether it survives differentially private utility
feedback, how far the greedy rule is from the exact optimum, how sensitive the
conclusions are to the weight in the reported metric, whether the audit
break-even rate is robust to the detection model, and whether the service
loop works when every estimate it uses is produced by the loop itself.
"""

from __future__ import annotations

import argparse
import csv
import math
import os
import statistics as st
from collections import defaultdict


def load(path: str) -> list[dict]:
    if not os.path.exists(path):
        return []
    with open(path, newline="", encoding="utf-8") as handle:
        return list(csv.DictReader(handle))


def write(path: str, text: str) -> None:
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as handle:
        handle.write(text)
    print(f"wrote {path}")


def cells_of(rows: list[dict]) -> dict:
    cells = defaultdict(dict)
    for r in rows:
        cells[(r["dataset"], r["scenario"], r["run"])][r["method"]] = r
    return cells


def paired(cells, m, ref, field="uav", keep=lambda k: True):
    d = [float(c[m][field]) - float(c[ref][field]) for k, c in cells.items() if keep(k) and m in c and ref in c]
    if not d:
        return float("nan"), float("nan"), 0, float("nan")
    mean = st.mean(d)
    sd = st.pstdev(d)
    n = len(d)
    ci = 1.96 * sd / math.sqrt(n)
    t = mean / (sd / math.sqrt(n)) if sd > 0 else float("inf")
    return mean, ci, n, t


def two_sided_p(t: float, n: int) -> float:
    """Normal approximation to the paired t-test p-value (n is large here)."""
    if t != t:
        return float("nan")
    z = abs(t)
    return math.erfc(z / math.sqrt(2.0))


def holm(pvals: dict[str, float]) -> dict[str, float]:
    ordered = sorted(pvals.items(), key=lambda kv: kv[1])
    m = len(ordered)
    adjusted, running = {}, 0.0
    for i, (k, p) in enumerate(ordered):
        val = min(1.0, (m - i) * p)
        running = max(running, val)
        adjusted[k] = running
    return adjusted


def uav_at(row: dict, lam: float) -> float:
    return (
        float(row["task_quality"]) * float(row["query_success"]) * float(row["avg_trust"])
        - lam * (float(row["privacy_use"]) + float(row["cost_use"]) + float(row["latency_use"]))
    )


def summarize(args) -> None:
    out = []

    # ---------------- privacy-cost model ablation ----------------
    out.append("# Robustness of the policy comparison\n")
    out.append("## Privacy-cost model ablation\n")
    out.append("Paired unified adjusted value against PRIVET-N, by how per-owner privacy cost is instantiated.\n")
    out.append("| Privacy model | Workload | Oort | FedCS | Utility-only | PRIVET-A | Objective-greedy |")
    out.append("| --- | --- | --- | --- | --- | --- | --- |")
    for model in ["volume", "flat", "diversity"]:
        rows = load(f"{args.results}/ablation/privacy_model_{model}.csv")
        if not rows:
            continue
        cells = cells_of(rows)
        for wl, keep in [("HAR", lambda k: k[0] == "UCI-HAR"), ("traffic", lambda k: k[0] != "UCI-HAR")]:
            vals = [f"{paired(cells, m, 'MKG', keep=keep)[0]:+.4f}"
                    for m in ["Oort", "FedCS", "Utility-only", "PRIVET-A", "Objective-greedy"]]
            out.append(f"| {model} | {wl} | " + " | ".join(vals) + " |")

    # ---------------- DP-noisy utility ----------------
    out.append("\n## DP-noisy utility feedback\n")
    out.append("Mean unified adjusted value on the traffic workloads when every policy selects on")
    out.append("Gaussian-DP marginal-utility estimates.\n")
    out.append("| Utility feedback | PRIVET-N | PRIVET-A | Objective-greedy | Oort | FedCS |")
    out.append("| --- | --- | --- | --- | --- | --- |")
    for tag, path in [("non-private", f"{args.results}/sota/sota_baselines.csv"),
                      ("eps = 4", f"{args.results}/ablation/dp_utility_eps4.csv"),
                      ("eps = 1", f"{args.results}/ablation/dp_utility_eps1.csv")]:
        rows = load(path)
        if not rows:
            continue
        vals = []
        for m in ["MKG", "PRIVET-A", "Objective-greedy", "Oort", "FedCS"]:
            v = [float(r["uav"]) for r in rows if r["method"] == m and r["dataset"] != "UCI-HAR"]
            vals.append(f"{st.mean(v):.3f}")
        out.append(f"| {tag} | " + " | ".join(vals) + " |")

    # ---------------- metric weight sensitivity + Holm ----------------
    rows = load(f"{args.results}/sota/sota_baselines.csv")
    if rows:
        out.append("\n## Sensitivity to the metric weight and multiplicity correction\n")
        out.append("Mean rank of each policy under the unified adjusted value as the resource weight varies.\n")
        lams = [0.0, 0.05, 0.10, 0.20, 0.30]
        methods = sorted({r["method"] for r in rows})
        header = "| Method | " + " | ".join(f"lambda = {l:g}" for l in lams) + " |"
        out.append(header)
        out.append("| --- | " + " | ".join("---" for _ in lams) + " |")
        ranks_by_lam = {}
        for lam in lams:
            cells = defaultdict(list)
            for r in rows:
                cells[(r["dataset"], r["scenario"], r["run"])].append((r["method"], uav_at(r, lam)))
            rk = defaultdict(list)
            for group in cells.values():
                for pos, (m, _) in enumerate(sorted(group, key=lambda kv: -kv[1]), start=1):
                    rk[m].append(pos)
            ranks_by_lam[lam] = {m: st.mean(v) for m, v in rk.items()}
        for m in sorted(methods, key=lambda m: ranks_by_lam[0.10][m]):
            out.append(f"| {m} | " + " | ".join(f"{ranks_by_lam[l][m]:.1f}" for l in lams) + " |")

        cells = cells_of(rows)
        for wl, keep in [("HAR", lambda k: k[0] == "UCI-HAR"), ("traffic", lambda k: k[0] != "UCI-HAR")]:
            pvals, means = {}, {}
            for m in methods:
                if m == "MKG":
                    continue
                mean, ci, n, t = paired(cells, m, "MKG", keep=keep)
                means[m] = mean
                pvals[m] = two_sided_p(t, n)
            adj = holm(pvals)
            out.append(f"\nHolm-adjusted paired comparisons against PRIVET-N ({wl}):\n")
            out.append("| Method | Mean difference | Raw p | Holm p |")
            out.append("| --- | --- | --- | --- |")
            for m in sorted(means, key=lambda m: means[m]):
                out.append(f"| {m} | {means[m]:+.4f} | {pvals[m]:.2e} | {adj[m]:.2e} |")

    # ---------------- exact optimum ----------------
    rows = load(f"{args.results}/exact/exact_gap.csv")
    if rows:
        out.append("\n## Distance to the exact optimum on small instances\n")
        g = defaultdict(list)
        for r in rows:
            g[r["method"]].append(r)
        out.append("| Method | Surrogate ratio | UAV | UAV of metric optimum | Gap |")
        out.append("| --- | --- | --- | --- | --- |")
        for m, v in sorted(g.items(), key=lambda kv: -st.mean([float(x["surrogate_ratio"]) for x in kv[1]])):
            f = lambda c: st.mean([float(x[c]) for x in v])
            out.append(f"| {m} | {f('surrogate_ratio'):.4f} | {f('uav'):.4f} | {f('uav_opt_metric'):.4f} | {f('uav_gap_to_metric_opt'):.4f} |")
        out.append(f"\nMean feasible subsets enumerated per instance: {st.mean([float(r['feasible_subsets']) for r in rows]):.0f}.")

    # ---------------- audit surface ----------------
    rows = load(f"{args.results}/strategic/audit_surface.csv")
    if rows:
        out.append("\n## Break-even audit rate across detection models\n")
        base = defaultdict(list)
        for r in rows:
            if r["attack"] == "none":
                base[(r["dataset"], r["run"], float(r["audit_prob"]), float(r["theta0"]), float(r["deposit"]))].append(float(r["strategic_payoff"]))
        bm = {k: st.mean(v) for k, v in base.items()}
        gains = defaultdict(lambda: defaultdict(list))
        for r in rows:
            if r["attack"] == "none":
                continue
            key = (r["attack"], float(r["theta"]), float(r["theta0"]), float(r["deposit"]))
            gains[key][float(r["audit_prob"])].append(
                float(r["strategic_payoff"]) - bm[(r["dataset"], r["run"], float(r["audit_prob"]), float(r["theta0"]), float(r["deposit"]))])
        out.append("| Attack | theta | theta0 | Deposit | p* |")
        out.append("| --- | --- | --- | --- | --- |")
        for key in sorted(gains):
            curve = {p: st.mean(v) for p, v in gains[key].items()}
            ps_ = sorted(curve)
            star = 0.0 if curve[ps_[0]] <= 0 else float("nan")
            for lo, hi in zip(ps_, ps_[1:]):
                if curve[lo] > 0 >= curve[hi]:
                    star = lo + (hi - lo) * curve[lo] / (curve[lo] - curve[hi])
                    break
            if star != star and curve[ps_[-1]] > 0:
                star = float("inf")
            out.append(f"| {key[0]} | {key[1]:g} | {key[2]:g} | {key[3]:g} | {star:.2f} |")

    # ---------------- closed loop ----------------
    loop_rows = []
    for p in ["0.10", "0.35", "1.00"]:
        loop_rows += load(f"{args.results}/closed_loop/closed_loop_p{p}.csv")
    if loop_rows:
        out.append("\n## Closed-loop operation over a query stream\n")
        out.append("Means over rounds 30-39 (late loop), 6 runs per dataset, 40 rounds.\n")
        out.append("| Audit rate | Policy | UAV | MAE | Dishonest share | Trust error | Owners audited |")
        out.append("| --- | --- | --- | --- | --- | --- | --- |")
        g = defaultdict(list)
        for r in loop_rows:
            if int(r["round"]) >= 30:
                g[(float(r["audit_rate"]), r["policy"])].append(r)
        for key in sorted(g):
            v = g[key]
            f = lambda c: st.mean([float(x[c]) for x in v])
            out.append(f"| {key[0]:g} | {key[1]} | {f('uav'):.3f} | {f('mae'):.2f} | {100*f('dishonest_share'):.1f}% | {f('trust_error'):.3f} | {f('owners_audited'):.0f} |")

    # ---------------- gamma sweep ----------------
    rows = load(f"{args.results}/privacy/group_privacy_cost.csv")
    if rows and any("gamma" in r["mechanism"] for r in rows):
        out.append("\n## Owner-level release: clipping norm sweep\n")
        g = defaultdict(list)
        for r in rows:
            if r["mechanism"].startswith("owner_level_avg"):
                g[(r["dataset"], r["mechanism"], float(r["epsilon_unit"]))].append(float(r["mae"]))
        out.append("| Dataset | Mechanism | epsilon | MAE |")
        out.append("| --- | --- | --- | --- |")
        for key in sorted(g):
            out.append(f"| {key[0]} | {key[1]} | {key[2]:g} | {st.mean(g[key]):.2f} |")

    write(f"{args.results}/round2_summary.md", "\n".join(out) + "\n")


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--results", default="results")
    args = parser.parse_args()
    summarize(args)


if __name__ == "__main__":
    main()
