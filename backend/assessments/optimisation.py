"""Minimise volatility under a profile-dependent fee allowance and simplify the result."""
import logging
from functools import lru_cache
from math import prod
from threading import Lock

import cvxpy as cp
import numpy as np

from .risk import RiskSnapshot

_lock = Lock()
logger = logging.getLogger(__name__)


def optimise(snapshot, groups, fee_priority=0.0):
    if not 0 <= fee_priority <= 1:
        raise ValueError("Fee priority must be between zero and one")
    with _lock:
        try:
            return _solve(snapshot, tuple(groups), fee_priority)
        except (cp.SolverError, np.linalg.LinAlgError) as exc:
            logger.exception("Portfolio calculation failed")
            raise ValueError("Could not verify portfolio") from exc


def _single_per_role(groups, cov, fees, threshold, fee_limit):
    """Choose the cheapest qualifying one-per-role mix, breaking ties by volatility."""
    sizes = [len(pairs) for _, pairs in groups]
    # Bound memory separately from the search limit. Split the largest axis
    # into batches, comparing the best fee/variance pair across all batches.
    if prod(sizes) > 10_000_000:
        return None
    offsets = np.cumsum([0] + sizes[:-1])
    axes = [np.arange(n) + offset for n, offset in zip(sizes, offsets)]
    targets = np.array([target for target, _ in groups])
    fractions = targets / 10000
    axis = int(np.argmax(sizes))
    stride = max(1, 200_000 // (prod(sizes) // sizes[axis]))
    best = None
    for start in range(0, sizes[axis], stride):
        batch = axes.copy()
        batch[axis] = axes[axis][start:start + stride]
        choices = np.ix_(*batch)
        variance = np.zeros(tuple(map(len, batch)))
        for i, row in enumerate(choices):
            variance += fractions[i] ** 2 * cov[row, row]
            for j in range(i):
                variance += 2 * fractions[i] * fractions[j] * cov[row, choices[j]]
        valid = variance <= threshold ** 2 + 1e-10
        if not valid.any():
            continue
        costs = sum(f * fees[row] for f, row in zip(fractions, choices)).round(10)
        valid &= costs <= fee_limit + 1e-10
        if not valid.any():
            continue
        fee = costs[valid].min()
        variance[~valid | (costs != fee)] = np.inf
        idx = np.unravel_index(variance.argmin(), variance.shape)
        pick = (fee, variance[idx], tuple(row[i] for row, i in zip(batch, idx)))
        if best is None or pick < best:
            best = pick
    if best is None:
        return None
    rounded = np.zeros(len(fees), dtype=int)
    rounded[list(best[2])] = targets
    return rounded


def _rounded(weights, groups, fees, fee_limit):
    """Use largest remainders unless they exceed the fee allowance."""
    amounts = np.maximum(weights, 0) * 10000
    result = np.floor(amounts).astype(int)
    cheap = result.copy()
    offset = 0
    for target, pairs in groups:
        end = offset + len(pairs)
        missing = target - result[offset:end].sum()
        if not 0 <= missing <= len(pairs):
            raise ValueError("Invalid rounded allocation")
        order = np.argsort(result[offset:end] - amounts[offset:end], kind="stable")
        result[offset + order[:missing]] += 1
        # A fractional remainder can go to a cheaper active fund in the same role.
        active = order[amounts[offset:end][order] > cheap[offset:end][order]]
        if missing and not len(active):
            raise ValueError("Cannot round an empty role")
        if missing:
            cheap[offset + active[np.argmin(fees[offset + active])]] += missing
        offset = end
    return result if result @ fees / 10000 <= fee_limit + 1e-10 else cheap


def _allocate(groups, cov, fees, observations, fee_priority):
    w = cp.Variable(len(fees), nonneg=True)
    upper = cp.Parameter(len(fees), nonneg=True, value=np.ones(len(fees)))
    constraints = [w <= upper]
    start = 0
    for target, pairs in groups:
        end = start + len(pairs)
        constraints.append(cp.sum(w[start:end]) == target / 10000)
        start = end

    root = np.linalg.cholesky(cov + np.eye(len(fees)) * 1e-10).T
    objective = cp.Minimize(cp.sum_squares(root @ w))

    def solve():
        problem = cp.Problem(objective, constraints)
        problem.solve(solver=cp.CLARABEL)
        if problem.status != cp.OPTIMAL:
            raise ValueError("Could not verify minimum variance")
        return problem

    problem = solve()
    # Both endpoints use the same eligible funds and exact role totals.
    cheapest = sum(target / 10000 * min(f for _, f in pairs) for target, pairs in groups)
    defensive_fee = max(cheapest, float(w.value @ fees))
    unrestricted_minimum = float(np.sqrt(w.value @ cov @ w.value))
    fee_limit = cheapest + (1 - fee_priority) * (defensive_fee - cheapest)
    if fee_priority > 0 and defensive_fee > cheapest + 1e-10:
        # Scale percentage fees to basis points for solver conditioning.
        constraints.append(100 * fees @ w <= 100 * fee_limit + 1e-9)
        problem = solve()
    minimum = float(np.sqrt(w.value @ cov @ w.value))
    # One approximate standard error of volatility as a simplification heuristic.
    allowance = minimum / np.sqrt(2 * (observations - 1))
    final = _rounded(w.value, groups, fees, fee_limit)
    x = final / 10000
    threshold = max(minimum + allowance, np.sqrt(x @ cov @ x))
    policy = {
        "feePriority": round(fee_priority, 8), "lowestFee": round(cheapest, 8),
        "minimumVarianceFee": round(defensive_fee, 8),
        "minimumBeforeFees": round(unrestricted_minimum, 6), "feeLimit": round(fee_limit, 10),
    }
    simple = _single_per_role(groups, cov, fees, threshold, fee_limit)
    if simple is not None:
        return simple, minimum, threshold, policy

    # Refit without small positions when a split is needed. This is a heuristic.
    group_id = np.repeat(np.arange(len(groups)), [len(pairs) for _, pairs in groups])
    for i in np.argsort(final):
        if not final[i] or np.count_nonzero(final[group_id == group_id[i]]) == 1:
            continue
        mask = (final > 0).astype(float)
        mask[i] = 0
        upper.value = mask
        problem.solve(solver=cp.CLARABEL)
        if problem.status == cp.OPTIMAL:
            candidate = _rounded(w.value, groups, fees, fee_limit)
            x = candidate / 10000
            if x @ cov @ x <= threshold ** 2 and x @ fees <= fee_limit + 1e-10:
                final = candidate
    return final, minimum, threshold, policy


def _comparisons(groups, final, cov, threshold, fees, fee_limit):
    reasons = {}
    selected_vol = np.sqrt(final @ cov @ final)
    offset = 0
    for _, pairs in groups:
        indices = range(offset, offset + len(pairs))
        for i in indices:
            if not final[i]:
                continue
            ticker, fee = pairs[i - offset]
            swaps = []
            for j in indices:
                if final[j]:
                    continue
                alt = final.copy()
                alt[j], alt[i] = final[i], 0
                other, cost = pairs[j - offset]
                swaps.append((np.sqrt(alt @ cov @ alt), cost, other))
            if not swaps:
                reasons[ticker] = ("All eligible funds for this role are included.",
                                   "It was the only eligible choice for this role." if len(pairs) == 1 else "")
                continue
            vol, cost, other = min(swaps)
            reason = (f"We compared {len(pairs)} funds for this role. Replacing {ticker} with {other} "
                      f"at the same weight would give {vol:.3f}% estimated portfolio volatility. ")
            if final @ fees + final[i] * (cost - fee) > fee_limit + 1e-10:
                reason += "This alternative exceeds the profile’s fee allowance."
            elif vol > threshold + 1e-10:
                reason += "Even this lowest-volatility alternative would move the mix outside our simplification range."
            else:
                reason += f"Annual fees are {fee:g}% for {ticker} and {cost:g}% for {other}."
            # Compare at a fixed weight, keeping the rest of the portfolio unchanged.
            within_fee = [(v, f) for v, f, _ in swaps
                          if final @ fees + final[i] * (f - fee) <= fee_limit + 1e-10]
            viable = [(v, f) for v, f in within_fee if v <= threshold + 1e-10]
            summary = ""
            if not within_fee:
                summary = "Other choices would exceed the portfolio’s fee allowance."
            elif not viable:
                summary = "No alternative at this weight met both the fee and risk criteria."
            elif fee < min(f for _, f in viable):
                summary = "It had the lowest fee among options that kept portfolio risk in range."
            elif selected_vol < vol:
                summary = "It gave the lowest estimated portfolio volatility at this weight."
            elif fee == min(f for _, f in viable):
                summary = "It tied for the lowest fee among options that kept portfolio risk in range."
            else:
                summary = "It fits the portfolio’s fee and risk criteria at this weight."
            reasons[ticker] = (reason, summary)
        offset += len(pairs)
    return reasons


def _split_effects(groups, weights, adjusted, raw):
    """Compare each split with the best single replacement, holding other roles fixed."""
    effects = []
    start = 0
    for budget, pairs in groups:
        end = start + len(pairs)
        held = [ticker for (ticker, _), w in zip(pairs, weights[start:end]) if w]
        if len(held) > 1:
            alternatives = np.tile(weights, (len(pairs), 1))
            alternatives[:, start:end] = np.eye(len(pairs)) * (budget / 10000)
            effect = {"tickers": held}
            for name, matrix in (("adjusted", adjusted), ("raw", raw)):
                variances = np.sum((alternatives @ matrix) * alternatives, axis=1)
                best = int(variances.argmin())
                gain = np.sqrt(variances[best]) - np.sqrt(weights @ matrix @ weights)
                effect[name] = {"single": pairs[best][0], "reductionPP": round(float(gain), 6)}
            effects.append(effect)
        start = end
    return effects


@lru_cache(maxsize=64)
def _solve(snapshot: RiskSnapshot, groups, fee_priority):
    tickers, fees = zip(*(pair for _, pairs in groups for pair in pairs))
    lookup = {symbol: i for i, symbol in enumerate(snapshot.tickers)}
    indices = [lookup[t] for t in tickers]
    raw = snapshot.covariance[np.ix_(indices, indices)] * 10000
    cov = (1 - snapshot.shrinkage) * raw + snapshot.shrinkage * np.diag(raw.diagonal())
    fees = np.asarray(fees)
    rounded, minimum, threshold, policy = _allocate(groups, cov, fees, snapshot.observations, fee_priority)
    final = rounded / 10000
    vol = float(np.sqrt(final @ cov @ final))
    if vol > threshold + 1e-9 or final @ fees > policy["feeLimit"] + 1e-9 or np.any(rounded < 0):
        raise ValueError("Portfolio failed final checks")
    # Return is descriptive only. No historical means enter fund selection.
    historical = float(final @ snapshot.annual_means[indices] * 100)
    return {t: int(w) for t, w in zip(tickers, rounded) if w}, {
        "objective": "diversified", "return": round(historical, 6),
        "weightedVolatility": round(float(final @ np.sqrt(cov.diagonal())), 6),
        "minimum": round(minimum, 6), "allowance": round(float(threshold - minimum), 6),
        "volatility": round(vol, 6), "fee": round(float(final @ fees), 8),
        "shrinkage": round(snapshot.shrinkage, 6), "start": snapshot.start, "end": snapshot.end,
        "observations": snapshot.observations, "source": snapshot.source, "candidates": len(tickers),
        "selectionPolicy": policy,
        "splitEffects": _split_effects(groups, final, cov, raw),
        "comparisons": _comparisons(groups, final, cov, threshold, fees, policy["feeLimit"]),
    }
