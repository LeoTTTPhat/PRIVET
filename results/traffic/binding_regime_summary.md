# Binding-Regime Pareto Analysis

This experiment sweeps privacy budget, edge deadline, reliability multiplier, and payment budget jointly. Metrics are independent of the scalarized adjusted-value objective: Pareto rate is computed over query success, normalized inverse MAE, privacy efficiency, and latency efficiency. The balanced area is their geometric mean.

## Method Summary

| dataset | method | pareto_rate | area | gap | success | quality | priv_eff | lat_eff | n |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| METR-LA | Reliability | 1.0000 | 0.7268 | 0.0360 | 0.9687 | 0.6699 | 0.6208 | 0.8170 | 243 |
| METR-LA | Lagrangian | 0.9794 | 0.6875 | 0.0753 | 0.9649 | 0.7964 | 0.6835 | 0.5122 | 243 |
| METR-LA | Trust-util. | 0.9342 | 0.6163 | 0.1466 | 0.9602 | 0.6610 | 0.6888 | 0.3902 | 243 |
| METR-LA | PRIVET | 0.8683 | 0.7071 | 0.0557 | 0.9498 | 0.7615 | 0.5850 | 0.7254 | 243 |
| METR-LA | Utility | 0.6872 | 0.4876 | 0.2752 | 0.9559 | 0.2842 | 0.6860 | 0.3346 | 243 |
| METR-LA | Random | 0.6008 | 0.6446 | 0.1183 | 0.9513 | 0.7678 | 0.6381 | 0.4552 | 243 |
| METR-LA | Objective | 0.3909 | 0.6491 | 0.1138 | 0.9439 | 0.7072 | 0.5511 | 0.6757 | 243 |
| PEMS-BAY | Reliability | 1.0000 | 0.6626 | 0.0322 | 0.9691 | 0.5203 | 0.6179 | 0.8042 | 243 |
| PEMS-BAY | Utility | 0.8971 | 0.6348 | 0.0600 | 0.9580 | 0.5615 | 0.6372 | 0.5722 | 243 |
| PEMS-BAY | Lagrangian | 0.7778 | 0.6540 | 0.0408 | 0.9631 | 0.5443 | 0.6136 | 0.6837 | 243 |
| PEMS-BAY | Random | 0.6132 | 0.5594 | 0.1353 | 0.9450 | 0.6604 | 0.6051 | 0.3794 | 243 |
| PEMS-BAY | Trust-util. | 0.4650 | 0.6215 | 0.0733 | 0.9557 | 0.5535 | 0.6158 | 0.5517 | 243 |
| PEMS-BAY | PRIVET | 0.4650 | 0.5953 | 0.0995 | 0.9586 | 0.3967 | 0.5844 | 0.7142 | 243 |
| PEMS-BAY | Objective | 0.3951 | 0.5818 | 0.1129 | 0.9562 | 0.4336 | 0.5825 | 0.6495 | 243 |

## PRIVET-Win Heatmap Cells

| dataset | privacy | deadline | privet_area | best_other | margin |
| --- | --- | --- | --- | --- | --- |
| METR-LA | 10.5000 | 0.5000 | 0.8511 | 0.8433 | 0.0079 |
| METR-LA | 10.5000 | 0.6200 | 0.8419 | 0.8360 | 0.0059 |
| METR-LA | 10.5000 | 0.7500 | 0.8257 | 0.8117 | 0.0140 |
| METR-LA | 14.0000 | 0.6200 | 0.7350 | 0.7323 | 0.0027 |
