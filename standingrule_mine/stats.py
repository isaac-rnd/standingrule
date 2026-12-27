"""Exact tail probabilities, in logarithms so that long logs do not overflow."""
from __future__ import annotations

from functools import lru_cache
from math import exp, lgamma, log


@lru_cache(maxsize=None)
def _log_factorial(n: int) -> float:
    return lgamma(n + 1)


def _log_choose(n: int, k: int) -> float:
    return _log_factorial(n) - _log_factorial(k) - _log_factorial(n - k)


def log_tail(total: int, hits: int, group: int, k: int) -> float:
    """log P(at least k hits in a group of this size), when `hits` of `total` cases are spread at random (hypergeometric)."""
    low, high = max(k, group - (total - hits)), min(group, hits)
    if low > high:
        return float("-inf")
    base = _log_choose(total, group)
    terms = []
    for i in range(low, high + 1):
        t = _log_choose(hits, i) + _log_choose(total - hits, group - i) - base
        terms.append(t)
        if t < terms[0] - 40:                 # what follows no longer changes the sum
            break
    top = max(terms)
    return min(0.0, top + log(sum(exp(t - top) for t in terms)))
