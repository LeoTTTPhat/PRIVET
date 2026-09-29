# Traffic Sensor Experiment Summary

Input: `results/traffic/traffic_iot_network.csv`

Each traffic sensor is simulated as one data owner. The forecasting task predicts one-step-ahead speed from the latest 12 speed windows.

## Main Scenario Baselines

| dataset | method | adj | adj_CI95 | MAE | MAE_CI95 | RMSE | success | privacy |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |

## Stress Summary

| dataset | scenario | best | best_adj | rapid_adj | rapid_CI95 | objective_adj | rapid_MAE | MAE_CI95 | rapid_success |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| METR-LA | iot_network | rapid_kd | 0.0300 | 0.0300 | 0.0024 | 0.0284 | 2.6078 | 0.0283 | 0.9610 |
| PEMS-BAY | iot_network | objective_greedy | 0.1132 | 0.1074 | 0.0129 | 0.1132 | 1.6559 | 0.0981 | 0.9649 |

## Regime Analysis

| dataset | scenario | best | rapid_rank | rapid_adj | rapid_success | rapid_privacy |
| --- | --- | --- | --- | --- | --- | --- |
| METR-LA | iot_network | rapid_kd | 1 | 0.0300 | 0.9610 | 13.5966 |
| PEMS-BAY | iot_network | objective_greedy | 2 | 0.1074 | 0.9649 | 13.4739 |

## IoT Network Stress

The IoT network scenario combines bandwidth-limited transfer, device sleep-cycle unavailability, packet loss, and a tighter edge-server deadline.

| dataset | method | adj | adj_CI95 | MAE | MAE_CI95 | success | reliability | latency | runtime_ms |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| METR-LA | rapid_kd | 0.0300 | 0.0024 | 2.6078 | 0.0283 | 0.9610 | 0.5881 | 0.2983 | 0.3575 |
| METR-LA | objective_greedy | 0.0284 | 0.0022 | 2.6198 | 0.0172 | 0.9548 | 0.5838 | 0.3044 | 0.3312 |
| METR-LA | pareto_greedy | 0.0246 | 0.0030 | 2.5858 | 0.0398 | 0.9732 | 0.5813 | 0.3080 | 0.3683 |
| METR-LA | lagrangian_knapsack | 0.0235 | 0.0041 | 2.6024 | 0.0499 | 0.9734 | 0.5818 | 0.3066 | 0.3421 |
| METR-LA | trust_utility | 0.0192 | 0.0026 | 2.5975 | 0.0186 | 0.9463 | 0.5349 | 0.3688 | 0.3627 |
| METR-LA | reliability_only | 0.0161 | 0.0065 | 2.6637 | 0.0548 | 0.9741 | 0.6093 | 0.2661 | 0.3736 |
| METR-LA | dp_all_feasible | 0.0010 | 0.0061 | 2.6980 | 0.0287 | 0.9131 | 0.5329 | 0.3675 | 0.3435 |
| METR-LA | random | -0.0025 | 0.0068 | 2.6722 | 0.0504 | 0.9008 | 0.5231 | 0.3822 | 0.3482 |
| METR-LA | quality_only | -0.0096 | 0.0084 | 2.6836 | 0.0155 | 0.8213 | 0.5074 | 0.4023 | 0.3021 |
| METR-LA | submodular_density | -0.0130 | 0.0111 | 2.8788 | 0.0599 | 0.9365 | 0.5413 | 0.3586 | 0.3734 |
| METR-LA | cost_efficiency | -0.0147 | 0.0100 | 2.9186 | 0.0663 | 0.9378 | 0.5429 | 0.3572 | 0.3647 |
| METR-LA | shapley_only | -0.0181 | 0.0084 | 2.9440 | 0.0380 | 0.9344 | 0.5383 | 0.3630 | 0.3800 |
| METR-LA | utility_only | -0.0181 | 0.0084 | 2.9440 | 0.0380 | 0.9344 | 0.5383 | 0.3630 | 0.3636 |
| METR-LA | privacy_only | -0.0452 | 0.0035 | 3.2107 | 0.0192 | 0.9035 | 0.5334 | 0.3697 | 0.3670 |
| PEMS-BAY | objective_greedy | 0.1132 | 0.0157 | 1.6132 | 0.1271 | 0.9601 | 0.5825 | 0.3083 | 0.3678 |
| PEMS-BAY | rapid_kd | 0.1074 | 0.0129 | 1.6559 | 0.0981 | 0.9649 | 0.5874 | 0.3012 | 0.3556 |
| PEMS-BAY | pareto_greedy | 0.1052 | 0.0078 | 1.6330 | 0.0657 | 0.9723 | 0.5846 | 0.3054 | 0.3633 |
| PEMS-BAY | lagrangian_knapsack | 0.1034 | 0.0101 | 1.6500 | 0.0710 | 0.9731 | 0.5861 | 0.3031 | 0.3610 |
| PEMS-BAY | trust_utility | 0.0996 | 0.0063 | 1.5989 | 0.0476 | 0.9427 | 0.5348 | 0.3721 | 0.4021 |
| PEMS-BAY | shapley_only | 0.0873 | 0.0042 | 1.5574 | 0.0369 | 0.9526 | 0.5425 | 0.3597 | 0.3549 |
| PEMS-BAY | utility_only | 0.0873 | 0.0042 | 1.5574 | 0.0369 | 0.9526 | 0.5425 | 0.3597 | 0.4704 |
| PEMS-BAY | reliability_only | 0.0855 | 0.0114 | 1.6502 | 0.0888 | 0.9840 | 0.6047 | 0.2739 | 0.4620 |
| PEMS-BAY | submodular_density | 0.0828 | 0.0065 | 1.5959 | 0.0313 | 0.9507 | 0.5400 | 0.3628 | 0.3494 |
| PEMS-BAY | quality_only | 0.0810 | 0.0102 | 1.5081 | 0.0101 | 0.8978 | 0.5210 | 0.3884 | 0.3846 |
| PEMS-BAY | cost_efficiency | 0.0775 | 0.0076 | 1.6535 | 0.0487 | 0.9506 | 0.5393 | 0.3646 | 0.5220 |
| PEMS-BAY | dp_all_feasible | 0.0747 | 0.0070 | 1.5811 | 0.0508 | 0.9172 | 0.5234 | 0.3810 | 0.3568 |
| PEMS-BAY | random | 0.0661 | 0.0205 | 1.6764 | 0.1232 | 0.9097 | 0.5243 | 0.3766 | 0.3668 |
| PEMS-BAY | privacy_only | 0.0169 | 0.0058 | 2.0091 | 0.0435 | 0.9130 | 0.5362 | 0.3670 | 0.4562 |

## Runtime

| dataset | scenario | method | selected | runtime_ms | runtime_CI95 |
| --- | --- | --- | --- | --- | --- |
