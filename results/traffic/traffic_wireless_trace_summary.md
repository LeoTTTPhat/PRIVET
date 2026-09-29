# Traffic Sensor Experiment Summary

Input: `results/traffic/traffic_wireless_trace.csv`

Each traffic sensor is simulated as one data owner. The forecasting task predicts one-step-ahead speed from the latest 12 speed windows.

## Main Scenario Baselines

| dataset | method | adj | adj_CI95 | MAE | MAE_CI95 | RMSE | success | privacy |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |

## Stress Summary

| dataset | scenario | best | best_adj | rapid_adj | rapid_CI95 | objective_adj | rapid_MAE | MAE_CI95 | rapid_success |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| METR-LA | wireless_trace | rapid_kd | 0.0464 | 0.0464 | 0.0033 | 0.0458 | 2.6066 | 0.0304 | 0.9934 |
| PEMS-BAY | wireless_trace | objective_greedy | 0.1283 | 0.1142 | 0.0074 | 0.1283 | 1.7409 | 0.0702 | 0.9954 |

## Regime Analysis

| dataset | scenario | best | rapid_rank | rapid_adj | rapid_success | rapid_privacy |
| --- | --- | --- | --- | --- | --- | --- |

## Runtime

| dataset | scenario | method | selected | runtime_ms | runtime_CI95 |
| --- | --- | --- | --- | --- | --- |
