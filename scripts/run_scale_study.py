#!/usr/bin/env python3
"""Scaling of the PRIVET selection layer with the candidate-pool size.

The end-to-end workloads use tens of owners because that is what the public
traffic and HAR datasets provide. This study isolates the selection layer and
drives it with synthetic pools of up to several thousand owners drawn from the
same owner-profile distributions as the traffic workload, measuring how selection cost
and achieved metric value scale.

Example:
    python3 scripts/run_scale_study.py --pools 60,250,1000,4000 --runs 5
"""

from __future__ import annotations

import argparse
import csv
import os
import random
import statistics as st
import sys
import time
from pathlib import Path

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import privet_selectors as ps


def synth_pool(n: int, rng: random.Random) -> list[ps.Cand]:
    """Owners drawn from the traffic owner-profile distributions."""
    cands = []
    for i in range(n):
        nratio = rng.uniform(0.4, 1.6)
        div = rng.uniform(0.0, 1.0)
        quality = rng.uniform(0.3, 1.0)
        gain = 0.62 * rng.uniform(0.05, 0.95) + 0.23 * quality + 0.15 * div
        cands.append(ps.Cand(
            idx=i,
            base_gain=gain,
            utility=rng.uniform(0.05, 0.95),
            quality=quality,
            diversity=div,
            privacy=0.45 + 0.42 * nratio + 0.30 * div,
            cost=0.35 + 0.35 * nratio + rng.uniform(0.0, 1.0),
            latency=0.14 + 0.68 * rng.betavariate(2, 4),
            reliability=min(0.99, max(0.05, rng.betavariate(6, 2))),
            trust=min(1.0, 0.52 + 0.40 * quality + rng.uniform(0.0, 0.1)),
            samples=int(140 * nratio),
            loss_rms=rng.uniform(0.05, 0.9),
        ))
    return cands


def main() -> None:
    p = argparse.ArgumentParser()
    p.add_argument("--pools", default="60,250,1000,4000")
    p.add_argument("--runs", type=int, default=5)
    p.add_argument("--seed", type=int, default=41)
    p.add_argument("--max-selected", type=int, default=16)
    p.add_argument("--out", default="results/scale/scale_study.csv")
    args = p.parse_args()

    pools = [int(v) for v in args.pools.split(",")]
    rows = []
    for n in pools:
        for run in range(args.runs):
            rng = random.Random(args.seed * 977 + n * 31 + run)
            cands = synth_pool(n, rng)
            # capacities scale with the pool so that the same fraction is affordable
            ctx = ps.Ctx(privacy_bound=18.0, budget=18.0, deadline=0.75,
                         max_selected=args.max_selected,
                         weight_privacy=0.010, weight_cost=0.006, weight_latency=0.004)
            gains = sorted((c.base_gain for c in cands), reverse=True)
            q_ref = 0.25 * sum(gains[: args.max_selected])
            policies = {
                "PRIVET-M": lambda c, t: ps.privet_metric(c, ctx, t),
                "PRIVET-M+screen": lambda c, t: ps.privet_metric(c, ctx, t, prefilter=64),
                "PRIVET-N": lambda c, t: ps.mkg(c, ctx, t),
                "CELF": lambda c, t: ps.celf(c, ctx, t),
                "Oort": lambda c, t: ps.oort(c, ctx, random.Random(run + 5), trace=t),
                "FedCS": lambda c, t: ps.fedcs(c, ctx, t),
                "Random": lambda c, t: ps.random_feasible(c, ctx, random.Random(run + 9)),
            }
            for name, fn in policies.items():
                trace = ps.SelectionTrace()
                t0 = time.perf_counter()
                sel = fn(cands, trace)
                ms = (time.perf_counter() - t0) * 1000.0
                rows.append({
                    "pool": n, "run": run, "method": name, "selected": len(sel),
                    "select_ms": round(ms, 3), "evaluations": trace.evaluations,
                    "metric_value": round(ps.metric_value(sel, ctx, q_ref), 5),
                    "privacy_used": round(sum(c.privacy for c in sel), 3),
                })
    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    with open(out, "w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=list(rows[0].keys()))
        w.writeheader()
        w.writerows(rows)
    print(f"wrote {len(rows)} rows to {out}")


if __name__ == "__main__":
    main()
