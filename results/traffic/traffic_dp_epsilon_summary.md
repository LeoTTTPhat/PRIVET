# DP Traffic Privacy-Utility Summary

Input: `results/traffic/traffic_dp_epsilon_sweep.csv`

## RAPID-KD Across Privacy Budgets

| dataset | scenario | epsilon | mode | MAE | MAE_CI95 | adjusted | adj_CI95 | success | runtime_ms |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| METR-LA | main | 0.5 | output | 4.1916 | 0.5583 | -0.0747 | 0.0169 | 1.0000 | 0.7082 |
| METR-LA | main | 1.0 | output | 3.7200 | 0.3454 | -0.0592 | 0.0128 | 1.0000 | 0.5165 |
| METR-LA | main | 2.0 | output | 3.6951 | 0.1837 | -0.0594 | 0.0070 | 1.0000 | 0.5205 |
| METR-LA | main | 4.0 | output | 3.7379 | 0.0836 | -0.0616 | 0.0030 | 1.0000 | 0.5369 |
| METR-LA | privacy_strict | 0.5 | output | 7.1086 | 2.9487 | -0.0034 | 0.0445 | 0.9991 | 0.3888 |
| METR-LA | privacy_strict | 1.0 | output | 4.9252 | 1.2198 | 0.0210 | 0.0293 | 0.9991 | 0.3723 |
| METR-LA | privacy_strict | 2.0 | output | 4.0957 | 0.5276 | 0.0378 | 0.0162 | 0.9991 | 0.3667 |
| METR-LA | privacy_strict | 4.0 | output | 3.8733 | 0.2996 | 0.0439 | 0.0108 | 0.9991 | 0.3889 |
| PEMS-BAY | main | 0.5 | output | 3.3463 | 0.4717 | -0.0383 | 0.0225 | 1.0000 | 0.5098 |
| PEMS-BAY | main | 1.0 | output | 3.2539 | 0.2723 | -0.0369 | 0.0137 | 1.0000 | 0.5429 |
| PEMS-BAY | main | 2.0 | output | 3.2656 | 0.1325 | -0.0386 | 0.0066 | 1.0000 | 0.5002 |
| PEMS-BAY | main | 4.0 | output | 3.2838 | 0.0598 | -0.0398 | 0.0029 | 1.0000 | 0.4784 |
| PEMS-BAY | privacy_strict | 0.5 | output | 4.5335 | 1.3169 | 0.0205 | 0.0328 | 0.9996 | 0.4314 |
| PEMS-BAY | privacy_strict | 1.0 | output | 4.0651 | 0.7187 | 0.0270 | 0.0227 | 0.9996 | 0.4124 |
| PEMS-BAY | privacy_strict | 2.0 | output | 3.9140 | 0.3713 | 0.0282 | 0.0124 | 0.9996 | 0.3746 |
| PEMS-BAY | privacy_strict | 4.0 | output | 3.8574 | 0.1898 | 0.0289 | 0.0066 | 0.9996 | 0.3891 |

## Best Policy by Epsilon

| dataset | scenario | epsilon | best | best_adj | rapid_adj | rapid_MAE |
| --- | --- | --- | --- | --- | --- | --- |
| METR-LA | main | 0.5 | lagrangian_knapsack | -0.0598 | -0.0747 | 4.1916 |
| METR-LA | main | 1.0 | lagrangian_knapsack | -0.0522 | -0.0592 | 3.7200 |
| METR-LA | main | 2.0 | submodular_density | -0.0469 | -0.0594 | 3.6951 |
| METR-LA | main | 4.0 | submodular_density | -0.0454 | -0.0616 | 3.7379 |
| METR-LA | privacy_strict | 0.5 | reliability_only | 0.0088 | -0.0034 | 7.1086 |
| METR-LA | privacy_strict | 1.0 | objective_greedy | 0.0365 | 0.0210 | 4.9252 |
| METR-LA | privacy_strict | 2.0 | objective_greedy | 0.0456 | 0.0378 | 4.0957 |
| METR-LA | privacy_strict | 4.0 | quality_only | 0.0555 | 0.0439 | 3.8733 |
| PEMS-BAY | main | 0.5 | submodular_density | -0.0342 | -0.0383 | 3.3463 |
| PEMS-BAY | main | 1.0 | rapid_kd | -0.0369 | -0.0369 | 3.2539 |
| PEMS-BAY | main | 2.0 | rapid_kd | -0.0386 | -0.0386 | 3.2656 |
| PEMS-BAY | main | 4.0 | rapid_kd | -0.0398 | -0.0398 | 3.2838 |
| PEMS-BAY | privacy_strict | 0.5 | submodular_density | 0.0602 | 0.0205 | 4.5335 |
| PEMS-BAY | privacy_strict | 1.0 | submodular_density | 0.0655 | 0.0270 | 4.0651 |
| PEMS-BAY | privacy_strict | 2.0 | submodular_density | 0.0543 | 0.0282 | 3.9140 |
| PEMS-BAY | privacy_strict | 4.0 | lagrangian_knapsack | 0.0474 | 0.0289 | 3.8574 |
