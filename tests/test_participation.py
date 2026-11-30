import itertools

import numpy as np
import pytest

from chessgap import participation as P


def test_normal_expected_matches_published_values():
    # Harter (1961) tables: E[max of 10] = 1.53875, E[max of 1000] = 3.24144
    assert P.normal_expected(10, 1)[0] == pytest.approx(1.53875, abs=1e-4)
    assert P.normal_expected(1000, 1)[0] == pytest.approx(3.24144, abs=1e-3)


def test_normal_expected_is_symmetric():
    e = P.normal_expected(10, np.arange(1, 11))
    assert np.allclose(e, -e[::-1], atol=1e-6)


def test_bilalic_k1_is_the_log_linear_law():
    n, mu, sigma = 7013, 1461.0, 342.0
    expected = mu + sigma * (P.C1 + P.C2 * np.log(n))
    assert P.bilalic_expected(n, 1, mu, sigma) == pytest.approx(expected)


def test_bilalic_reproduces_the_german_example_order_of_magnitude():
    # Bilalic et al. (2009): 113,386 men, 7,013 women, mean 1461, s.d. 342.
    # They report an expected gap of ~270 points for the best pair and
    # ~440 for the 100th pair.
    g = P.parametric_gaps(113_386, 7_013, 1461.0, 342.0, k_max=100)
    assert g.bilalic_gap.iloc[0] == pytest.approx(270, abs=15)
    assert g.bilalic_gap.iloc[99] == pytest.approx(440, abs=20)
    assert g.bilalic_gap.mean() == pytest.approx(341, abs=15)


def test_permutation_matches_exact_enumeration():
    # 6 players, 2 women: enumerate all 15 labellings for E[best woman].
    r = np.array([2700, 2600, 2500, 2400, 2300, 2200], dtype=float)
    exact = np.mean([max(r[list(c)]) for c in itertools.combinations(range(6), 2)])
    res = P.permutation_null(r, np.array([1, 1, 0, 0, 0, 0], bool), k_max=1, n_perm=40_000, seed=1)
    assert res.null_w[:, 0].mean() == pytest.approx(exact, abs=5)


def test_random_subsets_are_fully_explained_on_average():
    # When women are a random subset, participation explains the whole gap
    # up to sampling noise: the share averages ~1 and p-values are not small.
    rng = np.random.default_rng(0)
    r = rng.normal(1800, 250, 60_000).round()
    shares, pvals = [], []
    for s in range(8):
        female = np.zeros(len(r), bool)
        female[rng.choice(len(r), 4_000, replace=False)] = True
        summ = P.permutation_null(r, female, k_max=100, n_perm=200, seed=s).summary()
        top100 = summ.set_index("top").loc[100]
        shares.append(top100.share_explained)
        pvals.append(top100.p_value)
    assert np.mean(shares) == pytest.approx(1.0, abs=0.08)
    assert min(pvals) > 0.01


def test_big_stratum_path_equals_small_stratum_path_in_distribution():
    # A stratum above the 600-player threshold uses partial permutations.
    rng = np.random.default_rng(3)
    r = rng.normal(2000, 200, 5_000)
    female = np.zeros(len(r), bool)
    female[:300] = True
    res = P.permutation_null(r, female, k_max=10, n_perm=2_000, seed=4)
    # Compare with a brute-force full-permutation estimate.
    rs = np.sort(r)[::-1]
    tops = []
    for _ in range(2_000):
        lab = rng.permutation(len(r)) < 300
        tops.append(rs[lab][:10].mean())
    assert res.null_w[:, :10].mean() == pytest.approx(np.mean(tops), abs=3)


def test_stratification_holds_counts_within_strata():
    # Women all sit in the low stratum: under stratified relabelling they can
    # never take a high-stratum rating, so the expected gap equals the observed.
    r = np.concatenate([np.full(500, 2500.0), np.full(500, 1500.0)])
    strata = np.repeat([0, 1], 500)
    female = np.zeros(1000, bool)
    female[500:600] = True
    res = P.permutation_null(r, female, strata=strata, k_max=10, n_perm=200, seed=5)
    assert res.summary(tops=(10,)).share_explained.iloc[0] == pytest.approx(1.0)


def test_exact_normal_matches_simulation_at_bilalic_sample_size():
    # 100th best of 7,013 standard normals: the case where the published
    # approximation is worst (it gives 1.769; simulation and exact give ~2.192).
    rng = np.random.default_rng(11)
    n, reps = 7_013, 3_000
    tops = np.array([np.partition(rng.standard_normal(n), n - 100)[n - 100] for _ in range(reps)])
    assert P.normal_expected(n, 100)[0] == pytest.approx(tops.mean(), abs=0.005)
    assert P.bilalic_expected(n, 100, 0.0, 1.0) < tops.mean() - 0.3
