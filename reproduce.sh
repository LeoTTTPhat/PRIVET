#!/usr/bin/env bash
# Regenerate every CSV and markdown summary under results/ from the raw data.
# Each command below is independent of the others within a section, so any line
# can also be run on its own. Expect one to two hours on a laptop in total; the
# audit-surface sweep is the longest single step.
set -euo pipefail
cd "$(dirname "$0")"

# --- Policy comparison on UCI HAR, METR-LA, and PEMS-BAY ------------------------
python3 scripts/run_sota_baselines.py --workloads har,traffic --har-runs 20 --traffic-runs 8
python3 scripts/run_sota_baselines.py --workloads har,traffic --har-runs 10 --traffic-runs 6 \
  --lam-sweep 0,0.02,0.05,0.2 --out results/metric_align/lam_sweep.csv
python3 scripts/run_exact_gap.py --datasets METR-LA,PEMS-BAY --runs 8
python3 scripts/run_scale_study.py --pools 60,250,1000,4000 --runs 5

# --- Robustness of the comparison to how profiles are built --------------------
for model in volume flat diversity; do
  python3 scripts/run_sota_baselines.py --privacy-model "$model" \
    --out "results/ablation/privacy_model_${model}.csv"
done
for eps in 1 4; do
  python3 scripts/run_sota_baselines.py --dp-utility-eps "$eps" \
    --out "results/ablation/dp_utility_eps${eps}.csv"
done
python3 scripts/run_sota_baselines.py --kappa-sweep 0.25,0.5,2,4 --out results/sota/sota_kappa_sweep.csv

# --- Privacy unit: group-privacy accounting and measured cost -------------------
python3 scripts/run_group_privacy.py --datasets METR-LA,PEMS-BAY --runs 8 --dp-repeats 25 \
  --gamma-list 0.5,1,2,4 --public-scaler

# --- Heterogeneous owners, strategic owners, closed loop, energy ---------------
python3 scripts/run_noniid_shift.py --workloads har,traffic --runs 10
python3 scripts/run_strategic_audit.py --datasets METR-LA,PEMS-BAY --runs 8 --rounds 10
python3 scripts/run_strategic_audit.py --theta0-list 0.15,0.25,0.40 --deposit-list 0.05,0.10,0.20 \
  --out results/strategic/audit_surface.csv
for p in 1.00 0.35 0.10; do
  python3 scripts/run_closed_loop.py --runs 6 --rounds 40 --audit-rate "$p" \
    --out "results/closed_loop/closed_loop_p${p}.csv"
done
for frac in 0.15 0.35; do
  python3 scripts/run_closed_loop.py --runs 4 --rounds 40 --audit-rate 1.0 --dishonest-fraction "$frac" \
    --out "results/closed_loop/loop_dishonest${frac}.csv"
done
for mph in 4.0 12.0; do
  python3 scripts/run_closed_loop.py --runs 4 --rounds 40 --audit-rate 1.0 --corruption "$mph" \
    --out "results/closed_loop/loop_corrupt${mph}.csv"
done
python3 scripts/run_energy_calibration.py --datasets METR-LA,PEMS-BAY --runs 8 --trials 25

# --- Selection latency on this machine (hardware dependent; run on an idle machine)
python3 scripts/profile_edge_node.py

# --- Workload-specific evaluation: traffic stress, DP forecaster, UCI HAR -------
python3 scripts/run_traffic_experiment.py \
  --scenarios main,dropout_30,privacy_strict,deadline_tight,poison_25,observed_trace
python3 scripts/run_traffic_experiment.py --scenarios iot_network --out results/traffic/traffic_iot_network.csv
python3 scripts/run_traffic_experiment.py --scenarios wireless_trace --out results/traffic/traffic_wireless_trace.csv
python3 scripts/run_traffic_sweeps.py --epsilons 0.5,1.0,2.0,4.0
python3 scripts/analyze_binding_regimes.py
python3 scripts/run_uci_har_robustness.py

# --- Markdown summaries ---------------------------------------------------------
python3 scripts/summarize_revision.py
python3 scripts/summarize_round2.py
python3 scripts/summarize_traffic.py
python3 scripts/summarize_traffic.py --input results/traffic/traffic_iot_network.csv \
  --out results/traffic/traffic_iot_network_summary.md
python3 scripts/summarize_traffic.py --input results/traffic/traffic_wireless_trace.csv \
  --out results/traffic/traffic_wireless_trace_summary.md
python3 scripts/summarize_traffic_privacy.py
python3 scripts/summarize_uci_har_robustness.py
