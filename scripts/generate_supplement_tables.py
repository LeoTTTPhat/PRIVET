#!/usr/bin/env python3
"""Generate the LaTeX result tables and figures from the CSVs.

Reads the CSV outputs under results/ and writes one LaTeX fragment containing
every result table, so each reported number is generated rather than
transcribed. Each table answers one question; where a question has several
parts, the parts are stacked as panels (a), (b), ... inside one float rather
than split across separate tables.

Example:
    python3 scripts/generate_supplement_tables.py --out supplement_tables.tex
    python3 scripts/generate_supplement_tables.py --inject path/to/document.tex

With --inject, the tables replace the text between the generated-table markers
of the target document, and each generated figure replaces the text between its
own pair of generated-figure markers when that pair is present.
"""

from __future__ import annotations

import argparse
import csv
import math
import os
import statistics as st
from collections import defaultdict


BEGIN_MARKER = "% BEGIN generated tables (scripts/generate_supplement_tables.py) -- do not edit by hand"
END_MARKER = "% END generated tables"


def figure_markers(name: str) -> tuple[str, str]:
    return (f"% BEGIN generated figure {name} (scripts/generate_supplement_tables.py) -- do not edit by hand",
            f"% END generated figure {name}")


def read(path: str) -> list[dict]:
    if not os.path.exists(path):
        return []
    with open(path, newline="", encoding="utf-8") as handle:
        return list(csv.DictReader(handle))


def table(caption: str, label: str, spec: str, header: list[str], rows: list[list[str]], tabcolsep: str = "3pt") -> str:
    out = [
        "\\begin{table}[H]", "\\centering", f"\\caption{{{caption}}}", f"\\label{{{label}}}",
        "\\scriptsize", f"\\setlength{{\\tabcolsep}}{{{tabcolsep}}}",
        f"\\begin{{tabular}}{{{spec}}}", "\\toprule",
        " & ".join(header) + " \\\\", "\\midrule",
    ]
    out += [" & ".join(r) + " \\\\" for r in rows]
    out += ["\\bottomrule", "\\end{tabular}", "\\end{table}", ""]
    return "\n".join(out)


def panel(title: str, spec: str, header: list[str] | str, rows: list[list[str] | str], tabcolsep: str = "3pt") -> dict:
    """One stacked panel. A string header or row is emitted verbatim (for grouped headers)."""
    return {"title": title, "spec": spec, "header": header, "rows": rows, "sep": tabcolsep}


def panel_table(caption: str, label: str, panels: list[dict]) -> str:
    out = ["\\begin{table}[H]", "\\centering", f"\\caption{{{caption}}}", f"\\label{{{label}}}", "\\scriptsize"]
    for i, p in enumerate(panels):
        if i:
            out.append("\\par\\medskip")
        if p["title"]:
            out.append(f"\\suppanel{{{p['title']}}}")
        out += [f"\\setlength{{\\tabcolsep}}{{{p['sep']}}}", f"\\begin{{tabular}}{{{p['spec']}}}", "\\toprule"]
        header = p["header"]
        out.append(header if isinstance(header, str) else " & ".join(header) + " \\\\")
        out.append("\\midrule")
        out += [r if isinstance(r, str) else " & ".join(r) + " \\\\" for r in p["rows"]]
        out += ["\\bottomrule", "\\end{tabular}"]
    out += ["\\end{table}", ""]
    return "\n".join(out)


def break_even(curve: dict[float, float]) -> float:
    """Audit probability at which the mean manipulation gain crosses zero (linear interpolation)."""
    ps = sorted(curve)
    star = 0.0 if curve[ps[0]] <= 0 else float("nan")
    for lo, hi in zip(ps, ps[1:]):
        if curve[lo] > 0 >= curve[hi]:
            star = lo + (hi - lo) * curve[lo] / (curve[lo] - curve[hi])
            break
    return star


SHORT = {
    "PRIVET-M": "PRIVET-M",
    "MKG": "PRIVET-N",
    "PRIVET-A": "PRIVET-A",
    "PRIVET": "PRIVET",
    "Objective-greedy": "Objective",
    "Lagrangian": "Lagrangian",
    "MSensing-auction": "MSensing",
    "PE-Greedy": "PE-Greedy",
    "CELF": "CELF",
    "HFEL-incentive": "HFEL",
    "FedCS": "FedCS",
    "Oort": "Oort",
    "Utility-only": "Utility",
    "Random": "Random",
    "PRIVET-C": "PRIVET-C",
    "PRIVET-S": "PRIVET-S",
}


def sota_scenario_table(results: str) -> str:
    """Per-scenario unified adjusted value behind Table 1 of the main paper."""
    rows = read(f"{results}/sota/sota_baselines.csv")
    if not rows:
        return ""
    grouped = defaultdict(lambda: defaultdict(list))
    for r in rows:
        grouped[(r["dataset"], r["scenario"])][r["method"]].append(float(r["uav"]))
    cols = ["PRIVET-M", "MKG", "PRIVET-A", "PRIVET", "Objective-greedy", "Oort", "FedCS"]
    body = []
    for key in sorted(grouped):
        means = {m: st.mean(v) for m, v in grouped[key].items()}
        best = max(means.values())
        cells = []
        for m in cols:
            txt = f"{means[m]:.3f}"
            cells.append(f"\\best{{{txt}}}" if abs(means[m] - best) < 1e-9 else txt)
        scenario = {
            "deadline_tight": "deadline", "dropout_30": "dropout", "iot_network": "network",
            "observed_trace": "obs. trace", "privacy_strict": "privacy", "budget_limited": "budget",
            "main": "main",
        }.get(key[1], key[1].replace("_", " "))
        body.append([key[0].replace("UCI-HAR", "HAR").replace("METR-LA", "METR").replace("PEMS-BAY", "PEMS"),
                     scenario] + cells)
    return table(
        "Unified adjusted value by dataset and scenario (higher is better).",
        "tab:supp-sota-scenario", "ll" + "r" * len(cols),
        ["Data", "Scen.", "PRIV-M", "PRIV-N", "PRIV-A", "PRIVET", "Obj.", "Oort", "FedCS"], body, "1.6pt",
    ) + "\n"


def selection_table(results: str) -> str:
    """Cost per query, exact-enumeration optimality, and scaling of the selection layer."""
    panels = []
    rows = read(f"{results}/sota/sota_baselines.csv")
    if rows:
        eff = defaultdict(list)
        for r in rows:
            eff[r["method"]].append((float(r["evaluations"]), float(r["select_ms"])))
        body = [
            [SHORT[m], f"{st.mean([e[0] for e in eff[m]]):.0f}", f"{st.mean([e[1] for e in eff[m]]):.3f}"]
            for m in sorted(eff, key=lambda m: st.mean([e[0] for e in eff[m]]))
        ]
        panels.append(panel("(a) Cost per query in the main comparison", "lrr",
                            ["Method", "Evaluations", "Time (ms)"], body))

    rows = read(f"{results}/exact/exact_gap.csv")
    if rows:
        g = defaultdict(list)
        for r in rows:
            g[r["method"]].append(r)
        body = []
        for m, v in sorted(g.items(), key=lambda kv: -st.mean([float(x["surrogate_ratio"]) for x in kv[1]])):
            f = lambda c: st.mean([float(x[c]) for x in v])
            body.append([SHORT.get(m, m), f"{f('surrogate_ratio'):.3f}", f"{f('uav'):.3f}",
                         f"{f('uav_opt_metric'):.3f}", f"{f('uav_gap_to_metric_opt'):.3f}"])
        panels.append(panel("(b) Exact enumeration on small instances", "lrrrr",
                            ["Method", "Surrogate ratio", "UAV", "UAV optimum", "Gap"], body))

    rows = read(f"{results}/scale/scale_study.csv")
    if rows:
        g = defaultdict(list)
        for r in rows:
            g[(int(r["pool"]), r["method"])].append(r)
        methods = ["PRIVET-N", "PRIVET-M", "PRIVET-M+screen"]
        body = []
        for n in sorted({k[0] for k in g}):
            f = lambda m, c: st.mean([float(x[c]) for x in g[(n, m)]])
            body.append([f"{n:,}".replace(",", "{,}"),
                         *[f"{f(m, 'metric_value'):.3f}" for m in methods],
                         *[f"{f(m, 'select_ms'):.1f}" for m in methods],
                         *[f"{f(m, 'selected'):.1f}" for m in methods[:2]]])
        header = ("& \\multicolumn{3}{c}{Achieved value} & \\multicolumn{3}{c}{Time (ms)} "
                  "& \\multicolumn{2}{c}{Owners} \\\\ \\cmidrule(lr){2-4}\\cmidrule(lr){5-7}\\cmidrule(lr){8-9}\n"
                  "Pool & N & M & M+s & N & M & M+s & N & M \\\\")
        panels.append(panel(
            "(c) Synthetic pools; N: PRIVET-N, M: PRIVET-M, M+s: PRIVET-M after an additive screen to 64 candidates",
            "rrrrrrrrr", header, body, "2.4pt"))
    if not panels:
        return ""
    return panel_table("Cost, optimality, and scaling of the selection layer.", "tab:supp-selection", panels) + "\n"


def privacy_unit_table(results: str) -> str:
    """Group-privacy accounting of the record-level release and the measured cost of each privacy unit."""
    acct = read(f"{results}/privacy/group_privacy_accounting.csv")
    cost = read(f"{results}/privacy/group_privacy_cost.csv")
    panels = []
    if acct:
        by = {(float(r["eps_record"]), int(r["group_size"])): r for r in acct}
        ks = sorted({k for _, k in by})
        header = (" & " + " & ".join(f"\\multicolumn{{3}}{{c}}{{$k={k}$}}" for k in ks) + " \\\\ "
                  + "".join(f"\\cmidrule(lr){{{2 + 3 * i}-{4 + 3 * i}}}" for i in range(len(ks))) + "\n"
                  + "$\\epsilon_1$" + " & sens. & zCDP & $\\log_{10}\\delta_k$" * len(ks) + " \\\\")
        body = []
        for e in sorted({e for e, _ in by}):
            cells = [f"{e:.1f}"]
            for k in ks:
                r = by[(e, k)]
                cells += [f"{float(r['eps_linear_sensitivity']):.1f}", f"{float(r['eps_zcdp']):.1f}",
                          f"{float(r['log10_delta_blackbox']):.1f}"]
            body.append(cells)
        panels.append(panel("(a) Record-level release as a group statement over $k$ records: $\\epsilon_k$ under "
                            "sensitivity scaling and zCDP, and the black-box $\\log_{10}\\delta_k$", "r" + "rrr" * len(ks),
                            header, body, "2pt"))
    if cost:
        grouped = defaultdict(lambda: defaultdict(list))
        units = {}
        for r in cost:
            grouped[(r["dataset"], r["mechanism"])][float(r["epsilon_unit"])].append(float(r["mae"]))
            units[r["mechanism"]] = r["privacy_unit"]
        order = ["record_dp", "group_privacy_reading", "group_privacy_naive", "owner_level_avg",
                 "owner_level_avg_gamma0.5", "owner_level_avg_gamma2", "owner_level_avg_gamma4",
                 "owner_level_avg_noiseless", "non_private"]
        mechs = [m for m in order if m in units] + sorted(m for m in units if m not in order)
        label = {
            "record_dp": "record DP", "group_privacy_reading": "group privacy",
            "group_privacy_naive": "group privacy", "owner_level_avg": "owner-level avg., $\\Gamma{=}1$",
            "owner_level_avg_noiseless": "owner-level avg., noiseless", "non_private": "non-private",
        }
        for g_ in ("0.5", "2", "4"):
            label[f"owner_level_avg_gamma{g_}"] = f"owner-level avg., $\\Gamma{{=}}{g_}$"
        eps_cols = sorted({e for d in grouped.values() for e in d if math.isfinite(e)})
        header = "Mechanism & Unit & " + " & ".join(
            f"$\\epsilon{{=}}{e:g}$" if i == 0 else f"{e:g}" for i, e in enumerate(eps_cols)) + " \\\\"
        body = []
        for ds in sorted({k[0] for k in grouped}):
            body.append(f"\\multicolumn{{{2 + len(eps_cols)}}}{{l}}{{\\textit{{{ds}}}}} \\\\")
            for m in mechs:
                cells = grouped.get((ds, m))
                if not cells:
                    continue
                row = [label.get(m, m.replace("_", " ")), units[m]]
                finite = [e for e in cells if math.isfinite(e)]
                if not finite:
                    val = st.mean(next(iter(cells.values())))
                    row.append(f"\\multicolumn{{{len(eps_cols)}}}{{c}}{{{val:.2f} at $\\epsilon=\\infty$}}")
                else:
                    row += [f"{st.mean(cells[e]):.2f}" if e in cells else "---" for e in eps_cols]
                body.append(row)
        panels.append(panel("(b) Test MAE by mechanism and budget $\\epsilon$ of the stated unit",
                            "ll" + "r" * len(eps_cols), header, body, "2.5pt"))
    if not panels:
        return ""
    return panel_table("Accounting and measured cost of the privacy unit.", "tab:supp-privacy-unit", panels) + "\n"


def profile_robustness_table(results: str) -> str:
    """The comparison under alternative privacy-cost models and DP-noisy utility feedback."""
    panels = []
    body = []
    for model in ["volume", "flat", "diversity"]:
        rows = read(f"{results}/ablation/privacy_model_{model}.csv")
        if not rows:
            continue
        cells = defaultdict(dict)
        for r in rows:
            cells[(r["dataset"], r["scenario"], r["run"])][r["method"]] = r
        for wl, keep in [("HAR", lambda k: k[0] == "UCI-HAR"), ("traffic", lambda k: k[0] != "UCI-HAR")]:
            vals = []
            for m in ["Oort", "FedCS", "Utility-only", "PRIVET-A", "Objective-greedy"]:
                d = [float(c[m]["uav"]) - float(c["MKG"]["uav"]) for k, c in cells.items() if keep(k)]
                vals.append(f"${st.mean(d):+.4f}$")
            body.append([model, wl] + vals)
    if body:
        panels.append(panel("(a) Privacy-cost model: paired UAV difference against PRIVET-N", "ll" + "r" * 5,
                            ["Model", "Data", "Oort", "FedCS", "Utility", "PRIVET-A", "Objective"], body, "2.4pt"))

    body = []
    for tag, path in [("non-private", f"{results}/sota/sota_baselines.csv"),
                      ("$\\epsilon_u=4$", f"{results}/ablation/dp_utility_eps4.csv"),
                      ("$\\epsilon_u=1$", f"{results}/ablation/dp_utility_eps1.csv")]:
        rows = read(path)
        if not rows:
            continue
        vals = []
        for m in ["MKG", "PRIVET-A", "Objective-greedy", "Oort", "FedCS"]:
            v = [float(r["uav"]) for r in rows if r["method"] == m and r["dataset"] != "UCI-HAR"]
            vals.append(f"{st.mean(v):.3f}")
        body.append([tag] + vals)
    if body:
        panels.append(panel("(b) Traffic UAV when selecting on DP utility estimates", "l" + "r" * 5,
                            ["Utility feedback", "PRIVET-N", "PRIVET-A", "Objective", "Oort", "FedCS"], body))
    if not panels:
        return ""
    return panel_table("Robustness of the comparison to profile construction.", "tab:supp-profile-robust", panels) + "\n"


def weight_sensitivity_table(results: str) -> str:
    """Sensitivity to the metric's resource weight and to the residual density scale."""
    panels = []
    rows = read(f"{results}/sota/sota_baselines.csv")
    if rows:
        lams = [0.0, 0.05, 0.10, 0.20, 0.30]
        ranks = {}
        for lam in lams:
            cells = defaultdict(list)
            for r in rows:
                uav = (float(r["task_quality"]) * float(r["query_success"]) * float(r["avg_trust"])
                       - lam * (float(r["privacy_use"]) + float(r["cost_use"]) + float(r["latency_use"])))
                cells[(r["dataset"], r["scenario"], r["run"])].append((r["method"], uav))
            rk = defaultdict(list)
            for group in cells.values():
                for pos, (m, _) in enumerate(sorted(group, key=lambda kv: -kv[1]), start=1):
                    rk[m].append(pos)
            ranks[lam] = {m: st.mean(v) for m, v in rk.items()}
        body = [[SHORT.get(m, m)] + [f"{ranks[l][m]:.1f}" for l in lams]
                for m in sorted(ranks[0.10], key=lambda m: ranks[0.10][m])]
        panels.append(panel("(a) Mean rank under the unified adjusted value as $\\lambda_0$ varies",
                            "l" + "r" * len(lams), ["Method"] + [f"$\\lambda_0{{=}}{l:g}$" for l in lams], body))

    kappa = read(f"{results}/sota/sota_kappa_sweep.csv")
    if kappa:
        cells = defaultdict(dict)
        for r in kappa:
            cells[(r["dataset"], r["scenario"], r["run"])][r["method"]] = r
        body = []
        for m in sorted({r["method"] for r in kappa}):
            if not (m.startswith("PRIVET") or m == "MKG") or m == "PRIVET-M":
                continue
            out = []
            for keep in (lambda k: k[0] == "UCI-HAR", lambda k: k[0] != "UCI-HAR"):
                diffs = [
                    float(c[m]["uav"]) - float(c["PRIVET-A"]["uav"])
                    for k, c in cells.items() if keep(k) and m in c
                ]
                mu = st.mean(diffs)
                ci = 1.96 * st.pstdev(diffs) / math.sqrt(len(diffs))
                out.append(f"${mu:+.4f}\\pm{ci:.4f}$")
            body.append([m.replace("PRIVET-A(k=", "PRIVET-A ($\\vartheta$=").replace("MKG", "PRIVET-N"), *out])
        panels.append(panel("(b) Residual density scale $\\vartheta$: paired UAV difference against PRIVET-A",
                            "lrr", ["Rule", "HAR", "Traffic"], body))
    if not panels:
        return ""
    return panel_table("Sensitivity to the resource weight and the residual scale.", "tab:supp-weights", panels) + "\n"


def shift_table(results: str) -> str:
    """Dirichlet label skew on UCI HAR and temporal shift on traffic, one row per method."""
    rows = read(f"{results}/shift/noniid_shift.csv")
    if not rows:
        return ""
    har = defaultdict(lambda: defaultdict(list))
    tra = defaultdict(lambda: defaultdict(list))
    for r in rows:
        target = har if r["workload"] == "har" else tra
        target[r["method"]][(r["dataset"], r["shift"])].append(r)
    alphas = ["dirichlet_0.1", "dirichlet_0.3", "dirichlet_1", "dirichlet_10"]
    keys = [("METR-LA", "iid_offpeak"), ("METR-LA", "temporal_peak"), ("PEMS-BAY", "iid_offpeak"), ("PEMS-BAY", "temporal_peak")]

    def mean_of(vs: list[dict], col: str) -> str:
        return f"{st.mean([float(v[col]) for v in vs]):.3f}" if vs else "---"

    har_mean = {m: st.mean([float(v["uav"]) for vs in har[m].values() for v in vs]) for m in har}
    methods = sorted(har, key=lambda m: -har_mean[m]) + sorted(m for m in tra if m not in har)
    body = []
    for m in methods:
        cells = [mean_of(har[m][("UCI-HAR", a)], "uav") for a in alphas]
        cells += [mean_of(har[m][("UCI-HAR", a)], "task_metric") for a in (alphas[0], alphas[-1])]
        cells += [mean_of(tra[m][k], "uav") for k in keys]
        body.append([SHORT.get(m, m), *cells])
    header = [
        "& \\multicolumn{4}{c}{HAR, Dirichlet $\\alpha$} & \\multicolumn{2}{c}{HAR F1 at $\\alpha$} "
        "& \\multicolumn{2}{c}{METR-LA} & \\multicolumn{2}{c}{PEMS-BAY} \\\\ "
        "\\cmidrule(lr){2-5}\\cmidrule(lr){6-7}\\cmidrule(lr){8-9}\\cmidrule(lr){10-11}",
        "Method & 0.1 & 0.3 & 1 & 10 & 0.1 & 10 & iid & peak & iid & peak \\\\",
    ]
    return panel_table(
        "Non-IID owners: HAR label skew and traffic temporal shift.", "tab:supp-noniid",
        [panel("", "l" + "r" * 10, "\n".join(header), body, "1.6pt")],
    ) + "\n"


def strategic_table(results: str) -> str:
    """Manipulation gain by attack and audit probability, and the break-even surface of the combined attack."""
    panels = []
    rows = read(f"{results}/strategic/strategic_audit.csv")
    if rows:
        truthful = defaultdict(list)
        for r in rows:
            if r["attack"] == "none":
                truthful[(r["dataset"], r["run"], float(r["audit_prob"]))].append(float(r["strategic_payoff"]))
        base = {k: st.mean(v) for k, v in truthful.items()}
        gains = defaultdict(dict)
        for r in rows:
            if r["attack"] == "none":
                continue
            key = (r["attack"], float(r["theta"]))
            gains[key].setdefault(float(r["audit_prob"]), []).append(
                float(r["strategic_payoff"]) - base[(r["dataset"], r["run"], float(r["audit_prob"]))]
            )
        body = []
        for key in sorted(gains):
            curve = {p: st.mean(v) for p, v in gains[key].items()}
            star = break_even(curve)
            body.append([
                key[0].replace("_", " "), f"{key[1]:g}",
                *[f"{curve[p]:+.3f}" for p in [0.0, 0.25, 0.5, 1.0]],
                f"{star:.2f}" if star == star else "---",
            ])
        panels.append(panel("(a) Gain per strategic owner at audit probability $p$, and break-even rate $p^\\star$",
                            "llrrrrr", ["Attack", "$\\theta$", "$p{=}0$", "$p{=}.25$", "$p{=}.5$", "$p{=}1$", "$p^\\star$"],
                            body, "2.4pt"))

    rows = read(f"{results}/strategic/audit_surface.csv")
    if rows:
        base = defaultdict(list)
        for r in rows:
            if r["attack"] == "none":
                base[(r["dataset"], r["run"], float(r["audit_prob"]), float(r["theta0"]), float(r["deposit"]))].append(float(r["strategic_payoff"]))
        bm = {k: st.mean(v) for k, v in base.items()}
        gains = defaultdict(lambda: defaultdict(list))
        for r in rows:
            if r["attack"] != "combined" or abs(float(r["theta"]) - 0.3) > 1e-9:
                continue
            key = (float(r["theta0"]), float(r["deposit"]))
            gains[key][float(r["audit_prob"])].append(
                float(r["strategic_payoff"]) - bm[(r["dataset"], r["run"], float(r["audit_prob"]), float(r["theta0"]), float(r["deposit"]))])
        stars = {k: break_even({p: st.mean(v) for p, v in c.items()}) for k, c in gains.items()}
        deposits = sorted({d for _, d in stars})
        body = []
        for t0 in sorted({t for t, _ in stars}):
            cells = [f"{stars[(t0, d)]:.2f}" if (t0, d) in stars and stars[(t0, d)] == stars[(t0, d)] else "---" for d in deposits]
            body.append([f"{t0:g}"] + cells)
        panels.append(panel("(b) Break-even $p^\\star$ of the combined attack at $\\theta=0.3$",
                            "r" + "r" * len(deposits),
                            ["Detection scale $\\theta_0$"] + [f"$D={d:g}$" for d in deposits], body))
    if not panels:
        return ""
    return panel_table("Strategic manipulation under audits.", "tab:supp-strategic", panels) + "\n"


def closed_loop_table(results: str) -> str:
    """Closed-loop operation by audit rate, and its sensitivity to the dishonest-owner model."""
    panels = []
    loop = []
    for pv in ["0.10", "0.35", "1.00"]:
        loop += read(f"{results}/closed_loop/closed_loop_p{pv}.csv")
    if loop:
        g = defaultdict(list)
        for r in loop:
            if int(r["round"]) >= 30:
                g[(float(r["audit_rate"]), r["policy"])].append(r)
        body = []
        for key in sorted(g):
            v = g[key]
            f = lambda c: st.mean([float(x[c]) for x in v])
            body.append([f"{key[0]:g}", key[1].replace("+", " + "), f"{f('uav'):.3f}", f"{f('mae'):.2f}",
                         f"{100*f('dishonest_share'):.1f}\\%", f"{f('trust_error'):.3f}"])
        panels.append(panel("(a) Final ten of forty rounds, by audit rate and policy", "llrrrr",
                            ["Audit", "Policy", "UAV", "MAE", "Low-trust", "Trust err."], body, "2.6pt"))
    body = []
    for tag, path in [("15\\% dishonest", f"{results}/closed_loop/loop_dishonest0.15.csv"),
                      ("25\\% dishonest", f"{results}/closed_loop/closed_loop_p1.00.csv"),
                      ("35\\% dishonest", f"{results}/closed_loop/loop_dishonest0.35.csv"),
                      ("4\\,mph error", f"{results}/closed_loop/loop_corrupt4.0.csv"),
                      ("12\\,mph error", f"{results}/closed_loop/loop_corrupt12.0.csv")]:
        rows = read(path)
        if not rows:
            continue
        cells = []
        for pol in ["closed-loop+explore", "no-audit"]:
            v = [r for r in rows if r["policy"] == pol and int(r["round"]) >= 30]
            if not v:
                cells += ["---"] * 3
                continue
            f = lambda c: st.mean([float(x[c]) for x in v])
            cells += [f"{100*f('dishonest_share'):.1f}\\%", f"{f('trust_error'):.3f}", f"{f('mae'):.2f}"]
        body.append([tag] + cells)
    if body:
        header = ("& \\multicolumn{3}{c}{Closed loop + explore} & \\multicolumn{3}{c}{No audit} \\\\ "
                  "\\cmidrule(lr){2-4}\\cmidrule(lr){5-7}\n"
                  "Setting & Low-trust & Trust err. & MAE & Low-trust & Trust err. & MAE \\\\")
        panels.append(panel("(b) Sensitivity to the dishonest-owner model at audit rate 1, final ten rounds", "lrrrrrr",
                            header, body, "2.0pt"))
    if not panels:
        return ""
    return panel_table("Closed-loop operation over forty queries.", "tab:supp-loop", panels) + "\n"


def energy_table(results: str) -> str:
    """One table combining modeled energy per class with the selection sensitivity."""
    profile = read(f"{results}/energy/energy_profile.csv")
    sens = read(f"{results}/energy/energy_sensitivity.csv")
    if not profile or not sens:
        return ""
    pg = defaultdict(list)
    for r in profile:
        pg[(r["payload"], r["device_class"])].append(r)
    sg = defaultdict(list)
    for r in sens:
        mode = "noise" if r["mode"] == "coefficient_noise" else "mismatch"
        sg[(r["payload"], r["device_class"], mode)].append(r)
    body = []
    for key in sorted(pg):
        v = pg[key]
        f = lambda c: st.mean([float(x[c]) for x in v])
        g = lambda mode, c: st.mean([float(x[c]) for x in sg[(key[0], key[1], mode)] if x[c] not in ("", "nan")])
        body.append([
            key[0].replace("_release", "").replace("coefficient", "coef."), key[1].replace("_", "-").replace("smartphone", "phone").replace("wearable", "wear."),
            f"{f('energy_mj_mean'):.1f}", f"{f('tx_share'):.2f}", f"{f('idle_share'):.2f}",
            f"{g('noise', 'jaccard'):.3f}", f"{g('noise', 'uav_delta'):+.4f}",
            f"{g('mismatch', 'jaccard'):.3f}",
        ])
    return table(
        "Modeled energy and selection sensitivity to coefficient error.",
        "tab:supp-energy", "llrrrrrr",
        ["Payload", "Class", "mJ", "Tx", "Idle", "Jac.", "$\\Delta$UAV", "Mism."],
        body, "1.8pt",
    ) + "\n"


def edge_profile_figure(results: str) -> str:
    """Selection latency of the PRIVET loop on the edge-node proxy: mean and P95 by pool size."""
    rows = read(f"{results}/edge_profile/edge_profile.csv")
    if not rows:
        return ""
    by = defaultdict(dict)
    for r in rows:
        by[r["dataset"]][int(r["candidates"])] = (float(r["selection_ms_mean"]), float(r["selection_ms_p95"]))
    style = {"METR-LA": ("METR", "privetBlue", "*", "triangle*"),
             "PEMS-BAY": ("PEMS", "privetAmber", "square*", "diamond*")}
    datasets = [d for d in style if d in by]
    xs = sorted({n for d in by.values() for n in d})
    top = math.ceil(1.1 * max(p for d in by.values() for _, p in d.values()))

    def coords(ds: str, i: int) -> str:
        return " ".join(f"({n},{by[ds][n][i]:.3f})" for n in sorted(by[ds]))

    out = ["\\begin{figure}[h]", "\\centering", "\\begin{tikzpicture}", "\\begin{axis}[",
           "width=0.96\\columnwidth,", "height=4.2cm,", "xlabel={Candidate sensors},",
           "ylabel={Selection latency (ms)},", f"xmin={xs[0] - 5},xmax={xs[-1] + 5},", f"ymin=0,ymax={top},",
           "xtick={" + ",".join(map(str, xs)) + "},", "grid=both,", "tick label style={font=\\scriptsize},",
           "label style={font=\\scriptsize},",
           "legend style={font=\\tiny, at={(0.5,-0.30)}, anchor=north, draw=none, fill=none,",
           "              column sep=3pt, row sep=0.2pt},", "legend columns=4, legend cell align=left,", "]"]
    for ds in datasets:
        tag, color, _, _ = style[ds]
        key = tag.lower()
        out += [f"\\addplot[name path={key}profilep95, draw=none, forget plot] coordinates {{{coords(ds, 1)}}};",
                f"\\addplot[name path={key}profilemean, draw=none, forget plot] coordinates {{{coords(ds, 0)}}};",
                f"\\addplot[{color}!18, forget plot] fill between[of={key}profilep95 and {key}profilemean];"]
    for i, suffix in ((0, "mean"), (1, "P95")):
        for ds in datasets:
            tag, color, mean_mark, p95_mark = style[ds]
            opts = f"color={color}, mark={mean_mark}" if i == 0 else f"color={color}, mark={p95_mark}, dashed"
            out += [f"\\addplot+[{opts}] coordinates {{{coords(ds, i)}}};", f"\\addlegendentry{{{tag} {suffix}}}"]
    out += ["\\end{axis}", "\\end{tikzpicture}", "\\caption{Local edge-node selection latency.}",
            "\\label{fig:supp-edge-runtime}", "\\end{figure}", ""]
    return "\n".join(out)


def dp_privacy_figure(results: str) -> str:
    """Strict-regime MAE of the DP traffic forecaster against epsilon, with 95% intervals over runs."""
    rows = [r for r in read(f"{results}/traffic/traffic_dp_epsilon_sweep.csv")
            if r["method"] == "rapid_kd" and r["scenario"] == "privacy_strict"]
    if not rows:
        return ""
    style = {"METR-LA": ("metrstrict", "privetBlue", "*"), "PEMS-BAY": ("pemsstrict", "privetAmber", "square*")}
    datasets = [d for d in style if any(r["dataset"] == d for r in rows)]
    eps = sorted({float(r["epsilon"]) for r in rows})
    stats = {}
    for ds in datasets:
        for e in eps:
            v = [float(r["mae"]) for r in rows if r["dataset"] == ds and float(r["epsilon"]) == e]
            stats[(ds, e)] = (st.mean(v), 1.96 * st.stdev(v) / math.sqrt(len(v)) if len(v) > 1 else 0.0)
    low = math.floor(2 * min(m - c for m, c in stats.values())) / 2
    high = math.ceil(2 * max(m + c for m, c in stats.values())) / 2

    def coords(ds: str, sign: int) -> str:
        return " ".join(f"({e:g},{stats[(ds, e)][0] + sign * stats[(ds, e)][1]:.3f})" for e in eps)

    out = ["\\begin{figure}[H]", "\\centering", "\\begin{tikzpicture}", "\\begin{axis}[",
           "width=0.96\\columnwidth,", "height=4.2cm,", "xlabel={Privacy budget $\\epsilon$},",
           "ylabel={Strict-regime MAE},", f"xmin={eps[0] - 0.05:g},xmax={eps[-1] + 0.15:g},",
           f"ymin={low:g},ymax={high:g},", "xtick={" + ",".join(f"{e:g}" for e in eps) + "},", "grid=both,",
           "tick label style={font=\\scriptsize},", "label style={font=\\scriptsize},",
           "legend style={font=\\tiny, at={(0.5,-0.26)}, anchor=north, draw=none, fill=none,",
           "              column sep=6pt, row sep=0.2pt},", "legend columns=2, legend cell align=left,", "]"]
    for ds in datasets:
        key, color, _ = style[ds]
        out += [f"\\addplot[name path={key}upper, draw=none, forget plot] coordinates {{{coords(ds, 1)}}};",
                f"\\addplot[name path={key}lower, draw=none, forget plot] coordinates {{{coords(ds, -1)}}};",
                f"\\addplot[{color}!18, forget plot] fill between[of={key}upper and {key}lower];"]
    for ds in datasets:
        _, color, mark = style[ds]
        out += [f"\\addplot+[color={color}, mark={mark}] coordinates {{{coords(ds, 0)}}};", f"\\addlegendentry{{{ds}}}"]
    out += ["\\end{axis}", "\\end{tikzpicture}", "\\caption{DP traffic forecasting privacy--utility tradeoff.}",
            "\\label{fig:dp-privacy-utility}", "\\end{figure}", ""]
    return "\n".join(out)


def splice(text: str, begin: str, end: str, content: str) -> str:
    head = text[: text.index(begin) + len(begin)]
    tail = text[text.index(end):]
    return head + "\n" + content + tail


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--results", default="results")
    parser.add_argument("--out", default="supplement_tables.tex")
    parser.add_argument(
        "--inject",
        default="",
        help="also splice the tables (and the edge-profile figure) into this .tex file between the generated markers",
    )
    args = parser.parse_args()
    # Order: main comparison, privacy unit, selection layer, robustness, then the secondary studies.
    parts = [
        sota_scenario_table(args.results),
        privacy_unit_table(args.results),
        selection_table(args.results),
        profile_robustness_table(args.results),
        weight_sensitivity_table(args.results),
        shift_table(args.results),
        strategic_table(args.results),
        closed_loop_table(args.results),
        energy_table(args.results),
    ]
    body = "\n".join(p.rstrip("\n") + "\n" for p in parts if p) + "\n"
    figures = {"edge-profile": edge_profile_figure(args.results),
               "dp-privacy-utility": dp_privacy_figure(args.results)}
    with open(args.out, "w", encoding="utf-8") as handle:
        handle.write(body + "".join(f for f in figures.values() if f))
    print(f"wrote {args.out}")
    if args.inject:
        with open(args.inject, encoding="utf-8") as handle:
            target = handle.read()
        if BEGIN_MARKER not in target or END_MARKER not in target:
            raise SystemExit(f"{args.inject} does not contain the generated-table markers")
        target = splice(target, BEGIN_MARKER, END_MARKER, body)
        for name, figure in figures.items():
            begin, end = figure_markers(name)
            if figure and begin in target and end in target:
                target = splice(target, begin, end, figure)
        with open(args.inject, "w", encoding="utf-8") as handle:
            handle.write(target)
        print(f"injected tables into {args.inject}")


if __name__ == "__main__":
    main()
