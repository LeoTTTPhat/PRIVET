#!/usr/bin/env python3
"""Shared selection policies for PRIVET and state-of-the-art comparators.

This module implements a dataset-independent view of a candidate source
(:class:`Cand`) plus the constrained selection policies compared in the experiments:

* ``privet``            -- fixed-weight reliability-aware value density (PRIVET).
* ``privet_adaptive``   -- PRIVET-A, residual-capacity-normalized density.
* ``objective_greedy``  -- greedy on the unnormalized adjusted-value objective.
* ``lagrangian``        -- fixed-multiplier Lagrangian relaxation.
* ``oort``              -- Oort statistical/system utility with pacing and
                           exploration (Lai et al., OSDI 2021).
* ``fedcs``             -- resource-aware client selection maximizing the number
                           of admitted clients (Nishio and Yonetani, ICC 2019).
* ``hfel``              -- two-level hierarchical incentive allocation in the
                           style of Lim et al. (IEEE IoT-J 2020).
* ``msensing``          -- budget-feasible reverse auction with the proportional
                           share rule (Yang et al., 2012; Singer, 2010).
* ``pe_greedy``         -- partial-enumeration knapsack greedy (Sviridenko 2004;
                           Kulik et al. 2009).
* ``celf``              -- cost-effective lazy forward greedy (Leskovec et al.
                           2007); identical selections to the density rule with
                           far fewer score evaluations.
* ``mkg``               -- multi-dimensional knapsack density greedy normalized
                           by total capacity rather than residual capacity.
* ``privet_metric``     -- PRIVET-M, greedy on the reported metric itself.
* ``random_feasible``   -- random feasible prefix.
"""

from __future__ import annotations

import heapq
import math
import random
from dataclasses import dataclass, field
from typing import Callable

EPS = 1e-9


@dataclass(frozen=True)
class Cand:
    """Dataset-independent candidate profile used by every selection policy."""

    idx: int
    base_gain: float          # blended task-utility estimate (submodular surrogate input)
    utility: float            # raw marginal task utility estimate
    quality: float
    diversity: float
    privacy: float
    cost: float
    latency: float
    reliability: float
    trust: float
    samples: int
    loss_rms: float           # local root-mean-square task loss (Oort statistical utility)
    hist: tuple[float, ...] = ()   # local label / regime histogram for coverage-aware utility


@dataclass
class Ctx:
    """Constraint context for one query."""

    privacy_bound: float
    budget: float
    deadline: float
    max_selected: int
    weight_privacy: float     # scalarization weight on privacy in the adjusted value
    weight_cost: float
    weight_latency: float


@dataclass
class SelectionTrace:
    """Bookkeeping for efficiency comparisons."""

    evaluations: int = 0
    extra: dict = field(default_factory=dict)


def feasible(sel: list[Cand], c: Cand, ctx: Ctx) -> bool:
    new = sel + [c]
    return (
        sum(o.privacy for o in new) <= ctx.privacy_bound
        and sum(o.cost for o in new) <= ctx.budget
        and max(o.latency for o in new) <= ctx.deadline
        and len(new) <= ctx.max_selected
    )


def private_value(c: Cand, ctx: Ctx) -> float:
    """Reliability/trust-adjusted value net of scalarized resource penalties."""
    return (
        c.base_gain * c.reliability * c.trust
        - ctx.weight_privacy * c.privacy
        - ctx.weight_cost * c.cost
        - ctx.weight_latency * c.latency
    )


# --------------------------------------------------------------------------
# score-based greedy driver
# --------------------------------------------------------------------------

def greedy(
    cands: list[Cand],
    score: Callable[[Cand, list[Cand]], float],
    ctx: Ctx,
    trace: SelectionTrace | None = None,
    require_positive: bool = True,
) -> list[Cand]:
    selected: list[Cand] = []
    remaining = list(cands)
    while remaining and len(selected) < ctx.max_selected:
        best = None
        best_score = 0.0 if require_positive else -math.inf
        for c in remaining:
            if not feasible(selected, c, ctx):
                continue
            s = score(c, selected)
            if trace is not None:
                trace.evaluations += 1
            if s > best_score:
                best, best_score = c, s
        if best is None:
            break
        selected.append(best)
        remaining = [c for c in remaining if c.idx != best.idx]
    return selected


# --------------------------------------------------------------------------
# PRIVET rules
# --------------------------------------------------------------------------

def privet_score(c: Cand, _sel: list[Cand]) -> float:
    return (
        c.base_gain * c.reliability * c.trust
        / (1.0 + 0.70 * c.privacy + 0.45 * c.cost + 0.30 * c.latency)
    )


def privet(cands: list[Cand], ctx: Ctx, trace: SelectionTrace | None = None) -> list[Cand]:
    return greedy(cands, privet_score, ctx, trace)


def residual_ratio(c: Cand, sel: list[Cand], ctx: Ctx) -> float:
    """Mean consumption-to-residual-capacity ratio across the active constraints."""
    used_p = sum(o.privacy for o in sel)
    used_c = sum(o.cost for o in sel)
    lat_max = max((o.latency for o in sel), default=0.0)
    r_p = c.privacy / max(ctx.privacy_bound - used_p, EPS)
    r_c = c.cost / max(ctx.budget - used_c, EPS)
    r_l = c.latency / max(ctx.deadline - lat_max, EPS)
    r_k = 1.0 / max(ctx.max_selected - len(sel), 1)
    return (r_p + r_c + r_l + r_k) / 4.0


def privet_adaptive_factory(ctx: Ctx, kappa: float = 1.0) -> Callable[[Cand, list[Cand]], float]:
    def score(c: Cand, sel: list[Cand]) -> float:
        value = private_value(c, ctx)
        if value <= 0.0:
            return 0.0
        return value / (1.0 + kappa * residual_ratio(c, sel, ctx))

    return score


def privet_adaptive(cands: list[Cand], ctx: Ctx, kappa: float = 1.0, trace: SelectionTrace | None = None) -> list[Cand]:
    return greedy(cands, privet_adaptive_factory(ctx, kappa), ctx, trace)


def coverage_gain(c: Cand, sel: list[Cand]) -> float:
    """Marginal value of owner ``c`` under the log-coverage set utility.

    The set utility ``F(S) = sum_k log(1 + n_k(S))`` over label or regime bins
    ``k`` is monotone submodular, so ``F(S + c) - F(S)`` rewards both raw sample
    volume and complementarity with what ``S`` already covers, and decays as the
    bins that ``c`` holds fill up. This replaces the per-owner leave-one-out
    validation gain, which is the quantity that becomes unstable when local
    distributions are heterogeneous.
    """
    if not c.hist:
        return 0.0
    acc = [0.0] * len(c.hist)
    for o in sel:
        for k, v in enumerate(o.hist):
            if k < len(acc):
                acc[k] += v
    return sum(math.log1p(acc[k] + c.hist[k]) - math.log1p(acc[k]) for k in range(len(c.hist)))


def privet_coverage_factory(
    ctx: Ctx,
    cands: list[Cand],
    kappa: float = 1.0,
) -> Callable[[Cand, list[Cand]], float]:
    """PRIVET-C: coverage-aware submodular utility inside the PRIVET-A density rule."""
    normalizer = max((coverage_gain(c, []) for c in cands), default=1.0) or 1.0

    def score(c: Cand, sel: list[Cand]) -> float:
        cov = coverage_gain(c, sel) / normalizer
        base = 0.62 * cov + 0.23 * c.quality + 0.15 * c.diversity
        value = (
            base * c.reliability * c.trust
            - ctx.weight_privacy * c.privacy
            - ctx.weight_cost * c.cost
            - ctx.weight_latency * c.latency
        )
        if value <= 0.0:
            return 0.0
        return value / (1.0 + kappa * residual_ratio(c, sel, ctx))

    return score


def privet_coverage(cands: list[Cand], ctx: Ctx, kappa: float = 1.0, trace: SelectionTrace | None = None) -> list[Cand]:
    return greedy(cands, privet_coverage_factory(ctx, cands, kappa), ctx, trace)


# --------------------------------------------------------------------------
# component-matched constrained selectors
# --------------------------------------------------------------------------

def objective_greedy(cands: list[Cand], ctx: Ctx, trace: SelectionTrace | None = None) -> list[Cand]:
    return greedy(cands, lambda c, s: private_value(c, ctx), ctx, trace)


def lagrangian(cands: list[Cand], ctx: Ctx, trace: SelectionTrace | None = None) -> list[Cand]:
    def score(c: Cand, _s: list[Cand]) -> float:
        return c.utility * c.reliability * c.trust - 0.035 * c.privacy - 0.020 * c.cost - 0.015 * c.latency

    return greedy(cands, score, ctx, trace)


def utility_only(cands: list[Cand], ctx: Ctx, trace: SelectionTrace | None = None) -> list[Cand]:
    return greedy(cands, lambda c, s: c.utility, ctx, trace)


def mkg(cands: list[Cand], ctx: Ctx, trace: SelectionTrace | None = None) -> list[Cand]:
    """Multi-dimensional knapsack density greedy (capacity-normalized)."""

    def score(c: Cand, _s: list[Cand]) -> float:
        value = private_value(c, ctx)
        if value <= 0.0:
            return 0.0
        ratio = (
            c.privacy / max(ctx.privacy_bound, EPS)
            + c.cost / max(ctx.budget, EPS)
            + c.latency / max(ctx.deadline, EPS)
            + 1.0 / max(ctx.max_selected, 1)
        ) / 4.0
        return value / max(ratio, EPS)

    return greedy(cands, score, ctx, trace)


# --------------------------------------------------------------------------
# metric-aligned rule (PRIVET-M)
# --------------------------------------------------------------------------

def poisson_binomial_at_least_k(probs: list[float], k: int) -> float:
    """Probability that at least ``k`` of independent Bernoulli trials succeed."""
    if k <= 0:
        return 1.0
    dist = [1.0]
    for p in probs:
        p = min(max(p, 0.0), 1.0)
        nxt = [0.0] * (len(dist) + 1)
        for i, mass in enumerate(dist):
            nxt[i] += mass * (1.0 - p)
            nxt[i + 1] += mass * p
        dist = nxt
    return float(sum(dist[k:])) if k < len(dist) else 0.0


def metric_value(sel: list[Cand], ctx: Ctx, q_ref: float, lam: float = 0.10) -> float:
    """Selector-side proxy of the reported unified adjusted value.

    Unlike :func:`private_value`, which is additive over owners, this mirrors the
    reported metric: set-level completion multiplies aggregate quality, trust
    enters as a set average, and resources are charged against query capacity.
    """
    if not sel:
        return 0.0
    quality = min(1.0, sum(c.base_gain for c in sel) / max(q_ref, EPS))
    completion = poisson_binomial_at_least_k(
        [c.reliability for c in sel], max(1, math.ceil(0.35 * len(sel)))
    )
    trust = sum(c.trust for c in sel) / len(sel)
    p_hat = min(1.0, sum(c.privacy for c in sel) / max(ctx.privacy_bound, EPS))
    c_hat = min(1.0, sum(c.cost for c in sel) / max(ctx.budget, EPS))
    l_hat = min(1.0, max(c.latency for c in sel) / max(ctx.deadline, EPS))
    return quality * completion * trust - lam * (p_hat + c_hat + l_hat)


def privet_metric(
    cands: list[Cand],
    ctx: Ctx,
    trace: SelectionTrace | None = None,
    q_ref_frac: float = 0.25,
    lam: float = 0.10,
    prefilter: int | None = None,
) -> list[Cand]:
    """PRIVET-M: greedy on the reported metric, returning its best prefix.

    The metric is a set function whose first increment can be negative (one
    owner carries little aggregate quality but already charges resources), so a
    positive-marginal stopping rule would return the empty set. The rule
    therefore builds the full greedy order and keeps the prefix of highest
    metric value.
    """
    gains = sorted((c.base_gain for c in cands), reverse=True)
    q_ref = q_ref_frac * sum(gains[: max(1, ctx.max_selected)]) or 1.0

    if prefilter and len(cands) > prefilter:
        # cheap additive screen first: the metric rule then runs on a short list
        def density(c: Cand) -> float:
            value = private_value(c, ctx)
            if value <= 0.0:
                return 0.0
            ratio = (
                c.privacy / max(ctx.privacy_bound, EPS)
                + c.cost / max(ctx.budget, EPS)
                + c.latency / max(ctx.deadline, EPS)
                + 1.0 / max(ctx.max_selected, 1)
            ) / 4.0
            return value / max(ratio, EPS)

        cands = sorted(cands, key=density, reverse=True)[:prefilter]

    order: list[Cand] = []
    values: list[float] = []
    selected: list[Cand] = []
    while len(selected) < ctx.max_selected:
        best, best_val = None, -math.inf
        for c in cands:
            if any(o.idx == c.idx for o in selected) or not feasible(selected, c, ctx):
                continue
            val = metric_value(selected + [c], ctx, q_ref, lam)
            if trace is not None:
                trace.evaluations += 1
            if val > best_val:
                best, best_val = c, val
        if best is None:
            break
        selected.append(best)
        order.append(best)
        values.append(best_val)
    if not values:
        return []
    cut = max(range(len(values)), key=lambda i: values[i])
    return order[: cut + 1]


def set_value(sel: list[Cand], ctx: Ctx) -> float:
    return sum(private_value(c, ctx) for c in sel)


def pe_greedy(cands: list[Cand], ctx: Ctx, trace: SelectionTrace | None = None) -> list[Cand]:
    """Partial-enumeration knapsack greedy (Sviridenko 2004 / Kulik et al. 2009).

    Every singleton is used as a forced seed, the capacity-normalized density
    greedy completes the solution, and the best objective value is returned.
    """
    best_set = mkg(cands, ctx, trace)
    best_val = set_value(best_set, ctx)

    def density(c: Cand, _s: list[Cand]) -> float:
        value = private_value(c, ctx)
        if value <= 0.0:
            return 0.0
        ratio = (
            c.privacy / max(ctx.privacy_bound, EPS)
            + c.cost / max(ctx.budget, EPS)
            + c.latency / max(ctx.deadline, EPS)
            + 1.0 / max(ctx.max_selected, 1)
        ) / 4.0
        return value / max(ratio, EPS)

    for seed in cands:
        if not feasible([], seed, ctx):
            continue
        selected = [seed]
        remaining = [c for c in cands if c.idx != seed.idx]
        while remaining and len(selected) < ctx.max_selected:
            best, best_score = None, 0.0
            for c in remaining:
                if not feasible(selected, c, ctx):
                    continue
                s = density(c, selected)
                if trace is not None:
                    trace.evaluations += 1
                if s > best_score:
                    best, best_score = c, s
            if best is None:
                break
            selected.append(best)
            remaining = [c for c in remaining if c.idx != best.idx]
        val = set_value(selected, ctx)
        if val > best_val:
            best_set, best_val = selected, val
    return best_set


def celf(cands: list[Cand], ctx: Ctx, trace: SelectionTrace | None = None) -> list[Cand]:
    """Cost-effective lazy forward greedy over the PRIVET density rule."""
    heap: list[tuple[float, int, Cand]] = []
    for c in cands:
        s = privet_score(c, [])
        if trace is not None:
            trace.evaluations += 1
        heapq.heappush(heap, (-s, 0, c))
    selected: list[Cand] = []
    while heap and len(selected) < ctx.max_selected:
        neg_score, stamp, c = heapq.heappop(heap)
        if not feasible(selected, c, ctx):
            continue
        if stamp == len(selected):
            if -neg_score <= 0.0:
                break
            selected.append(c)
        else:
            s = privet_score(c, selected)
            if trace is not None:
                trace.evaluations += 1
            heapq.heappush(heap, (-s, len(selected), c))
    return selected


# --------------------------------------------------------------------------
# federated / crowdsensing state of the art
# --------------------------------------------------------------------------

def oort(
    cands: list[Cand],
    ctx: Ctx,
    rng: random.Random,
    explore: float = 0.2,
    alpha: float = 2.0,
    trace: SelectionTrace | None = None,
) -> list[Cand]:
    """Oort-style utility-driven selection with pacing and exploration.

    Statistical utility follows ``|B_i| * sqrt(mean squared training loss)``.
    The pacer sets the preferred round duration to the latency that admits
    ``max_selected`` sources; slower sources receive the ``(T/t_i)^alpha``
    straggler penalty. A fraction ``explore`` of the slots is filled by random
    exploration, as in the original design.
    """
    feasible_lat = sorted(c.latency for c in cands if c.latency <= ctx.deadline)
    if feasible_lat:
        pace_idx = min(len(feasible_lat) - 1, max(0, ctx.max_selected - 1))
        t_pref = max(feasible_lat[pace_idx], EPS)
    else:
        t_pref = ctx.deadline

    def util(c: Cand) -> float:
        u = c.samples * math.sqrt(max(c.loss_rms, 0.0) ** 2 + EPS)
        if c.latency > t_pref:
            u *= (t_pref / max(c.latency, EPS)) ** alpha
        return u

    scored = sorted(cands, key=util, reverse=True)
    if trace is not None:
        trace.evaluations += len(cands)
    n_explore = int(round(explore * ctx.max_selected))
    selected: list[Cand] = []
    explore_pool = list(cands)
    rng.shuffle(explore_pool)
    exploit_iter = iter(scored)
    explore_iter = iter(explore_pool)
    chosen: set[int] = set()
    while len(selected) < ctx.max_selected:
        want_explore = len(selected) >= ctx.max_selected - n_explore
        source = explore_iter if want_explore else exploit_iter
        c = next(source, None)
        if c is None:
            if want_explore:
                source = exploit_iter
                c = next(source, None)
            if c is None:
                break
        if c.idx in chosen:
            continue
        if not feasible(selected, c, ctx):
            continue
        selected.append(c)
        chosen.add(c.idx)
    return selected


def fedcs(cands: list[Cand], ctx: Ctx, trace: SelectionTrace | None = None) -> list[Cand]:
    """FedCS-style resource-aware selection maximizing the number of sources."""
    order = sorted(cands, key=lambda c: (c.latency, c.cost + c.privacy))
    if trace is not None:
        trace.evaluations += len(cands)
    selected: list[Cand] = []
    for c in order:
        if len(selected) >= ctx.max_selected:
            break
        if feasible(selected, c, ctx):
            selected.append(c)
    return selected


def hfel(
    cands: list[Cand],
    ctx: Ctx,
    groups: int = 4,
    theta: float = 1.0,
    trace: SelectionTrace | None = None,
) -> list[Cand]:
    """Two-level hierarchical incentive allocation (Lim et al. style).

    The upper-level leader splits the payment and privacy budgets across edge
    clusters in proportion to cluster value mass raised to ``theta``; each
    cluster head then plays its best response by admitting members in
    decreasing value-per-price order inside its own share.
    """
    clusters: dict[int, list[Cand]] = {g: [] for g in range(groups)}
    for c in cands:
        clusters[c.idx % groups].append(c)
    mass = {
        g: sum(max(private_value(c, ctx), 0.0) for c in members) ** theta
        for g, members in clusters.items()
    }
    total_mass = sum(mass.values()) or 1.0
    selected: list[Cand] = []
    for g, members in clusters.items():
        share = mass[g] / total_mass
        sub_ctx = Ctx(
            privacy_bound=ctx.privacy_bound * share,
            budget=ctx.budget * share,
            deadline=ctx.deadline,
            max_selected=max(1, int(round(ctx.max_selected * share))),
            weight_privacy=ctx.weight_privacy,
            weight_cost=ctx.weight_cost,
            weight_latency=ctx.weight_latency,
        )
        ranked = sorted(
            members,
            key=lambda c: max(private_value(c, ctx), 0.0) / max(c.cost, EPS),
            reverse=True,
        )
        if trace is not None:
            trace.evaluations += len(members)
        local: list[Cand] = []
        for c in ranked:
            if len(local) >= sub_ctx.max_selected:
                break
            if private_value(c, ctx) <= 0.0:
                continue
            if not feasible(local, c, sub_ctx):
                continue
            if not feasible(selected + local, c, ctx):
                continue
            local.append(c)
        selected.extend(local)
    return selected


def msensing(cands: list[Cand], ctx: Ctx, trace: SelectionTrace | None = None) -> list[Cand]:
    """Budget-feasible reverse auction with the proportional share rule.

    Sources are ordered by marginal value per declared price and admitted while
    the price respects the proportional-share threshold
    ``c_i <= B * v_i / sum_{j<=i} v_j``, which is the standard truthful greedy
    of Singer (2010) used by MSensing (Yang et al., 2012).
    """
    ranked = sorted(cands, key=lambda c: max(private_value(c, ctx), 0.0) / max(c.cost, EPS), reverse=True)
    if trace is not None:
        trace.evaluations += len(cands)
    selected: list[Cand] = []
    value_sum = 0.0
    for c in ranked:
        v = max(private_value(c, ctx), 0.0)
        if v <= 0.0:
            continue
        if len(selected) >= ctx.max_selected:
            break
        if not feasible(selected, c, ctx):
            continue
        threshold = ctx.budget * v / max(value_sum + v, EPS)
        if c.cost > threshold:
            continue
        selected.append(c)
        value_sum += v
    return selected


def random_feasible(cands: list[Cand], ctx: Ctx, rng: random.Random) -> list[Cand]:
    pool = list(cands)
    rng.shuffle(pool)
    selected: list[Cand] = []
    for c in pool:
        if len(selected) >= ctx.max_selected:
            break
        if feasible(selected, c, ctx):
            selected.append(c)
    return selected
