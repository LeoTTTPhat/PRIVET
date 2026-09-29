#!/usr/bin/env python3
"""Dataset-independent normalized metrics used across UCI HAR and traffic tables.

Reviewers asked for a single normalized scale so that HAR classification and
traffic forecasting results can be compared directly. Every quantity below is
defined identically for both workloads:

``task_quality``      task performance mapped to [0, 1]. Classification uses
                      macro-F1; forecasting uses the skill score
                      ``1 - MAE / MAE_prior`` against the median predictor.
``privacy_use``       consumed privacy budget divided by the query bound E_q.
``cost_use``          consumed payment/energy cost divided by the budget B_q.
``latency_use``       worst selected latency divided by the deadline T_q.
``uav``               unified adjusted value
                      ``Q * Pi * Trust - 0.10 (p_hat + c_hat + l_hat)``.
``balanced_area``     non-scalarized aggregate
                      ``(Pi * Q * (1 - p_hat) * (1 - l_hat)) ** 0.25``.
``nav``               within-cell min-max normalization of ``uav`` in [0, 1].
"""

from __future__ import annotations

from collections import defaultdict

LAMBDA_PRIVACY = 0.10
LAMBDA_COST = 0.10
LAMBDA_LATENCY = 0.10


def clip01(value: float) -> float:
    return max(0.0, min(1.0, value))


def skill_score(mae: float, mae_prior: float) -> float:
    if mae_prior <= 0.0:
        return 0.0
    return clip01(1.0 - mae / mae_prior)


def unified_metrics(
    task_quality: float,
    query_success: float,
    avg_trust: float,
    privacy_used: float,
    cost_used: float,
    latency_max: float,
    privacy_bound: float,
    budget: float,
    deadline: float,
) -> dict[str, float]:
    p_hat = clip01(privacy_used / privacy_bound) if privacy_bound > 0 else 0.0
    c_hat = clip01(cost_used / budget) if budget > 0 else 0.0
    l_hat = clip01(latency_max / deadline) if deadline > 0 else 0.0
    q = clip01(task_quality)
    uav = (
        q * query_success * avg_trust
        - LAMBDA_PRIVACY * p_hat
        - LAMBDA_COST * c_hat
        - LAMBDA_LATENCY * l_hat
    )
    area = (query_success * q * (1.0 - p_hat) * (1.0 - l_hat)) ** 0.25
    return {
        "task_quality": q,
        "privacy_use": p_hat,
        "cost_use": c_hat,
        "latency_use": l_hat,
        "uav": uav,
        "balanced_area": area,
    }


def add_within_cell_normalization(rows: list[dict], cell_keys: tuple[str, ...], field: str = "uav", out: str = "nav") -> None:
    """Min-max normalize ``field`` inside each experimental cell."""
    cells: dict[tuple, list[dict]] = defaultdict(list)
    for row in rows:
        cells[tuple(row[k] for k in cell_keys)].append(row)
    for group in cells.values():
        values = [float(r[field]) for r in group]
        lo, hi = min(values), max(values)
        span = hi - lo if hi > lo else 1.0
        for r in group:
            r[out] = (float(r[field]) - lo) / span
