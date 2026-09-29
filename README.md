# PRIVET — QoS-Constrained Data-Source Selection under Privacy Budgets for Edge Analytics Services

Code, released results, and reproduction instructions for PRIVET, a query-time
data-source selection layer for edge analytics services. A provider answering a
query must decide which privately held data owners to engage when a privacy
budget, a completion probability under a deadline, a trust record, a payment
budget, and a cardinality cap all have to hold at once. PRIVET prices privacy,
reliability, and cost *inside* the value of a source rather than around it, and
closes a monitor–value–select–audit loop over the result: audits charge each
owner's privacy ledger, pay contributors, and update the trust record that the
next query's valuation reads.

## Contents

| Path | What it holds |
|---|---|
| `scripts/` | every selection policy, experiment, and summarizer |
| `results/` | the released CSV outputs and their markdown summaries |
| `data/README.md` | where the three public datasets come from and where they go |
| `reproduce.sh` | regenerates everything under `results/` in one pass |
| `requirements.txt` | Python dependencies |

## Setup

```bash
pip install -r requirements.txt
```

Python 3.9 or later with NumPy, pandas, and pyarrow; SciPy is needed only for
the Kendall tau in the energy study. The reproduction was checked against the
released files with Python 3.9.6, NumPy 2.0.2, pandas 2.3.3, pyarrow 21.0.0, and
SciPy 1.13.1.

The traffic data and 4G/LTE traces download on first use; UCI HAR is a manual
download. See [`data/README.md`](data/README.md).

## Start here: PRIVET-M, the metric-aligned rule

Most constrained selectors rank candidates by an **additive** value: every owner
contributes independently and resources are charged at fixed prices. The quantity
a provider reports is not additive. The unified adjusted value multiplies
aggregate task quality by the probability that the *selected set* completes and
by that set's *average* trust, and charges resources against the query's own
bounds:

```text
UAV(S) = Q · Π(S) · T̄(S) − λ₀ (p̂ + ĉ + ℓ̂),   λ₀ = 0.10
```

where `Q` is macro-F1 (UCI HAR) or the skill score `1 − MAE/MAE_prior` (traffic),
`Π` is the Poisson-binomial probability that at least ⌈0.35|S|⌉ selected owners
finish, and `p̂, ĉ, ℓ̂` are privacy, payment, and latency use divided by the
query's bounds. The metric is assembled in [`scripts/privet_unified.py`](scripts/privet_unified.py);
the completion probability is `poisson_binomial_at_least_k` in
[`scripts/privet_selectors.py`](scripts/privet_selectors.py).

`privet_metric` (**PRIVET-M**) in [`scripts/privet_selectors.py`](scripts/privet_selectors.py)
selects on that form directly. Because the objective can fall on its first
increment, it builds the full greedy order and keeps the prefix of highest value.
Compared with the additive rules, from `results/sota/sota_baselines.csv` and
`results/exact/exact_gap.csv`:

| | PRIVET-M | additive comparison |
|---|---|---|
| unified adjusted value, traffic | **+0.110** over PRIVET-N, paired (wins 96 of 96 cells, *d* = 3.4) | — |
| owners engaged, METR-LA | **4.4** | 13.8 (PRIVET-N) |
| privacy budget spent, METR-LA | **34%** | 95% (PRIVET-N) |
| forecast quality, traffic | −0.001 ± 0.006 against PRIVET-N, paired | — |
| share of the enumerated optimum, small instances | **89.5%** | 71.2% (objective-greedy, which attains the additive optimum exactly) |

## Reproducing the results

`reproduce.sh` runs everything below in order. Each study can also be run on its
own; every script writes to the paths shown unless `--out` says otherwise.

### Policy comparison and the selection layer

| Output under `results/` | Command |
|---|---|
| `sota/sota_baselines.csv` | `python3 scripts/run_sota_baselines.py --workloads har,traffic --har-runs 20 --traffic-runs 8` |
| `metric_align/lam_sweep.csv` | `python3 scripts/run_sota_baselines.py --workloads har,traffic --har-runs 10 --traffic-runs 6 --lam-sweep 0,0.02,0.05,0.2 --out results/metric_align/lam_sweep.csv` |
| `exact/exact_gap.csv` | `python3 scripts/run_exact_gap.py --datasets METR-LA,PEMS-BAY --runs 8` |
| `scale/scale_study.csv` | `python3 scripts/run_scale_study.py --pools 60,250,1000,4000 --runs 5` |
| `edge_profile/edge_profile.csv`, `edge_profile_summary.md` | `python3 scripts/profile_edge_node.py` |

### Robustness of the comparison

| Output under `results/` | Command |
|---|---|
| `ablation/privacy_model_{volume,flat,diversity}.csv` | `python3 scripts/run_sota_baselines.py --privacy-model MODEL --out results/ablation/privacy_model_MODEL.csv` |
| `ablation/dp_utility_eps{1,4}.csv` | `python3 scripts/run_sota_baselines.py --dp-utility-eps EPS --out results/ablation/dp_utility_epsEPS.csv` |
| `sota/sota_kappa_sweep.csv` | `python3 scripts/run_sota_baselines.py --kappa-sweep 0.25,0.5,2,4 --out results/sota/sota_kappa_sweep.csv` |

### Privacy unit

| Output under `results/` | Command |
|---|---|
| `privacy/group_privacy_accounting.csv`, `privacy/group_privacy_cost.csv` | `python3 scripts/run_group_privacy.py --datasets METR-LA,PEMS-BAY --runs 8 --dp-repeats 25 --gamma-list 0.5,1,2,4 --public-scaler` |

The cost file compares record-level DP for one 12-step window, group privacy at
the reading (k = 13) and owner (k = 140) units, and the clipped per-owner
averaging release at clipping norms Γ ∈ {0.5, 1, 2, 4}. Rows labelled
`owner_level_avg` use the default Γ = 1; the other norms carry a `_gamma` suffix.

### Heterogeneous owners, strategic owners, closed loop, energy

| Output under `results/` | Command |
|---|---|
| `shift/noniid_shift.csv` | `python3 scripts/run_noniid_shift.py --workloads har,traffic --runs 10` |
| `strategic/strategic_audit.csv` | `python3 scripts/run_strategic_audit.py --datasets METR-LA,PEMS-BAY --runs 8 --rounds 10` |
| `strategic/audit_surface.csv` | `python3 scripts/run_strategic_audit.py --theta0-list 0.15,0.25,0.40 --deposit-list 0.05,0.10,0.20 --out results/strategic/audit_surface.csv` |
| `closed_loop/closed_loop_p{1.00,0.35,0.10}.csv` | `python3 scripts/run_closed_loop.py --runs 6 --rounds 40 --audit-rate P --out results/closed_loop/closed_loop_pP.csv` |
| `closed_loop/loop_dishonest{0.15,0.35}.csv` | `python3 scripts/run_closed_loop.py --runs 4 --rounds 40 --audit-rate 1.0 --dishonest-fraction F --out results/closed_loop/loop_dishonestF.csv` |
| `closed_loop/loop_corrupt{4.0,12.0}.csv` | `python3 scripts/run_closed_loop.py --runs 4 --rounds 40 --audit-rate 1.0 --corruption MPH --out results/closed_loop/loop_corruptMPH.csv` |
| `energy/energy_profile.csv`, `energy/energy_sensitivity.csv` | `python3 scripts/run_energy_calibration.py --datasets METR-LA,PEMS-BAY --runs 8 --trials 25` |

In the closed-loop simulation an audit's outcome is drawn from the owner's
honesty rate and does not depend on the size of its miscalibration, so the
4 mph and 12 mph runs select and learn identically and differ only in forecast
error.

### Workload-specific evaluation

These studies score each workload with its own adjusted value (the
`adjusted_value` column) rather than the unified one (the `uav` column).

| Output under `results/` | Command |
|---|---|
| `traffic/traffic_results.csv` | `python3 scripts/run_traffic_experiment.py --scenarios main,dropout_30,privacy_strict,deadline_tight,poison_25,observed_trace` |
| `traffic/traffic_iot_network.csv` | `python3 scripts/run_traffic_experiment.py --scenarios iot_network --out results/traffic/traffic_iot_network.csv` |
| `traffic/traffic_wireless_trace.csv` | `python3 scripts/run_traffic_experiment.py --scenarios wireless_trace --out results/traffic/traffic_wireless_trace.csv` |
| `traffic/traffic_dp_epsilon_sweep.csv` | `python3 scripts/run_traffic_sweeps.py --epsilons 0.5,1.0,2.0,4.0` |
| `traffic/binding_regime_{sweep,heatmap}.csv`, `binding_regime_summary.md` | `python3 scripts/analyze_binding_regimes.py` |
| `uci_har/uci_har_robustness_results.csv`, `uci_har/uci_har_owner_profiles.csv` | `python3 scripts/run_uci_har_robustness.py` |

### Markdown summaries

| Output under `results/` | Command |
|---|---|
| `sota/sota_summary.md`, `sota/kappa_summary.md`, `privacy/group_privacy_summary.md`, `shift/shift_summary.md`, `strategic/strategic_summary.md`, `energy/energy_summary.md` | `python3 scripts/summarize_revision.py` |
| `round2_summary.md` | `python3 scripts/summarize_round2.py` |
| `traffic/traffic_summary.md` | `python3 scripts/summarize_traffic.py` |
| `traffic/traffic_{iot_network,wireless_trace}_summary.md` | `python3 scripts/summarize_traffic.py --input results/traffic/traffic_X.csv --out results/traffic/traffic_X_summary.md` |
| `traffic/traffic_dp_epsilon_summary.md` | `python3 scripts/summarize_traffic_privacy.py` |
| `uci_har/uci_har_robustness_summary.md` | `python3 scripts/summarize_uci_har_robustness.py` |

## What to expect when you re-run

Every command was re-run from scratch and compared with the released file,
except the audit-surface sweep (`strategic/audit_surface.csv`), whose
verification run had not finished when this file was written.

- **Same values.** All runs are seeded (seed 41 unless a script's default says
  otherwise), so the outputs match the released files except for the wall-clock
  columns (`runtime_ms`, `select_ms`, `selection_ms_mean`, `selection_ms_p95`).
  The UCI HAR, traffic, and binding-regime outputs can differ in the last printed
  digit (relative differences below 10⁻⁹) because floating-point summation order
  depends on the linear-algebra build.
- **Five ablation files and the κ sweep predate PRIVET-M.** A fresh run of
  `results/ablation/*.csv` or `results/sota/sota_kappa_sweep.csv` adds 196
  PRIVET-M rows per file and, because `nav` is a min–max normalization within
  each (dataset, scenario, run) cell, recomputes that one column for the other
  rows. Every other value of every released row is reproduced.
- **Selection latency is measured, not simulated.** `profile_edge_node.py`
  records wall-clock time and traced Python heap on the host running it. The
  released numbers come from an idle ARM laptop used as an edge-node proxy; run
  it alone on an idle machine to compare.

## Names used in the CSVs

| In the CSVs | Policy |
|---|---|
| `PRIVET-M` | metric-aligned rule (`privet_metric`); `PRIVET-M+screen` adds an additive pre-screen to 64 candidates |
| `MKG`, `PRIVET-N` | capacity-normalized multi-knapsack density rule, PRIVET's additive default |
| `PRIVET-A` | residual-capacity density rule; `PRIVET-A(k=…)` varies its scale ϑ |
| `PRIVET` | fixed-weight density rule; `rapid_kd` in the workload-specific outputs |
| `PRIVET-C`, `PRIVET-S` | coverage-aware utility; shrinkage lower-confidence-bound utility (non-IID study) |
| `Oort`, `FedCS`, `HFEL-incentive`, `MSensing-auction`, `PE-Greedy`, `CELF`, `Objective-greedy`, `Lagrangian`, `Utility-only`, `Random` | comparators, all fed the same utility, reliability, trust, privacy, latency, and cost estimates and the same feasibility test |

The workload-specific outputs use snake_case names for the same families
(`objective_greedy`, `lagrangian_knapsack`, `reliability_only`, `utility_only`,
`trust_utility`, `pareto_greedy`, and so on), plus the `ablate_no_*` variants of
the UCI HAR ablation.
