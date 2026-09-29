# Traffic Sensor Experiment Summary

Input: `results/traffic/traffic_results.csv`

Each traffic sensor is simulated as one data owner. The forecasting task predicts one-step-ahead speed from the latest 12 speed windows.

## Main Scenario Baselines

| dataset | method | adj | adj_CI95 | MAE | MAE_CI95 | RMSE | success | privacy |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| METR-LA | lagrangian_knapsack | 0.0103 | 0.0014 | 2.5612 | 0.0272 | 4.5360 | 1.0000 | 15.4674 |
| METR-LA | pareto_greedy | 0.0103 | 0.0014 | 2.5612 | 0.0272 | 4.5360 | 1.0000 | 15.4674 |
| METR-LA | trust_utility | 0.0090 | 0.0007 | 2.5924 | 0.0142 | 4.6205 | 1.0000 | 15.3671 |
| METR-LA | objective_greedy | 0.0031 | 0.0005 | 2.6660 | 0.0036 | 4.2909 | 1.0000 | 17.2639 |
| METR-LA | quality_only | -0.0050 | 0.0033 | 2.6684 | 0.0000 | 4.2856 | 1.0000 | 17.5389 |
| METR-LA | rapid_kd | -0.0054 | 0.0008 | 2.6398 | 0.0050 | 4.3000 | 1.0000 | 17.5637 |
| METR-LA | submodular_density | -0.0087 | 0.0036 | 2.7575 | 0.0000 | 5.0138 | 1.0000 | 15.0848 |
| METR-LA | cost_efficiency | -0.0087 | 0.0036 | 2.7575 | 0.0000 | 5.0138 | 1.0000 | 15.0848 |
| METR-LA | reliability_only | -0.0113 | 0.0039 | 2.5620 | 0.0000 | 4.2480 | 1.0000 | 16.5342 |
| METR-LA | random | -0.0154 | 0.0054 | 2.6355 | 0.0309 | 4.3398 | 1.0000 | 16.6330 |
| METR-LA | dp_all_feasible | -0.0168 | 0.0047 | 2.6804 | 0.0000 | 4.3372 | 1.0000 | 17.1345 |
| METR-LA | shapley_only | -0.0179 | 0.0030 | 2.9050 | 0.0000 | 5.4772 | 1.0000 | 15.0723 |
| METR-LA | utility_only | -0.0179 | 0.0030 | 2.9050 | 0.0000 | 5.4772 | 1.0000 | 15.0723 |
| METR-LA | privacy_only | -0.0368 | 0.0027 | 3.1968 | 0.0000 | 5.7268 | 1.0000 | 14.7947 |
| PEMS-BAY | objective_greedy | 0.0924 | 0.0040 | 1.5603 | 0.0327 | 3.2031 | 1.0000 | 16.6856 |
| PEMS-BAY | lagrangian_knapsack | 0.0922 | 0.0032 | 1.5956 | 0.0283 | 3.3268 | 1.0000 | 15.9153 |
| PEMS-BAY | pareto_greedy | 0.0922 | 0.0032 | 1.5956 | 0.0283 | 3.3268 | 1.0000 | 15.9153 |
| PEMS-BAY | trust_utility | 0.0882 | 0.0025 | 1.6334 | 0.0209 | 3.3875 | 1.0000 | 15.9922 |
| PEMS-BAY | shapley_only | 0.0863 | 0.0036 | 1.5812 | 0.0000 | 3.2614 | 1.0000 | 15.7722 |
| PEMS-BAY | utility_only | 0.0863 | 0.0036 | 1.5812 | 0.0000 | 3.2614 | 1.0000 | 15.7722 |
| PEMS-BAY | quality_only | 0.0836 | 0.0043 | 1.4951 | 0.0000 | 3.0186 | 1.0000 | 17.1019 |
| PEMS-BAY | submodular_density | 0.0832 | 0.0036 | 1.6109 | 0.0000 | 3.3280 | 1.0000 | 15.7601 |
| PEMS-BAY | rapid_kd | 0.0732 | 0.0027 | 1.7338 | 0.0254 | 3.5398 | 1.0000 | 16.4339 |
| PEMS-BAY | random | 0.0727 | 0.0130 | 1.5609 | 0.1157 | 3.2223 | 1.0000 | 16.1540 |
| PEMS-BAY | cost_efficiency | 0.0727 | 0.0044 | 1.6877 | 0.0000 | 3.5153 | 1.0000 | 15.6939 |
| PEMS-BAY | reliability_only | 0.0718 | 0.0102 | 1.5666 | 0.0000 | 3.2358 | 1.0000 | 15.6310 |
| PEMS-BAY | dp_all_feasible | 0.0707 | 0.0072 | 1.5866 | 0.0000 | 3.3050 | 1.0000 | 16.1176 |
| PEMS-BAY | privacy_only | 0.0344 | 0.0057 | 2.0054 | 0.0000 | 4.1040 | 1.0000 | 14.8763 |

## Stress Summary

| dataset | scenario | best | best_adj | rapid_adj | rapid_CI95 | objective_adj | rapid_MAE | MAE_CI95 | rapid_success |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| METR-LA | deadline_tight | pareto_greedy | 0.0066 | -0.0052 | 0.0019 | -0.0094 | 2.6410 | 0.0134 | 1.0000 |
| METR-LA | dropout_30 | pareto_greedy | 0.0023 | -0.0102 | 0.0009 | -0.0117 | 2.6339 | 0.0049 | 0.9754 |
| METR-LA | main | lagrangian_knapsack | 0.0103 | -0.0054 | 0.0008 | 0.0031 | 2.6398 | 0.0050 | 1.0000 |
| METR-LA | observed_trace | rapid_kd | 0.0568 | 0.0568 | 0.0043 | 0.0510 | 2.6045 | 0.0183 | 0.9999 |
| METR-LA | poison_25 | trust_utility | 0.0101 | -0.0025 | 0.0012 | -0.0039 | 2.6212 | 0.0143 | 1.0000 |
| METR-LA | privacy_strict | rapid_kd | 0.1052 | 0.1052 | 0.0009 | 0.0995 | 2.6266 | 0.0094 | 0.9991 |
| PEMS-BAY | deadline_tight | trust_utility | 0.0919 | 0.0684 | 0.0013 | 0.0909 | 1.7743 | 0.0143 | 1.0000 |
| PEMS-BAY | dropout_30 | objective_greedy | 0.0835 | 0.0655 | 0.0025 | 0.0835 | 1.7307 | 0.0263 | 0.9746 |
| PEMS-BAY | main | objective_greedy | 0.0924 | 0.0732 | 0.0027 | 0.0924 | 1.7338 | 0.0254 | 1.0000 |
| PEMS-BAY | observed_trace | quality_only | 0.1254 | 0.1149 | 0.0028 | 0.1202 | 1.7719 | 0.0257 | 1.0000 |
| PEMS-BAY | poison_25 | objective_greedy | 0.0995 | 0.0829 | 0.0070 | 0.0995 | 1.6442 | 0.0552 | 1.0000 |
| PEMS-BAY | privacy_strict | quality_only | 0.1869 | 0.1580 | 0.0031 | 0.1634 | 1.8116 | 0.0086 | 0.9996 |

## Regime Analysis

| dataset | scenario | best | rapid_rank | rapid_adj | rapid_success | rapid_privacy |
| --- | --- | --- | --- | --- | --- | --- |
| METR-LA | main | lagrangian_knapsack | 6 | -0.0054 | 1.0000 | 17.5637 |
| METR-LA | privacy_strict | rapid_kd | 1 | 0.1052 | 0.9991 | 9.9476 |
| METR-LA | deadline_tight | pareto_greedy | 4 | -0.0052 | 1.0000 | 17.3706 |
| METR-LA | dropout_30 | pareto_greedy | 4 | -0.0102 | 0.9754 | 17.4484 |
| METR-LA | observed_trace | rapid_kd | 1 | 0.0568 | 0.9999 | 13.4069 |
| PEMS-BAY | main | objective_greedy | 9 | 0.0732 | 1.0000 | 16.4339 |
| PEMS-BAY | privacy_strict | quality_only | 8 | 0.1580 | 0.9996 | 10.3401 |
| PEMS-BAY | deadline_tight | trust_utility | 12 | 0.0684 | 1.0000 | 16.4502 |
| PEMS-BAY | dropout_30 | objective_greedy | 11 | 0.0655 | 0.9746 | 16.4655 |
| PEMS-BAY | observed_trace | quality_only | 9 | 0.1149 | 1.0000 | 13.3910 |

## Runtime

| dataset | scenario | method | selected | runtime_ms | runtime_CI95 |
| --- | --- | --- | --- | --- | --- |
| METR-LA | main | lagrangian_knapsack | 16.0000 | 0.4158 | 0.0439 |
| METR-LA | main | objective_greedy | 15.0000 | 0.4035 | 0.0283 |
| METR-LA | main | rapid_kd | 16.0000 | 0.4020 | 0.0270 |
| METR-LA | observed_trace | lagrangian_knapsack | 14.0000 | 0.4072 | 0.0689 |
| METR-LA | observed_trace | objective_greedy | 12.0000 | 0.3702 | 0.0342 |
| METR-LA | observed_trace | rapid_kd | 12.2500 | 0.3950 | 0.0569 |
| METR-LA | privacy_strict | lagrangian_knapsack | 10.8750 | 0.3241 | 0.0251 |
| METR-LA | privacy_strict | objective_greedy | 9.0000 | 0.3025 | 0.0228 |
| METR-LA | privacy_strict | rapid_kd | 9.0000 | 0.3160 | 0.0306 |
| PEMS-BAY | main | lagrangian_knapsack | 16.0000 | 0.4252 | 0.0701 |
| PEMS-BAY | main | objective_greedy | 16.0000 | 0.4227 | 0.0776 |
| PEMS-BAY | main | rapid_kd | 16.0000 | 0.4232 | 0.0410 |
| PEMS-BAY | observed_trace | lagrangian_knapsack | 13.8750 | 0.4163 | 0.0683 |
| PEMS-BAY | observed_trace | objective_greedy | 13.0000 | 0.3756 | 0.0173 |
| PEMS-BAY | observed_trace | rapid_kd | 13.0000 | 0.3845 | 0.0349 |
| PEMS-BAY | privacy_strict | lagrangian_knapsack | 10.0000 | 0.6894 | 0.5691 |
| PEMS-BAY | privacy_strict | objective_greedy | 9.7500 | 0.8536 | 0.5159 |
| PEMS-BAY | privacy_strict | rapid_kd | 9.8750 | 0.5025 | 0.2586 |
