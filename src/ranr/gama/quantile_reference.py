"""Independent two-regime queue reference. Experimental; no production hooks.

A tagged arrival waits zero if a foreground job is absent and `gap` otherwise.
The foreground job starts before the tagged arrival on a single FIFO server.
This tractable law screens tail estimators; it does not diagnose a native probe.
"""
import math
from fractions import Fraction
import numpy as np
from scipy.stats import binom


def weighted_inverse_cdf(values, weights, probability=.95):
    """Invert the combined weighted CDF, never average component quantiles."""
    values = np.asarray(values, dtype=float)
    weights = np.asarray(weights, dtype=float)
    if (values.ndim != 1 or values.shape != weights.shape or not len(values)
            or not np.isfinite(values).all() or not np.isfinite(weights).all()
            or (weights < 0).any() or not 0 < probability <= 1):
        raise ValueError('Invalid weighted distribution')
    selected = weights > 0
    values, weights = values[selected], weights[selected]
    exact_weights = [Fraction(float(w)) for w in weights]
    total = sum(exact_weights, Fraction(0))
    if total <= 0:
        raise ValueError('Zero probability mass')
    order = np.argsort(values, kind='stable')
    values = values[order]
    # Exact arithmetic over supplied binary weights; no tolerance changes the CDF boundary.
    if probability == 1:
        return float(values[-1])
    cumulative = Fraction(0)
    threshold = Fraction(float(probability))*total
    for i, index in enumerate(order):
        cumulative += exact_weights[index]
        if cumulative >= threshold:
            return float(values[i])
    return float(values[-1])


def two_point_estimates(zero_count, size, gap=120., probability=.95):
    """Sufficient-count reconstruction of the existing type-7 sample statistic."""
    if type(size) is not int or type(zero_count) is not int or not 0 <= zero_count <= size or size < 1:
        raise ValueError('Invalid sample counts')
    if not 0 < probability < 1 or not math.isfinite(gap) or gap <= 0:
        raise ValueError('Invalid quantile or gap')
    position = probability*(size-1)
    lo, hi = math.floor(position), math.ceil(position)
    left = 0. if lo < zero_count else gap
    right = 0. if hi < zero_count else gap
    return {'mean': gap*(size-zero_count)/size,
            'linear_quantile': left+(position-lo)*(right-left),
            'inverse_cdf_quantile': 0. if zero_count >= math.ceil(probability*size) else gap}


def exact_linear_quantile_law(size, zero_probability, gap=120., probability=.95):
    """IID binomial law of the finite-sample interpolated statistic, not a CI for RQMC."""
    if type(size) is not int or size < 1 or not 0 <= zero_probability <= 1:
        raise ValueError('Invalid IID two-regime law')
    two_point_estimates(0, size, gap, probability)
    position = probability*(size-1)
    lo, hi = math.floor(position), math.ceil(position)
    outcomes = [(gap, float(binom.cdf(lo, size, zero_probability))),
                (0., float(binom.sf(hi, size, zero_probability)))]
    if lo != hi:
        outcomes.append(((position-lo)*gap, float(binom.pmf(hi, size, zero_probability))))
    return {'outcomes': [{'quantile': q, 'probability': p} for q, p in outcomes],
            'expected_linear_quantile': math.fsum(q*p for q, p in outcomes),
            'probability_nonzero': 1-float(binom.sf(hi, size, zero_probability)),
            'population_inverse_cdf_quantile': 0. if zero_probability >= probability else gap,
            'sampling_design': 'independent identically distributed Bernoulli regimes only'}
