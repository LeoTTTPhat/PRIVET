#!/usr/bin/env python3
"""Summarize the main studies into one markdown summary per study.

Consumes the CSV outputs of ``run_sota_baselines``, ``run_group_privacy``,
``run_noniid_shift``, ``run_strategic_audit`` and ``run_energy_calibration`` and
writes one markdown summary per study next to its CSVs. With ``--tex DIR`` it
also writes LaTeX table bodies into DIR.

Example:
    python3 scripts/summarize_revision.py
"""

from __future__ import annotations

import argparse
import csv
import math
import os
import statistics as st
from collections import defaultdict


def read(path: str) -> list[dict]:
    if not os.path.exists(path):
        return []
    with open(path, newline="", encoding="utf-8") as handle:
        return list(csv.DictReader(handle))


def mean_ci(values: list[float]) -> tuple[float, float]:
    if not values:
        return float("nan"), float("nan")
    m = st.mean(values)
    if len(values) < 2:
        return m, 0.0
    return m, 1.96 * st.pstdev(values) / math.sqrt(len(values))


def paired(cells: dict, method: str, ref: str, field: str, keep=lambda k: True) -> tuple[float, float, int]:
    diffs = [
        float(c[method][field]) - float(c[ref][field])
        for k, c in cells.items()
        if keep(k) and method in c and ref in c
    ]
    m, ci = mean_ci(diffs)
    return m, ci, len(diffs)


def write(path: str, text: str) -> None:
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as handle:
        handle.write(text)
    print(f"wrote {path}")


def write_tex(tex_dir: str, name: str, text: str) -> None:
    """LaTeX table bodies are optional: written only when --tex names a directory."""
    if tex_dir:
        write(f"{tex_dir}/{name}", text)


# --------------------------------------------------------------------------
# 1. state-of-the-art comparison
# --------------------------------------------------------------------------

def summarize_sota(args) -> None:
    rows = read(f"{args.results}/sota/sota_baselines.csv")
    if not rows:
        return
    cells: dict[tuple, dict] = defaultdict(dict)
    for r in rows:
        cells[(r["dataset"], r["scenario"], r["run"])][r["method"]] = r
    datasets = ["UCI-HAR", "METR-LA", "PEMS-BAY"]
    methods = sorted({r["method"] for r in rows})
    family = {r["method"]: r["family"] for r in rows}

    stats: dict[str, dict[str, tuple[float, float]]] = {}
    ranks: dict[str, list[int]] = defaultdict(list)
    for key, cell in cells.items():
        order = sorted(cell.items(), key=lambda kv: -float(kv[1]["uav"]))
        for position, (m, _) in enumerate(order, start=1):
            ranks[m].append(position)
    for m in methods:
        stats[m] = {}
        for d in datasets:
            vals = [float(c[m]["uav"]) for k, c in cells.items() if k[0] == d and m in c]
            stats[m][d] = mean_ci(vals)

    ref = "PRIVET-A"
    lines = ["# State-of-the-Art Constrained Selection Comparison", ""]
    lines.append("Unified adjusted value (UAV), mean +/- 95% CI over scenarios and runs.")
    lines.append("Paired columns give the mean difference against PRIVET-A in the same cell; * marks a CI excluding zero.")
    lines.append("")
    lines.append("| Method | Family | UCI-HAR | METR-LA | PEMS-BAY | Mean rank | Paired vs PRIVET-A (HAR) | Paired vs PRIVET-A (traffic) |")
    lines.append("| --- | --- | --- | --- | --- | --- | --- | --- |")
    tex = []
    for m in sorted(methods, key=lambda m: st.mean(ranks[m])):
        har_diff = paired(cells, m, ref, "uav", lambda k: k[0] == "UCI-HAR")
        tra_diff = paired(cells, m, ref, "uav", lambda k: k[0] != "UCI-HAR")
        cells_txt = []
        for d in datasets:
            mu, ci = stats[m][d]
            cells_txt.append(f"{mu:.3f}±{ci:.3f}")
        star = lambda t: "*" if abs(t[0]) > t[1] > 0 else ""
        lines.append(
            f"| {m} | {family[m]} | " + " | ".join(cells_txt) +
            f" | {st.mean(ranks[m]):.1f} | {har_diff[0]:+.4f}{star(har_diff)} | {tra_diff[0]:+.4f}{star(tra_diff)} |"
        )
        tex.append(
            f"{m} & {family[m]} & {stats[m]['UCI-HAR'][0]:.3f} & {stats[m]['METR-LA'][0]:.3f} & "
            f"{stats[m]['PEMS-BAY'][0]:.3f} & {st.mean(ranks[m]):.1f} & {tra_diff[0]:+.4f}{star(tra_diff)} \\\\"
        )
    write(f"{args.results}/sota/sota_summary.md", "\n".join(lines) + "\n")
    write_tex(args.tex, "sota_table.tex", "\n".join(tex) + "\n")

    # per-scenario ranks
    per = ["", "## Rank of PRIVET-A and PRIVET by scenario (UAV)", "",
           "| Dataset | Scenario | Best method | PRIVET-A rank | PRIVET rank | Oort rank | FedCS rank |",
           "| --- | --- | --- | --- | --- | --- | --- |"]
    grouped = defaultdict(lambda: defaultdict(list))
    for r in rows:
        grouped[(r["dataset"], r["scenario"])][r["method"]].append(float(r["uav"]))
    for key in sorted(grouped):
        means = {m: st.mean(v) for m, v in grouped[key].items()}
        order = sorted(means.items(), key=lambda kv: -kv[1])
        rank = {m: i + 1 for i, (m, _) in enumerate(order)}
        per.append(
            f"| {key[0]} | {key[1]} | {order[0][0]} ({order[0][1]:.3f}) | {rank['PRIVET-A']} | {rank['PRIVET']} | {rank['Oort']} | {rank['FedCS']} |"
        )
    with open(f"{args.results}/sota/sota_summary.md", "a", encoding="utf-8") as handle:
        handle.write("\n".join(per) + "\n")

    # efficiency
    eff = defaultdict(list)
    for r in rows:
        eff[r["method"]].append((float(r["evaluations"]), float(r["select_ms"])))
    eff_lines = ["", "## Selection cost", "", "| Method | Score evaluations | Selection ms |", "| --- | --- | --- |"]
    for m in sorted(eff, key=lambda m: st.mean([e[0] for e in eff[m]])):
        eff_lines.append(f"| {m} | {st.mean([e[0] for e in eff[m]]):.0f} | {st.mean([e[1] for e in eff[m]]):.3f} |")
    with open(f"{args.results}/sota/sota_summary.md", "a", encoding="utf-8") as handle:
        handle.write("\n".join(eff_lines) + "\n")


def summarize_kappa(args) -> None:
    rows = read(f"{args.results}/sota/sota_kappa_sweep.csv")
    if not rows:
        return
    cells = defaultdict(dict)
    for r in rows:
        cells[(r["dataset"], r["scenario"], r["run"])][r["method"]] = r
    lines = ["# PRIVET-A density-normalization sensitivity (kappa)", "",
             "Paired UAV difference against kappa = 1 (the default), mean +/- 95% CI.", "",
             "| Method | HAR | Traffic |", "| --- | --- | --- |"]
    for m in sorted({r["method"] for r in rows}):
        if not (m.startswith("PRIVET") or m == "MKG"):
            continue
        h = paired(cells, m, "PRIVET-A", "uav", lambda k: k[0] == "UCI-HAR")
        t = paired(cells, m, "PRIVET-A", "uav", lambda k: k[0] != "UCI-HAR")
        lines.append(f"| {m} | {h[0]:+.4f} ± {h[1]:.4f} | {t[0]:+.4f} ± {t[1]:.4f} |")
    write(f"{args.results}/sota/kappa_summary.md", "\n".join(lines) + "\n")


# --------------------------------------------------------------------------
# 2. group privacy
# --------------------------------------------------------------------------

def summarize_group_privacy(args) -> None:
    acct = read(f"{args.results}/privacy/group_privacy_accounting.csv")
    cost = read(f"{args.results}/privacy/group_privacy_cost.csv")
    if not acct and not cost:
        return
    lines = ["# Group Privacy for DP Traffic Forecasting", "", "## Analytic accounting", "",
             "Group size k = 1 (one traffic window), 13 (one raw 5-minute reading, which appears in 12 lag",
             "features plus one target), and 140 (all windows contributed by one sensor owner).", "",
             "| eps_record | k | eps (linear sensitivity) | eps (zCDP) | log10 delta (black-box group bound) |",
             "| --- | --- | --- | --- | --- |"]
    for r in acct:
        lines.append(
            f"| {float(r['eps_record']):.1f} | {r['group_size']} | {float(r['eps_linear_sensitivity']):.2f} | "
            f"{float(r['eps_zcdp']):.2f} | {float(r['log10_delta_blackbox']):.1f} |"
        )
    tex_acct = [
        f"{float(r['eps_record']):.1f} & {r['group_size']} & {float(r['eps_linear_sensitivity']):.1f} & "
        f"{float(r['eps_zcdp']):.1f} & {float(r['log10_delta_blackbox']):.1f} \\\\"
        for r in acct
    ]

    grouped = defaultdict(list)
    for r in cost:
        grouped[(r["dataset"], r["mechanism"], r["privacy_unit"], float(r["epsilon_unit"]))].append(float(r["mae"]))
    lines += ["", "## Measured forecasting cost (MAE, mean +/- 95% CI over runs and noise draws)", "",
              "| Dataset | Mechanism | Unit | epsilon (unit) | epsilon (record) | MAE |", "| --- | --- | --- | --- | --- | --- |"]
    eps_rec = {}
    for r in cost:
        eps_rec[(r["dataset"], r["mechanism"], r["privacy_unit"], float(r["epsilon_unit"]))] = r["epsilon_record"]
    tex_cost = []
    for key in sorted(grouped, key=lambda k: (k[0], k[1], k[3])):
        m, ci = mean_ci(grouped[key])
        rec = eps_rec[key]
        rec_txt = "n/a" if rec in ("nan", "") else (f"{float(rec):.4f}" if float(rec) != float("inf") else "inf")
        lines.append(f"| {key[0]} | {key[1]} | {key[2]} | {key[3]:g} | {rec_txt} | {m:.3f} ± {ci:.3f} |")
        tex_cost.append(f"{key[0]} & {key[1]} & {key[3]:g} & {rec_txt} & {m:.2f} \\\\")
    write(f"{args.results}/privacy/group_privacy_summary.md", "\n".join(lines) + "\n")
    write_tex(args.tex, "group_privacy_accounting.tex", "\n".join(tex_acct) + "\n")
    write_tex(args.tex, "group_privacy_cost.tex", "\n".join(tex_cost) + "\n")


# --------------------------------------------------------------------------
# 3. non-IID shift
# --------------------------------------------------------------------------

def summarize_shift(args) -> None:
    rows = read(f"{args.results}/shift/noniid_shift.csv")
    if not rows:
        return
    grouped = defaultdict(lambda: defaultdict(list))
    for r in rows:
        grouped[(r["dataset"], r["shift"])][r["method"]].append(r)
    lines = ["# Non-IID and Distribution-Shift Robustness", "",
             "UAV and task metric per shift setting (HAR: macro-F1; traffic: MAE).", "",
             "| Dataset | Shift | Method | UAV | Task metric | Selection stability | rho(est, realized) |",
             "| --- | --- | --- | --- | --- | --- | --- |"]
    tex = []
    for key in sorted(grouped):
        for m, vs in sorted(grouped[key].items(), key=lambda kv: -st.mean([float(v["uav"]) for v in kv[1]])):
            uav, ci = mean_ci([float(v["uav"]) for v in vs])
            task = st.mean([float(v["task_metric"]) for v in vs])
            stab = st.mean([float(v["selection_stability"]) for v in vs if v["selection_stability"] not in ("", "nan")])
            rhos = [float(v["est_realized_spearman"]) for v in vs if v["est_realized_spearman"] not in ("", "nan") and float(v["est_realized_spearman"]) == float(v["est_realized_spearman"])]
            rho = st.mean(rhos) if rhos else float("nan")
            lines.append(f"| {key[0]} | {key[1]} | {m} | {uav:.4f} ± {ci:.4f} | {task:.4f} | {stab:.3f} | {rho:.3f} |")
            if key[0] == "UCI-HAR":
                tex.append(f"{key[1].replace('dirichlet_', 'alpha=')} & {m} & {uav:.3f} & {task:.3f} & {rho if rho == rho else float('nan'):.2f} \\\\")
    write(f"{args.results}/shift/shift_summary.md", "\n".join(lines) + "\n")
    write_tex(args.tex, "shift_table.tex", "\n".join(tex) + "\n")


# --------------------------------------------------------------------------
# 4. strategic manipulation and audits
# --------------------------------------------------------------------------

def summarize_strategic(args) -> None:
    rows = read(f"{args.results}/strategic/strategic_audit.csv")
    if not rows:
        return
    base = defaultdict(list)
    for r in rows:
        if r["attack"] == "none":
            base[(r["dataset"], r["run"], float(r["audit_prob"]))].append(r)
    truthful = {k: st.mean([float(v["strategic_payoff"]) for v in vs]) for k, vs in base.items()}
    truthful_uav = {k: st.mean([float(v["platform_uav"]) for v in vs]) for k, vs in base.items()}

    grouped = defaultdict(list)
    for r in rows:
        grouped[(r["attack"], float(r["theta"]), float(r["audit_prob"]))].append(r)
    lines = ["# Strategic Misreporting and Audit Deterrence", "",
             "Payoffs are per strategic owner over 10 query rounds, in units of the per-query reward budget.",
             "Gain is measured against the truthful profile in the same cell; platform delta is the change in",
             "unified adjusted value.", "",
             "| Attack | theta | audit p | detect q | Strategic payoff | Gain vs truthful | Honest payoff | Selection rate | Platform UAV delta |",
             "| --- | --- | --- | --- | --- | --- | --- | --- | --- |"]
    tex = []
    for key in sorted(grouped, key=lambda k: (k[0], k[1], k[2])):
        vs = grouped[key]
        payoff = st.mean([float(v["strategic_payoff"]) for v in vs])
        gain = st.mean([
            float(v["strategic_payoff"]) - truthful[(v["dataset"], v["run"], float(v["audit_prob"]))]
            for v in vs
        ])
        honest = st.mean([float(v["honest_payoff"]) for v in vs])
        sel = st.mean([float(v["strategic_selection_rate"]) for v in vs])
        duav = st.mean([
            float(v["platform_uav"]) - truthful_uav[(v["dataset"], v["run"], float(v["audit_prob"]))]
            for v in vs
        ])
        q = st.mean([float(v["detect_power"]) for v in vs])
        lines.append(
            f"| {key[0]} | {key[1]:g} | {key[2]:g} | {q:.2f} | {payoff:+.4f} | {gain:+.4f} | {honest:+.4f} | {sel:.2f} | {duav:+.4f} |"
        )
        if key[0] in ("combined", "utility", "latency") and key[1] in (0.0, 0.3):
            tex.append(f"{key[0]} & {key[1]:g} & {key[2]:g} & {gain:+.4f} & {sel:.2f} & {duav:+.4f} \\\\")
    # break-even audit probability: smallest p at which the manipulation gain turns negative
    curves = defaultdict(dict)
    for key in grouped:
        attack, theta, p_audit = key
        vs = grouped[key]
        gain = st.mean([
            float(v["strategic_payoff"]) - truthful[(v["dataset"], v["run"], float(v["audit_prob"]))]
            for v in vs
        ])
        curves[(attack, theta)][p_audit] = gain
    lines += ["", "## Break-even audit probability p* (linear interpolation of gain vs p)", "",
              "| Attack | theta | p* | Gain at p=0 |", "| --- | --- | --- | --- |"]
    for (attack, theta), curve in sorted(curves.items()):
        if attack == "none":
            continue
        ps = sorted(curve)
        star = float("nan")
        for lo, hi in zip(ps, ps[1:]):
            if curve[lo] > 0 >= curve[hi]:
                star = lo + (hi - lo) * curve[lo] / (curve[lo] - curve[hi])
                break
        if curve[ps[0]] <= 0:
            star = 0.0
        lines.append(f"| {attack} | {theta:g} | {star:.3f} | {curve[ps[0]]:+.4f} |")

    write(f"{args.results}/strategic/strategic_summary.md", "\n".join(lines) + "\n")
    write_tex(args.tex, "strategic_table.tex", "\n".join(tex) + "\n")


# --------------------------------------------------------------------------
# 5. energy calibration
# --------------------------------------------------------------------------

def summarize_energy(args) -> None:
    profile = read(f"{args.results}/energy/energy_profile.csv")
    sens = read(f"{args.results}/energy/energy_sensitivity.csv")
    if not profile and not sens:
        return
    grouped = defaultdict(list)
    for r in profile:
        grouped[(r["payload"], r["device_class"])].append(r)
    lines = ["# Energy Model Calibration and Sensitivity", "", "## Modeled energy per private contribution", "",
             "| Payload | Device class | Energy mJ (pool mean) | Energy mJ (selected) | Tx share | Idle share | CPU share |",
             "| --- | --- | --- | --- | --- | --- | --- |"]
    tex_profile = []
    for key in sorted(grouped):
        vs = grouped[key]
        f = lambda c: st.mean([float(v[c]) for v in vs])
        lines.append(
            f"| {key[0]} | {key[1]} | {f('energy_mj_mean'):.2f} | {f('energy_mj_selected'):.2f} | "
            f"{f('tx_share'):.3f} | {f('idle_share'):.3f} | {f('cpu_share'):.5f} |"
        )
        tex_profile.append(
            f"{key[0].replace('_release','')} & {key[1].replace('_','-')} & {f('energy_mj_mean'):.1f} & "
            f"{f('tx_share'):.2f} & {f('idle_share'):.2f} \\\\"
        )

    sgroup = defaultdict(list)
    for r in sens:
        mode = "coefficient noise" if r["mode"] == "coefficient_noise" else "class mismatch"
        sgroup[(r["payload"], r["device_class"], mode)].append(r)
    lines += ["", "## Selection sensitivity to coefficient error", "",
              "| Payload | Device class | Perturbation | Jaccard | Kendall tau | UAV delta |",
              "| --- | --- | --- | --- | --- | --- |"]
    tex_sens = []
    for key in sorted(sgroup):
        vs = sgroup[key]
        f = lambda c: st.mean([float(v[c]) for v in vs if v[c] not in ("", "nan")])
        lines.append(
            f"| {key[0]} | {key[1]} | {key[2]} | {f('jaccard'):.3f} | {f('kendall_tau'):.3f} | {f('uav_delta'):+.4f} |"
        )
        tex_sens.append(
            f"{key[0].replace('_release','')} & {key[1].replace('_','-')} & {key[2]} & {f('jaccard'):.3f} & {f('kendall_tau'):.3f} & {f('uav_delta'):+.4f} \\\\"
        )
    write(f"{args.results}/energy/energy_summary.md", "\n".join(lines) + "\n")
    write_tex(args.tex, "energy_profile.tex", "\n".join(tex_profile) + "\n")
    write_tex(args.tex, "energy_sensitivity.tex", "\n".join(tex_sens) + "\n")


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--results", default="results")
    parser.add_argument("--tex", default="", help="optional directory for LaTeX table bodies")
    args = parser.parse_args()
    summarize_sota(args)
    summarize_kappa(args)
    summarize_group_privacy(args)
    summarize_shift(args)
    summarize_strategic(args)
    summarize_energy(args)


if __name__ == "__main__":
    main()
