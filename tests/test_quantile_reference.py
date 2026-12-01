from collections import defaultdict
import itertools
import math
import numpy as np
import pytest
from ranr.gama.quantile_reference import (
    weighted_inverse_cdf, two_point_estimates, exact_linear_quantile_law)


@pytest.mark.parametrize('size', [1, 3, 6])
@pytest.mark.parametrize('p', [.3, .95])
def test_exact_law_against_complete_enumeration(size, p):
    mass = defaultdict(float)
    for sample in itertools.product([0., 120.], repeat=size):
        k = sample.count(0.)
        weight = p**k*(1-p)**(size-k)
        mass[float(np.quantile(sample, .95, method='linear'))] += weight
    law = exact_linear_quantile_law(size, p)
    assert math.fsum(x['probability'] for x in law['outcomes']) == pytest.approx(1.)
    for outcome in law['outcomes']:
        # Multiple atoms may coincide at degenerate endpoints; compare the mean as well.
        assert outcome['probability'] == pytest.approx(mass[outcome['quantile']])
    assert law['expected_linear_quantile'] == pytest.approx(math.fsum(k*v for k, v in mass.items()))


@pytest.mark.parametrize('size', [1, 7, 20, 256])
def test_count_reconstruction_against_independent_numpy_sort(size):
    for k in range(size+1):
        values = np.r_[np.zeros(k), np.full(size-k, 120.)]
        result = two_point_estimates(k, size)
        assert result['linear_quantile'] == pytest.approx(np.quantile(values, .95, method='linear'))
        assert result['inverse_cdf_quantile'] == np.quantile(values, .95, method='inverted_cdf')
        assert result['mean'] == pytest.approx(values.mean())


def test_weighted_cdf_at_boundary_and_rare_regime():
    assert weighted_inverse_cdf([0, 120], [.95, .05]) == 0
    assert weighted_inverse_cdf([0, 120], [.949, .051]) == 120
    assert weighted_inverse_cdf([120, 0], [.049, .951]) == 0
    # Averaging the component quantiles would give 6, which is not this law's P95.
    assert weighted_inverse_cdf([0, 120], [95, 5]) != .95*0+.05*120
    assert weighted_inverse_cdf([-999, 0, 120], [0, 95, 5], 1) == 120


@pytest.mark.parametrize('weights', [[-1, 2], [0, 0], [float('nan'), 1]])
def test_invalid_probability_mass_is_rejected(weights):
    with pytest.raises(ValueError):
        weighted_inverse_cdf([0, 120], weights)
