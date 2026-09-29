# Robustness of the policy comparison

## Privacy-cost model ablation

Paired unified adjusted value against PRIVET-N, by how per-owner privacy cost is instantiated.

| Privacy model | Workload | Oort | FedCS | Utility-only | PRIVET-A | Objective-greedy |
| --- | --- | --- | --- | --- | --- | --- |
| volume | HAR | -0.0337 | -0.0224 | -0.0701 | -0.0097 | -0.0067 |
| volume | traffic | -0.0595 | -0.0297 | -0.0611 | -0.0040 | -0.0098 |
| flat | HAR | -0.0338 | -0.0225 | -0.0698 | -0.0093 | -0.0065 |
| flat | traffic | -0.0592 | -0.0292 | -0.0630 | -0.0048 | -0.0053 |
| diversity | HAR | -0.0337 | -0.0225 | -0.0697 | -0.0093 | -0.0064 |
| diversity | traffic | -0.0595 | -0.0297 | -0.0611 | -0.0040 | -0.0098 |

## DP-noisy utility feedback

Mean unified adjusted value on the traffic workloads when every policy selects on
Gaussian-DP marginal-utility estimates.

| Utility feedback | PRIVET-N | PRIVET-A | Objective-greedy | Oort | FedCS |
| --- | --- | --- | --- | --- | --- |
| non-private | 0.345 | 0.341 | 0.335 | 0.285 | 0.315 |
| eps = 4 | 0.345 | 0.341 | 0.336 | 0.285 | 0.315 |
| eps = 1 | 0.344 | 0.344 | 0.335 | 0.285 | 0.315 |

## Sensitivity to the metric weight and multiplicity correction

Mean rank of each policy under the unified adjusted value as the resource weight varies.

| Method | lambda = 0 | lambda = 0.05 | lambda = 0.1 | lambda = 0.2 | lambda = 0.3 |
| --- | --- | --- | --- | --- | --- |
| PRIVET-M | 8.4 | 4.6 | 2.5 | 1.1 | 1.0 |
| MKG | 8.4 | 5.4 | 3.4 | 2.9 | 2.8 |
| PRIVET-A | 4.9 | 4.7 | 5.4 | 6.2 | 6.7 |
| Objective-greedy | 3.2 | 4.7 | 5.8 | 7.1 | 7.8 |
| PRIVET | 4.1 | 5.3 | 6.2 | 7.1 | 7.7 |
| MSensing-auction | 4.8 | 5.8 | 6.2 | 6.8 | 7.1 |
| PE-Greedy | 7.0 | 6.6 | 6.7 | 6.8 | 6.8 |
| CELF | 5.1 | 6.3 | 7.2 | 8.1 | 8.7 |
| Lagrangian | 5.7 | 6.6 | 7.5 | 8.8 | 9.2 |
| FedCS | 11.3 | 10.6 | 8.6 | 5.1 | 3.9 |
| HFEL-incentive | 9.5 | 10.1 | 9.9 | 9.1 | 7.9 |
| Oort | 10.5 | 10.8 | 10.8 | 10.4 | 9.8 |
| Utility-only | 11.0 | 11.8 | 12.5 | 12.8 | 12.7 |
| Random | 11.1 | 11.9 | 12.5 | 12.9 | 13.0 |

Holm-adjusted paired comparisons against PRIVET-N (HAR):

| Method | Mean difference | Raw p | Holm p |
| --- | --- | --- | --- |
| Utility-only | -0.0701 | 3.83e-236 | 4.98e-235 |
| Random | -0.0694 | 3.87e-187 | 4.65e-186 |
| HFEL-incentive | -0.0556 | 5.63e-86 | 6.20e-85 |
| Oort | -0.0337 | 3.77e-63 | 3.77e-62 |
| FedCS | -0.0224 | 4.37e-28 | 3.49e-27 |
| Lagrangian | -0.0184 | 1.49e-57 | 1.34e-56 |
| PRIVET-A | -0.0097 | 9.21e-20 | 6.01e-19 |
| CELF | -0.0095 | 3.93e-17 | 1.96e-16 |
| PRIVET | -0.0095 | 3.93e-17 | 1.96e-16 |
| PE-Greedy | -0.0092 | 8.59e-20 | 6.01e-19 |
| MSensing-auction | -0.0091 | 2.75e-15 | 8.24e-15 |
| Objective-greedy | -0.0067 | 1.80e-07 | 3.59e-07 |
| PRIVET-M | +0.0219 | 1.59e-05 | 1.59e-05 |

Holm-adjusted paired comparisons against PRIVET-N (traffic):

| Method | Mean difference | Raw p | Holm p |
| --- | --- | --- | --- |
| Random | -0.0636 | 2.30e-53 | 2.76e-52 |
| Utility-only | -0.0611 | 1.57e-46 | 1.72e-45 |
| Oort | -0.0595 | 3.57e-43 | 3.57e-42 |
| FedCS | -0.0297 | 8.52e-29 | 6.81e-28 |
| HFEL-incentive | -0.0192 | 2.86e-29 | 2.58e-28 |
| CELF | -0.0173 | 1.19e-25 | 7.13e-25 |
| PRIVET | -0.0173 | 1.19e-25 | 7.13e-25 |
| PE-Greedy | -0.0168 | 1.08e-28 | 7.54e-28 |
| MSensing-auction | -0.0160 | 9.53e-15 | 3.81e-14 |
| Lagrangian | -0.0148 | 2.68e-10 | 8.03e-10 |
| Objective-greedy | -0.0098 | 2.83e-04 | 5.66e-04 |
| PRIVET-A | -0.0040 | 6.06e-03 | 6.06e-03 |
| PRIVET-M | +0.1099 | 3.35e-241 | 4.35e-240 |

## Distance to the exact optimum on small instances

| Method | Surrogate ratio | UAV | UAV of metric optimum | Gap |
| --- | --- | --- | --- | --- |
| Objective-greedy | 1.0000 | 0.3333 | 0.4680 | 0.1346 |
| PRIVET-A | 0.9928 | 0.3363 | 0.4680 | 0.1317 |
| PRIVET | 0.9928 | 0.3355 | 0.4680 | 0.1325 |
| PE-Greedy | 0.9926 | 0.3344 | 0.4680 | 0.1336 |
| PRIVET-N | 0.9751 | 0.3432 | 0.4680 | 0.1248 |
| FedCS | 0.8220 | 0.3144 | 0.4680 | 0.1535 |
| Oort | 0.6869 | 0.2938 | 0.4680 | 0.1742 |
| PRIVET-M | 0.5156 | 0.4187 | 0.4680 | 0.0493 |

Mean feasible subsets enumerated per instance: 2458.

## Break-even audit rate across detection models

| Attack | theta | theta0 | Deposit | p* |
| --- | --- | --- | --- | --- |
| combined | 0.1 | 0.15 | 0.05 | 0.42 |
| combined | 0.1 | 0.15 | 0.1 | 0.33 |
| combined | 0.1 | 0.15 | 0.2 | 0.22 |
| combined | 0.1 | 0.25 | 0.05 | 0.63 |
| combined | 0.1 | 0.25 | 0.1 | 0.46 |
| combined | 0.1 | 0.25 | 0.2 | 0.32 |
| combined | 0.1 | 0.4 | 0.05 | inf |
| combined | 0.1 | 0.4 | 0.1 | 0.67 |
| combined | 0.1 | 0.4 | 0.2 | 0.52 |
| combined | 0.3 | 0.15 | 0.05 | 0.38 |
| combined | 0.3 | 0.15 | 0.1 | 0.27 |
| combined | 0.3 | 0.15 | 0.2 | 0.18 |
| combined | 0.3 | 0.25 | 0.05 | 0.47 |
| combined | 0.3 | 0.25 | 0.1 | 0.33 |
| combined | 0.3 | 0.25 | 0.2 | 0.23 |
| combined | 0.3 | 0.4 | 0.05 | 0.65 |
| combined | 0.3 | 0.4 | 0.1 | 0.46 |
| combined | 0.3 | 0.4 | 0.2 | 0.30 |
| combined | 0.5 | 0.15 | 0.05 | 0.38 |
| combined | 0.5 | 0.15 | 0.1 | 0.30 |
| combined | 0.5 | 0.15 | 0.2 | 0.18 |
| combined | 0.5 | 0.25 | 0.05 | 0.44 |
| combined | 0.5 | 0.25 | 0.1 | 0.33 |
| combined | 0.5 | 0.25 | 0.2 | 0.24 |
| combined | 0.5 | 0.4 | 0.05 | 0.53 |
| combined | 0.5 | 0.4 | 0.1 | 0.38 |
| combined | 0.5 | 0.4 | 0.2 | 0.24 |
| latency | 0.1 | 0.15 | 0.05 | 0.05 |
| latency | 0.1 | 0.15 | 0.1 | 0.02 |
| latency | 0.1 | 0.15 | 0.2 | 0.02 |
| latency | 0.1 | 0.25 | 0.05 | 0.10 |
| latency | 0.1 | 0.25 | 0.1 | 0.05 |
| latency | 0.1 | 0.25 | 0.2 | 0.03 |
| latency | 0.1 | 0.4 | 0.05 | 0.11 |
| latency | 0.1 | 0.4 | 0.1 | 0.07 |
| latency | 0.1 | 0.4 | 0.2 | 0.04 |
| latency | 0.3 | 0.15 | 0.05 | 0.10 |
| latency | 0.3 | 0.15 | 0.1 | 0.09 |
| latency | 0.3 | 0.15 | 0.2 | 0.07 |
| latency | 0.3 | 0.25 | 0.05 | 0.16 |
| latency | 0.3 | 0.25 | 0.1 | 0.12 |
| latency | 0.3 | 0.25 | 0.2 | 0.07 |
| latency | 0.3 | 0.4 | 0.05 | 0.21 |
| latency | 0.3 | 0.4 | 0.1 | 0.12 |
| latency | 0.3 | 0.4 | 0.2 | 0.11 |
| latency | 0.5 | 0.15 | 0.05 | 0.17 |
| latency | 0.5 | 0.15 | 0.1 | 0.12 |
| latency | 0.5 | 0.15 | 0.2 | 0.07 |
| latency | 0.5 | 0.25 | 0.05 | 0.18 |
| latency | 0.5 | 0.25 | 0.1 | 0.12 |
| latency | 0.5 | 0.25 | 0.2 | 0.07 |
| latency | 0.5 | 0.4 | 0.05 | 0.22 |
| latency | 0.5 | 0.4 | 0.1 | 0.15 |
| latency | 0.5 | 0.4 | 0.2 | 0.11 |
| privacy | 0.1 | 0.15 | 0.05 | 0.00 |
| privacy | 0.1 | 0.15 | 0.1 | 0.00 |
| privacy | 0.1 | 0.15 | 0.2 | 0.00 |
| privacy | 0.1 | 0.25 | 0.05 | 0.00 |
| privacy | 0.1 | 0.25 | 0.1 | 0.00 |
| privacy | 0.1 | 0.25 | 0.2 | 0.00 |
| privacy | 0.1 | 0.4 | 0.05 | 0.00 |
| privacy | 0.1 | 0.4 | 0.1 | 0.00 |
| privacy | 0.1 | 0.4 | 0.2 | 0.00 |
| privacy | 0.3 | 0.15 | 0.05 | 0.00 |
| privacy | 0.3 | 0.15 | 0.1 | 0.00 |
| privacy | 0.3 | 0.15 | 0.2 | 0.00 |
| privacy | 0.3 | 0.25 | 0.05 | 0.00 |
| privacy | 0.3 | 0.25 | 0.1 | 0.00 |
| privacy | 0.3 | 0.25 | 0.2 | 0.00 |
| privacy | 0.3 | 0.4 | 0.05 | 0.00 |
| privacy | 0.3 | 0.4 | 0.1 | 0.00 |
| privacy | 0.3 | 0.4 | 0.2 | 0.00 |
| privacy | 0.5 | 0.15 | 0.05 | 0.00 |
| privacy | 0.5 | 0.15 | 0.1 | 0.00 |
| privacy | 0.5 | 0.15 | 0.2 | 0.00 |
| privacy | 0.5 | 0.25 | 0.05 | 0.00 |
| privacy | 0.5 | 0.25 | 0.1 | 0.00 |
| privacy | 0.5 | 0.25 | 0.2 | 0.00 |
| privacy | 0.5 | 0.4 | 0.05 | 0.00 |
| privacy | 0.5 | 0.4 | 0.1 | 0.00 |
| privacy | 0.5 | 0.4 | 0.2 | 0.00 |
| reliability | 0.1 | 0.15 | 0.05 | 0.25 |
| reliability | 0.1 | 0.15 | 0.1 | 0.26 |
| reliability | 0.1 | 0.15 | 0.2 | 0.13 |
| reliability | 0.1 | 0.25 | 0.05 | 0.42 |
| reliability | 0.1 | 0.25 | 0.1 | 0.34 |
| reliability | 0.1 | 0.25 | 0.2 | 0.26 |
| reliability | 0.1 | 0.4 | 0.05 | 0.72 |
| reliability | 0.1 | 0.4 | 0.1 | 0.57 |
| reliability | 0.1 | 0.4 | 0.2 | 0.26 |
| reliability | 0.3 | 0.15 | 0.05 | 0.26 |
| reliability | 0.3 | 0.15 | 0.1 | 0.17 |
| reliability | 0.3 | 0.15 | 0.2 | 0.11 |
| reliability | 0.3 | 0.25 | 0.05 | 0.30 |
| reliability | 0.3 | 0.25 | 0.1 | 0.19 |
| reliability | 0.3 | 0.25 | 0.2 | 0.13 |
| reliability | 0.3 | 0.4 | 0.05 | 0.35 |
| reliability | 0.3 | 0.4 | 0.1 | 0.28 |
| reliability | 0.3 | 0.4 | 0.2 | 0.16 |
| reliability | 0.5 | 0.15 | 0.05 | 0.21 |
| reliability | 0.5 | 0.15 | 0.1 | 0.17 |
| reliability | 0.5 | 0.15 | 0.2 | 0.08 |
| reliability | 0.5 | 0.25 | 0.05 | 0.23 |
| reliability | 0.5 | 0.25 | 0.1 | 0.15 |
| reliability | 0.5 | 0.25 | 0.2 | 0.09 |
| reliability | 0.5 | 0.4 | 0.05 | 0.25 |
| reliability | 0.5 | 0.4 | 0.1 | 0.19 |
| reliability | 0.5 | 0.4 | 0.2 | 0.14 |
| utility | 0.1 | 0.15 | 0.05 | 0.31 |
| utility | 0.1 | 0.15 | 0.1 | 0.18 |
| utility | 0.1 | 0.15 | 0.2 | 0.14 |
| utility | 0.1 | 0.25 | 0.05 | 0.44 |
| utility | 0.1 | 0.25 | 0.1 | 0.27 |
| utility | 0.1 | 0.25 | 0.2 | 0.17 |
| utility | 0.1 | 0.4 | 0.05 | 0.56 |
| utility | 0.1 | 0.4 | 0.1 | 0.43 |
| utility | 0.1 | 0.4 | 0.2 | 0.26 |
| utility | 0.3 | 0.15 | 0.05 | 0.24 |
| utility | 0.3 | 0.15 | 0.1 | 0.18 |
| utility | 0.3 | 0.15 | 0.2 | 0.12 |
| utility | 0.3 | 0.25 | 0.05 | 0.31 |
| utility | 0.3 | 0.25 | 0.1 | 0.21 |
| utility | 0.3 | 0.25 | 0.2 | 0.14 |
| utility | 0.3 | 0.4 | 0.05 | 0.39 |
| utility | 0.3 | 0.4 | 0.1 | 0.28 |
| utility | 0.3 | 0.4 | 0.2 | 0.18 |
| utility | 0.5 | 0.15 | 0.05 | 0.24 |
| utility | 0.5 | 0.15 | 0.1 | 0.18 |
| utility | 0.5 | 0.15 | 0.2 | 0.10 |
| utility | 0.5 | 0.25 | 0.05 | 0.25 |
| utility | 0.5 | 0.25 | 0.1 | 0.20 |
| utility | 0.5 | 0.25 | 0.2 | 0.11 |
| utility | 0.5 | 0.4 | 0.05 | 0.33 |
| utility | 0.5 | 0.4 | 0.1 | 0.21 |
| utility | 0.5 | 0.4 | 0.2 | 0.15 |

## Closed-loop operation over a query stream

Means over rounds 30-39 (late loop), 6 runs per dataset, 40 rounds.

| Audit rate | Policy | UAV | MAE | Dishonest share | Trust error | Owners audited |
| --- | --- | --- | --- | --- | --- | --- |
| 0 | no-audit | 0.136 | 8.89 | 30.7% | 0.528 | 0 |
| 0 | static-prior | 0.129 | 4.67 | 28.4% | 0.528 | 0 |
| 0.1 | closed-loop | 0.125 | 5.96 | 31.5% | 0.471 | 27 |
| 0.1 | closed-loop+explore | 0.091 | 5.55 | 29.9% | 0.469 | 27 |
| 0.1 | oracle-profile | 0.232 | 2.81 | 16.6% | 0.442 | 28 |
| 0.35 | closed-loop | 0.106 | 6.18 | 38.0% | 0.376 | 43 |
| 0.35 | closed-loop+explore | 0.089 | 5.06 | 27.0% | 0.368 | 49 |
| 0.35 | oracle-profile | 0.211 | 3.63 | 17.3% | 0.327 | 41 |
| 1 | closed-loop | 0.159 | 5.61 | 30.2% | 0.281 | 51 |
| 1 | closed-loop+explore | 0.136 | 4.76 | 17.6% | 0.231 | 60 |
| 1 | oracle-profile | 0.210 | 3.20 | 17.5% | 0.195 | 44 |

## Owner-level release: clipping norm sweep

| Dataset | Mechanism | epsilon | MAE |
| --- | --- | --- | --- |
| METR-LA | owner_level_avg | 1 | 15.29 |
| METR-LA | owner_level_avg | 2 | 9.38 |
| METR-LA | owner_level_avg | 4 | 7.86 |
| METR-LA | owner_level_avg | 8 | 7.05 |
| METR-LA | owner_level_avg_gamma0.5 | 1 | 9.97 |
| METR-LA | owner_level_avg_gamma0.5 | 2 | 8.14 |
| METR-LA | owner_level_avg_gamma0.5 | 4 | 7.77 |
| METR-LA | owner_level_avg_gamma0.5 | 8 | 7.62 |
| METR-LA | owner_level_avg_gamma2 | 1 | 27.38 |
| METR-LA | owner_level_avg_gamma2 | 2 | 14.93 |
| METR-LA | owner_level_avg_gamma2 | 4 | 9.54 |
| METR-LA | owner_level_avg_gamma2 | 8 | 7.74 |
| METR-LA | owner_level_avg_gamma4 | 1 | 55.54 |
| METR-LA | owner_level_avg_gamma4 | 2 | 28.98 |
| METR-LA | owner_level_avg_gamma4 | 4 | 14.31 |
| METR-LA | owner_level_avg_gamma4 | 8 | 9.05 |
| METR-LA | owner_level_avg_noiseless | inf | 6.81 |
| PEMS-BAY | owner_level_avg | 1 | 7.30 |
| PEMS-BAY | owner_level_avg | 2 | 4.00 |
| PEMS-BAY | owner_level_avg | 4 | 2.86 |
| PEMS-BAY | owner_level_avg | 8 | 2.43 |
| PEMS-BAY | owner_level_avg_gamma0.5 | 1 | 4.29 |
| PEMS-BAY | owner_level_avg_gamma0.5 | 2 | 2.86 |
| PEMS-BAY | owner_level_avg_gamma0.5 | 4 | 2.48 |
| PEMS-BAY | owner_level_avg_gamma0.5 | 8 | 2.38 |
| PEMS-BAY | owner_level_avg_gamma2 | 1 | 14.14 |
| PEMS-BAY | owner_level_avg_gamma2 | 2 | 6.83 |
| PEMS-BAY | owner_level_avg_gamma2 | 4 | 4.27 |
| PEMS-BAY | owner_level_avg_gamma2 | 8 | 2.83 |
| PEMS-BAY | owner_level_avg_gamma4 | 1 | 27.98 |
| PEMS-BAY | owner_level_avg_gamma4 | 2 | 13.81 |
| PEMS-BAY | owner_level_avg_gamma4 | 4 | 6.77 |
| PEMS-BAY | owner_level_avg_gamma4 | 8 | 3.94 |
| PEMS-BAY | owner_level_avg_noiseless | inf | 2.30 |
