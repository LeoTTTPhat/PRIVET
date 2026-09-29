# State-of-the-Art Constrained Selection Comparison

Unified adjusted value (UAV), mean +/- 95% CI over scenarios and runs.
Paired columns give the mean difference against PRIVET-A in the same cell; * marks a CI excluding zero.

| Method | Family | UCI-HAR | METR-LA | PEMS-BAY | Mean rank | Paired vs PRIVET-A (HAR) | Paired vs PRIVET-A (traffic) |
| --- | --- | --- | --- | --- | --- | --- | --- |
| PRIVET-M | proposed | 0.267±0.011 | 0.483±0.010 | 0.426±0.011 | 2.5 | +0.0316* | +0.1140* |
| MKG | submodular | 0.245±0.018 | 0.380±0.008 | 0.309±0.005 | 3.4 | +0.0097* | +0.0040* |
| PRIVET-A | proposed | 0.235±0.018 | 0.372±0.007 | 0.309±0.007 | 5.4 | +0.0000 | +0.0000 |
| Objective-greedy | constrained | 0.238±0.018 | 0.351±0.006 | 0.318±0.007 | 5.8 | +0.0030* | -0.0057* |
| PRIVET | proposed | 0.235±0.017 | 0.356±0.007 | 0.298±0.006 | 6.2 | +0.0003 | -0.0133* |
| MSensing-auction | incentive | 0.236±0.017 | 0.351±0.006 | 0.306±0.006 | 6.2 | +0.0007 | -0.0120* |
| PE-Greedy | submodular | 0.235±0.018 | 0.368±0.009 | 0.288±0.007 | 6.7 | +0.0005 | -0.0128* |
| CELF | submodular | 0.235±0.017 | 0.356±0.007 | 0.298±0.006 | 7.2 | +0.0003 | -0.0133* |
| Lagrangian | constrained | 0.226±0.017 | 0.352±0.006 | 0.308±0.006 | 7.5 | -0.0087* | -0.0108* |
| FedCS | fed-selection | 0.222±0.017 | 0.345±0.007 | 0.285±0.008 | 8.6 | -0.0127* | -0.0257* |
| HFEL-incentive | incentive | 0.189±0.016 | 0.358±0.007 | 0.293±0.005 | 9.9 | -0.0459* | -0.0152* |
| Oort | fed-selection | 0.211±0.017 | 0.289±0.011 | 0.282±0.010 | 10.8 | -0.0240* | -0.0554* |
| Utility-only | heuristic | 0.175±0.016 | 0.287±0.011 | 0.280±0.008 | 12.5 | -0.0603* | -0.0570* |
| Random | heuristic | 0.175±0.016 | 0.294±0.011 | 0.268±0.011 | 12.5 | -0.0596* | -0.0596* |

## Rank of PRIVET-A and PRIVET by scenario (UAV)

| Dataset | Scenario | Best method | PRIVET-A rank | PRIVET rank | Oort rank | FedCS rank |
| --- | --- | --- | --- | --- | --- | --- |
| METR-LA | deadline_tight | PRIVET-M (0.500) | 3 | 4 | 14 | 10 |
| METR-LA | dropout_30 | PRIVET-M (0.451) | 3 | 9 | 14 | 6 |
| METR-LA | iot_network | PRIVET-M (0.428) | 6 | 4 | 12 | 11 |
| METR-LA | main | PRIVET-M (0.519) | 3 | 10 | 14 | 8 |
| METR-LA | observed_trace | PRIVET-M (0.501) | 3 | 8 | 13 | 5 |
| METR-LA | privacy_strict | PRIVET-M (0.498) | 4 | 5 | 12 | 11 |
| PEMS-BAY | deadline_tight | PRIVET-M (0.430) | 8 | 11 | 10 | 6 |
| PEMS-BAY | dropout_30 | PRIVET-M (0.402) | 5 | 7 | 11 | 6 |
| PEMS-BAY | iot_network | PRIVET-M (0.382) | 4 | 5 | 12 | 11 |
| PEMS-BAY | main | PRIVET-M (0.449) | 8 | 5 | 14 | 10 |
| PEMS-BAY | observed_trace | PRIVET-M (0.444) | 2 | 6 | 10 | 14 |
| PEMS-BAY | privacy_strict | PRIVET-M (0.451) | 2 | 9 | 8 | 11 |
| UCI-HAR | budget_limited | PRIVET-M (0.294) | 6 | 7 | 11 | 10 |
| UCI-HAR | deadline_tight | PRIVET-M (0.287) | 8 | 4 | 11 | 7 |
| UCI-HAR | dropout_30 | PRIVET-M (0.171) | 8 | 5 | 11 | 9 |
| UCI-HAR | main | MKG (0.309) | 5 | 7 | 11 | 10 |
| UCI-HAR | privacy_strict | MKG (0.274) | 4 | 6 | 11 | 10 |

## Selection cost

| Method | Score evaluations | Selection ms |
| --- | --- | --- |
| Random | 0 | 0.047 |
| Oort | 40 | 0.093 |
| FedCS | 40 | 0.042 |
| HFEL-incentive | 40 | 0.099 |
| MSensing-auction | 40 | 0.065 |
| CELF | 51 | 0.083 |
| Objective-greedy | 412 | 0.785 |
| PRIVET-A | 418 | 1.574 |
| PRIVET | 418 | 0.758 |
| MKG | 419 | 1.048 |
| PRIVET-M | 419 | 5.181 |
| Lagrangian | 428 | 0.785 |
| Utility-only | 432 | 0.794 |
| PE-Greedy | 19812 | 51.483 |
