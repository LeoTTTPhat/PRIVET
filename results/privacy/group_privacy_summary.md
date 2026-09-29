# Group Privacy for DP Traffic Forecasting

## Analytic accounting

Group size k = 1 (one traffic window), 13 (one raw 5-minute reading, which appears in 12 lag
features plus one target), and 140 (all windows contributed by one sensor owner).

| eps_record | k | eps (linear sensitivity) | eps (zCDP) | log10 delta (black-box group bound) |
| --- | --- | --- | --- | --- |
| 0.5 | 1 | 0.50 | 0.50 | -5.0 |
| 0.5 | 13 | 6.50 | 7.34 | -1.3 |
| 0.5 | 140 | 70.00 | 173.71 | 27.3 |
| 1.0 | 1 | 1.00 | 1.01 | -5.0 |
| 1.0 | 13 | 13.00 | 16.48 | 1.3 |
| 1.0 | 140 | 140.00 | 556.18 | 57.5 |
| 2.0 | 1 | 2.00 | 2.07 | -5.0 |
| 2.0 | 13 | 26.00 | 40.15 | 6.5 |
| 2.0 | 140 | 280.00 | 1947.39 | 117.9 |
| 4.0 | 1 | 4.00 | 4.30 | -5.0 |
| 4.0 | 13 | 52.00 | 109.10 | 17.0 |
| 4.0 | 140 | 560.00 | 7234.91 | 238.6 |
| 8.0 | 1 | 8.00 | 9.29 | -5.0 |
| 8.0 | 13 | 104.00 | 333.41 | 37.8 |
| 8.0 | 140 | 1120.00 | 27830.34 | 480.1 |

## Measured forecasting cost (MAE, mean +/- 95% CI over runs and noise draws)

| Dataset | Mechanism | Unit | epsilon (unit) | epsilon (record) | MAE |
| --- | --- | --- | --- | --- | --- |
| METR-LA | group_privacy_naive | owner | 1 | 0.0071 | 161.571 ± 9.667 |
| METR-LA | group_privacy_naive | owner | 2 | 0.0143 | 75.204 ± 5.382 |
| METR-LA | group_privacy_naive | owner | 4 | 0.0286 | 41.148 ± 2.651 |
| METR-LA | group_privacy_naive | owner | 8 | 0.0571 | 20.003 ± 1.119 |
| METR-LA | group_privacy_reading | reading | 1 | 0.0769 | 14.624 ± 1.083 |
| METR-LA | group_privacy_reading | reading | 2 | 0.1538 | 8.954 ± 0.527 |
| METR-LA | group_privacy_reading | reading | 4 | 0.3077 | 5.794 ± 0.222 |
| METR-LA | group_privacy_reading | reading | 8 | 0.6154 | 4.761 ± 0.085 |
| METR-LA | non_private | none | inf | inf | 2.542 ± 0.014 |
| METR-LA | owner_level_avg | owner | 1 | n/a | 15.288 ± 1.315 |
| METR-LA | owner_level_avg | owner | 2 | n/a | 9.384 ± 0.492 |
| METR-LA | owner_level_avg | owner | 4 | n/a | 7.863 ± 0.344 |
| METR-LA | owner_level_avg | owner | 8 | n/a | 7.054 ± 0.234 |
| METR-LA | owner_level_avg_gamma0.5 | owner | 1 | n/a | 9.965 ± 0.472 |
| METR-LA | owner_level_avg_gamma0.5 | owner | 2 | n/a | 8.136 ± 0.365 |
| METR-LA | owner_level_avg_gamma0.5 | owner | 4 | n/a | 7.772 ± 0.237 |
| METR-LA | owner_level_avg_gamma0.5 | owner | 8 | n/a | 7.624 ± 0.153 |
| METR-LA | owner_level_avg_gamma2 | owner | 1 | n/a | 27.378 ± 1.856 |
| METR-LA | owner_level_avg_gamma2 | owner | 2 | n/a | 14.929 ± 0.911 |
| METR-LA | owner_level_avg_gamma2 | owner | 4 | n/a | 9.540 ± 0.588 |
| METR-LA | owner_level_avg_gamma2 | owner | 8 | n/a | 7.741 ± 0.406 |
| METR-LA | owner_level_avg_gamma4 | owner | 1 | n/a | 55.537 ± 3.694 |
| METR-LA | owner_level_avg_gamma4 | owner | 2 | n/a | 28.979 ± 1.324 |
| METR-LA | owner_level_avg_gamma4 | owner | 4 | n/a | 14.315 ± 1.127 |
| METR-LA | owner_level_avg_gamma4 | owner | 8 | n/a | 9.049 ± 0.493 |
| METR-LA | owner_level_avg_noiseless | owner | inf | n/a | 6.809 ± 0.119 |
| METR-LA | record_dp | window | 0.5 | 0.5000 | 5.130 ± 0.130 |
| METR-LA | record_dp | window | 1 | 1.0000 | 4.612 ± 0.085 |
| METR-LA | record_dp | window | 2 | 2.0000 | 4.458 ± 0.075 |
| METR-LA | record_dp | window | 4 | 4.0000 | 4.422 ± 0.074 |
| METR-LA | record_dp | window | 8 | 8.0000 | 4.422 ± 0.075 |
| PEMS-BAY | group_privacy_naive | owner | 1 | 0.0071 | 121.088 ± 8.516 |
| PEMS-BAY | group_privacy_naive | owner | 2 | 0.0143 | 64.115 ± 4.895 |
| PEMS-BAY | group_privacy_naive | owner | 4 | 0.0286 | 28.395 ± 2.201 |
| PEMS-BAY | group_privacy_naive | owner | 8 | 0.0571 | 15.730 ± 1.118 |
| PEMS-BAY | group_privacy_reading | reading | 1 | 0.0769 | 11.559 ± 1.494 |
| PEMS-BAY | group_privacy_reading | reading | 2 | 0.1538 | 6.847 ± 0.411 |
| PEMS-BAY | group_privacy_reading | reading | 4 | 0.3077 | 3.877 ± 0.332 |
| PEMS-BAY | group_privacy_reading | reading | 8 | 0.6154 | 3.126 ± 0.206 |
| PEMS-BAY | non_private | none | inf | inf | 1.581 ± 0.022 |
| PEMS-BAY | owner_level_avg | owner | 1 | n/a | 7.298 ± 0.467 |
| PEMS-BAY | owner_level_avg | owner | 2 | n/a | 4.003 ± 0.378 |
| PEMS-BAY | owner_level_avg | owner | 4 | n/a | 2.858 ± 0.067 |
| PEMS-BAY | owner_level_avg | owner | 8 | n/a | 2.433 ± 0.042 |
| PEMS-BAY | owner_level_avg_gamma0.5 | owner | 1 | n/a | 4.287 ± 0.165 |
| PEMS-BAY | owner_level_avg_gamma0.5 | owner | 2 | n/a | 2.859 ± 0.101 |
| PEMS-BAY | owner_level_avg_gamma0.5 | owner | 4 | n/a | 2.480 ± 0.028 |
| PEMS-BAY | owner_level_avg_gamma0.5 | owner | 8 | n/a | 2.375 ± 0.026 |
| PEMS-BAY | owner_level_avg_gamma2 | owner | 1 | n/a | 14.144 ± 1.332 |
| PEMS-BAY | owner_level_avg_gamma2 | owner | 2 | n/a | 6.826 ± 0.305 |
| PEMS-BAY | owner_level_avg_gamma2 | owner | 4 | n/a | 4.272 ± 0.284 |
| PEMS-BAY | owner_level_avg_gamma2 | owner | 8 | n/a | 2.829 ± 0.083 |
| PEMS-BAY | owner_level_avg_gamma4 | owner | 1 | n/a | 27.984 ± 1.768 |
| PEMS-BAY | owner_level_avg_gamma4 | owner | 2 | n/a | 13.808 ± 0.410 |
| PEMS-BAY | owner_level_avg_gamma4 | owner | 4 | n/a | 6.766 ± 0.450 |
| PEMS-BAY | owner_level_avg_gamma4 | owner | 8 | n/a | 3.942 ± 0.333 |
| PEMS-BAY | owner_level_avg_noiseless | owner | inf | n/a | 2.301 ± 0.019 |
| PEMS-BAY | record_dp | window | 0.5 | 0.5000 | 3.173 ± 0.157 |
| PEMS-BAY | record_dp | window | 1 | 1.0000 | 2.918 ± 0.246 |
| PEMS-BAY | record_dp | window | 2 | 2.0000 | 2.749 ± 0.227 |
| PEMS-BAY | record_dp | window | 4 | 4.0000 | 2.706 ± 0.243 |
| PEMS-BAY | record_dp | window | 8 | 8.0000 | 2.693 ± 0.255 |
