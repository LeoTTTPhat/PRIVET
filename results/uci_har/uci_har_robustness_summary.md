# UCI HAR Robustness and Ablation Summary

Input: `results/uci_har/uci_har_robustness_results.csv`

Owner profile file: `results/uci_har/uci_har_owner_profiles.csv`

Each UCI HAR training subject is simulated as one private edge data owner. For every owner, the pipeline estimates local quality, marginal validation gain, privacy cost, reliability trace, and trust score.

## Top Owner Profiles by Marginal Gain

| subject | samples | quality | marginal_gain | privacy_cost | reliability | trust |
| --- | --- | --- | --- | --- | --- | --- |
| 1 | 265.0000 | 0.7953 | 0.0053 | 0.8376 | 0.3980 | 0.8573 |
| 17 | 285.0000 | 0.8784 | 0.0051 | 0.8498 | 0.3804 | 0.8566 |
| 11 | 246.0000 | 0.7585 | 0.0042 | 0.8354 | 0.3743 | 0.8726 |
| 22 | 242.0000 | 0.7488 | 0.0038 | 0.8295 | 0.3915 | 0.8279 |
| 25 | 326.0000 | 0.7497 | 0.0027 | 0.8670 | 0.4600 | 0.8093 |
| 29 | 260.0000 | 0.8085 | 0.0014 | 0.8394 | 0.4767 | 0.8349 |
| 15 | 265.0000 | 0.8337 | 0.0012 | 0.8408 | 0.4275 | 0.9073 |
| 16 | 270.0000 | 0.7807 | 0.0010 | 0.8422 | 0.4581 | 0.8518 |

## Main Scenario: Ablations

| method | adjusted | macro_f1 | success | privacy | trust | reward_align |
| --- | --- | --- | --- | --- | --- | --- |
| ablate_no_deadline_constraint | 0.3067 | 0.8282 | 0.7092 | 8.4306 | 0.8525 | 0.2444 |
| rapid_kd | 0.3067 | 0.8282 | 0.7092 | 8.4306 | 0.8525 | 0.2444 |
| ablate_no_privacy_cost | 0.3049 | 0.8254 | 0.7092 | 8.4306 | 0.8525 | 0.2444 |
| ablate_no_diversity | 0.3044 | 0.8266 | 0.7073 | 8.4284 | 0.8530 | 0.1621 |
| ablate_no_reward_adjustment | 0.2947 | 0.8282 | 0.7092 | 8.4306 | 0.8525 | 0.0000 |
| ablate_no_trust | 0.2941 | 0.8181 | 0.7324 | 8.4522 | 0.8168 | 0.3801 |
| ablate_no_reliability | 0.2668 | 0.8328 | 0.6403 | 8.4329 | 0.8646 | 0.2509 |

## Main Scenario: Baselines

| method | adjusted | accuracy | macro_f1 | success | privacy | reward_align |
| --- | --- | --- | --- | --- | --- | --- |
| rapid_kd | 0.3067 | 0.8348 | 0.8282 | 0.7092 | 8.4306 | 0.2444 |
| pareto_greedy | 0.3023 | 0.8311 | 0.8248 | 0.7066 | 8.4298 | 1.0000 |
| lagrangian_knapsack | 0.2997 | 0.8289 | 0.8221 | 0.7029 | 8.4188 | 1.0000 |
| reliability_only | 0.2896 | 0.8263 | 0.8205 | 0.7446 | 8.4456 | 0.0000 |
| trust_utility | 0.2796 | 0.8418 | 0.8354 | 0.6584 | 8.4455 | 1.0000 |
| utility_only | 0.2596 | 0.8413 | 0.8353 | 0.6563 | 8.4577 | 1.0000 |
| quality_only | 0.2529 | 0.8351 | 0.8306 | 0.6561 | 8.4865 | 1.0000 |
| submodular_density | 0.2474 | 0.8401 | 0.8326 | 0.6376 | 8.4066 | 1.0000 |
| shapley_only_reward | 0.2460 | 0.8338 | 0.8278 | 0.6449 | 8.4613 | 1.0000 |
| cost_efficiency | 0.2436 | 0.8447 | 0.8384 | 0.6240 | 8.4359 | 1.0000 |
| dp_all_feasible | 0.2324 | 0.8285 | 0.8212 | 0.6512 | 8.3684 | 0.0000 |
| participation_count_reward | 0.2324 | 0.8285 | 0.8212 | 0.6512 | 8.3684 | 0.0000 |
| privacy_only | 0.2280 | 0.8261 | 0.8183 | 0.6474 | 8.3495 | 0.0000 |
| random | 0.2230 | 0.8338 | 0.8283 | 0.6452 | 8.4440 | 0.0000 |

## Stress Tests

| scenario | best_method | best_adjusted | rapid_adjusted | rapid_f1 | rapid_success | utility_f1 | reliability_success | privacy_used |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| budget_limited | ablate_no_deadline_constraint | 0.3048 | 0.3048 | 0.8256 | 0.7106 | 0.8352 | 0.7446 | 8.3495 |
| deadline_tight | ablate_no_deadline_constraint | 0.3033 | 0.3002 | 0.8248 | 0.6993 | 0.8308 | 0.7286 | 8.3495 |
| dropout_10 | ablate_no_deadline_constraint | -0.0221 | -0.0221 | 0.8264 | 0.2441 | 0.8358 | 0.2691 | 8.3495 |
| dropout_30 | submodular_density | -0.1889 | -0.1910 | 0.8332 | 0.0043 | 0.8369 | 0.0049 | 8.3495 |
| dropout_50 | submodular_density | -0.1912 | -0.1942 | 0.8280 | 0.0000 | 0.8387 | 0.0000 | 8.3495 |
| main | ablate_no_deadline_constraint | 0.3067 | 0.3067 | 0.8282 | 0.7092 | 0.8353 | 0.7446 | 8.3495 |
| poison_10 | ablate_no_deadline_constraint | 0.3028 | 0.3028 | 0.8245 | 0.7073 | 0.8353 | 0.7446 | 8.3495 |
| poison_25 | ablate_no_deadline_constraint | 0.2957 | 0.2957 | 0.8225 | 0.6995 | 0.8359 | 0.7446 | 8.3495 |
| poison_40 | ablate_no_privacy_cost | 0.2859 | 0.2854 | 0.8235 | 0.6883 | 0.8373 | 0.7446 | 8.3495 |
| privacy_strict | ablate_no_deadline_constraint | 0.3212 | 0.3212 | 0.7850 | 0.6859 | 0.7640 | 0.7165 | 5.8271 |
| stale_20 | ablate_no_deadline_constraint | 0.2885 | 0.2885 | 0.8277 | 0.6866 | 0.8308 | 0.7115 | 8.3495 |
| stale_40 | ablate_no_privacy_cost | 0.2612 | 0.2607 | 0.8239 | 0.6565 | 0.8296 | 0.6748 | 8.3495 |

## Interpretation

The expanded evaluation includes the requested baselines, ablations, and stress tests. RAPID-KD should be interpreted as a balanced valuation policy: it is expected to trade a small amount of raw predictive performance for better combined reliability, trust, privacy, and reward-aware value. The ablation table shows which components are active in a given data regime. The stress table shows whether reliability, privacy, deadline, stale-data, poisoning, and budget constraints change the best policy.
