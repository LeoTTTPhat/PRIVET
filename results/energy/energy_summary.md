# Energy Model Calibration and Sensitivity

## Modeled energy per private contribution

| Payload | Device class | Energy mJ (pool mean) | Energy mJ (selected) | Tx share | Idle share | CPU share |
| --- | --- | --- | --- | --- | --- | --- |
| centroid_release | roadside_nbiot | 3040.59 | 3039.42 | 0.992 | 0.001 | 0.00003 |
| centroid_release | smartphone_lte | 539.48 | 397.82 | 0.097 | 0.903 | 0.00002 |
| centroid_release | vehicle_obu | 1008.57 | 725.83 | 0.029 | 0.971 | 0.00000 |
| centroid_release | wearable_ble | 28.72 | 25.19 | 0.571 | 0.418 | 0.00146 |
| coefficient_release | roadside_nbiot | 50.56 | 49.38 | 0.514 | 0.080 | 0.00008 |
| coefficient_release | smartphone_lte | 491.42 | 349.99 | 0.001 | 0.998 | 0.00000 |
| coefficient_release | vehicle_obu | 981.87 | 699.03 | 0.000 | 0.999 | 0.00000 |
| coefficient_release | wearable_ble | 12.66 | 9.13 | 0.012 | 0.966 | 0.00018 |

## Selection sensitivity to coefficient error

| Payload | Device class | Perturbation | Jaccard | Kendall tau | UAV delta |
| --- | --- | --- | --- | --- | --- |
| centroid_release | roadside_nbiot | class mismatch | 0.961 | 0.998 | -0.0012 |
| centroid_release | roadside_nbiot | coefficient noise | 1.000 | 1.000 | +0.0000 |
| centroid_release | smartphone_lte | class mismatch | 0.976 | 0.998 | +0.0001 |
| centroid_release | smartphone_lte | coefficient noise | 0.992 | 1.000 | -0.0011 |
| centroid_release | vehicle_obu | class mismatch | 0.976 | 0.998 | +0.0026 |
| centroid_release | vehicle_obu | coefficient noise | 0.999 | 1.000 | +0.0002 |
| centroid_release | wearable_ble | class mismatch | 0.973 | 0.998 | -0.0009 |
| centroid_release | wearable_ble | coefficient noise | 0.991 | 1.000 | +0.0003 |
| coefficient_release | roadside_nbiot | class mismatch | 0.958 | 0.997 | -0.0023 |
| coefficient_release | roadside_nbiot | coefficient noise | 0.989 | 1.000 | -0.0002 |
| coefficient_release | smartphone_lte | class mismatch | 0.982 | 0.999 | +0.0006 |
| coefficient_release | smartphone_lte | coefficient noise | 0.996 | 1.000 | -0.0003 |
| coefficient_release | vehicle_obu | class mismatch | 0.982 | 0.999 | +0.0006 |
| coefficient_release | vehicle_obu | coefficient noise | 1.000 | 1.000 | -0.0000 |
| coefficient_release | wearable_ble | class mismatch | 0.982 | 0.999 | +0.0016 |
| coefficient_release | wearable_ble | coefficient noise | 0.999 | 1.000 | +0.0003 |
