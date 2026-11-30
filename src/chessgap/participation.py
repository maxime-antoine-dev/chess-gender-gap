"""The participation model: how large a top-end gap should we expect if women
and men were drawn from one and the same rating distribution?

Three estimators of the expected rating of the k-th best player in a group of
size n are provided.

1. ``bilalic_expected`` - the closed-form approximation published by
   Bilalic, Smallbone, McLeod & Gobet (2009, appendix A), which assumes a normal
   distribution and a log-linear law for the expected maximum
   (E[max of m] ~ c1 + c2 ln m, c1 = 1.25, c2 = 0.287). Used to replicate the
   original method exactly.

2. ``normal_expected`` - the exact expectation of the k-th largest of n
   independent N(mu, sigma^2) draws, by numerical integration of the
   order-statistic density (David & Nagaraja 2003). Same assumption as (1)
   without the approximation.

3. ``permutation_null`` - a non-parametric version that drops the normality
   assumption. The observed ratings are kept, and the sex labels are randomly
   reassigned (n_women labels to n_women players, uniformly), many times. The
   mean top-k gap over reassignments is the gap expected from participation
   alone, and its spread gives a reference interval and a p-value for the
   observed gap. With ``strata`` the labels are reassigned only within strata
   (for example age band x activity band), which asks what gap would remain
   if women differed from men only in their numbers *within* each stratum.

The share of the gap explained follows Bilalic et al. (2009): the expected gap
averaged over the top-k pairs divided by the observed gap averaged over the
same pairs (their 341 / 353 points = 96%).
"""

from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np
import pandas as pd
from scipy import special, stats

# Constants of the log-linear approximation, Bilalic et al. (2009), appendix A.
C1, C2 = 1.25, 0.287


# ---------------------------------------------------------------------------
# Parametric estimators
# ---------------------------------------------------------------------------


def bilalic_expected(n: int, k, mu: float, sigma: float, c1: float = C1, c2: float = C2):
    """Expected k-th best of n normal draws, Bilalic et al. (2009) eq. A.6.

    E[X_(n,k)] ~ (mu + c1 sigma) + c2 sigma * n! / ((n-k)! n^k) * (ln n - H(k-1)),
    with H the harmonic number (H(0) = 0). Valid for large n and small k.
    """
    k = np.asarray(k, dtype=float)
    log_ratio = special.gammaln(n + 1) - special.gammaln(n - k + 1) - k * np.log(n)
    harmonic_km1 = special.digamma(k) + np.euler_gamma  # H(k-1)
    return mu + c1 * sigma + c2 * sigma * np.exp(log_ratio) * (np.log(n) - harmonic_km1)


_Z = np.linspace(-8.0, 9.0, 34001)
_LOG_F = special.log_ndtr(_Z)
_LOG_S = special.log_ndtr(-_Z)
_LOG_PDF = stats.norm.logpdf(_Z)


def normal_expected(n: int, k, mu: float = 0.0, sigma: float = 1.0) -> np.ndarray:
    """Exact E[k-th largest of n iid N(mu, sigma^2)] by numerical integration.

    The density of the k-th largest is
    n! / ((k-1)! (n-k)!) F(z)^(n-k) (1-F(z))^(k-1) f(z), evaluated in log space
    on a fine grid (step 5e-4 in z) so that n in the millions is not a problem.
    """
    ks = np.atleast_1d(np.asarray(k, dtype=float))
    out = np.empty(len(ks))
    for i, kk in enumerate(ks):
        if not 1 <= kk <= n:
            raise ValueError(f"k={kk} outside 1..{n}")
        logd = (n - kk) * _LOG_F + (kk - 1) * _LOG_S + _LOG_PDF
        w = np.exp(logd - logd.max())
        out[i] = np.sum(_Z * w) / np.sum(w)
    return mu + sigma * out


def parametric_gaps(n_m: int, n_w: int, mu: float, sigma: float, k_max: int = 100) -> pd.DataFrame:
    """Expected k-th best man minus k-th best woman, both parametric methods."""
    k = np.arange(1, k_max + 1)
    return pd.DataFrame(
        {
            "k": k,
            "bilalic_m": bilalic_expected(n_m, k, mu, sigma),
            "bilalic_w": bilalic_expected(n_w, k, mu, sigma),
            "normal_m": normal_expected(n_m, k, mu, sigma),
            "normal_w": normal_expected(n_w, k, mu, sigma),
        }
    ).assign(
        bilalic_gap=lambda d: d.bilalic_m - d.bilalic_w,
        normal_gap=lambda d: d.normal_m - d.normal_w,
    )


# ---------------------------------------------------------------------------
# Non-parametric estimator: label permutation
# ---------------------------------------------------------------------------


@dataclass
class PermutationResult:
    """Observed and null top-k ratings by sex.

    ``null_w`` / ``null_m`` hold, for every replication, the k-th best rating
    of the relabelled women / men (shape ``n_perm x k_max``).
    """

    k_max: int
    n_w: int
    n_m: int
    obs_w: np.ndarray
    obs_m: np.ndarray
    null_w: np.ndarray
    null_m: np.ndarray
    strata: int = 1
    meta: dict = field(default_factory=dict)

    @property
    def obs_gap(self) -> np.ndarray:
        return self.obs_m - self.obs_w

    @property
    def null_gap(self) -> np.ndarray:
        return self.null_m - self.null_w

    def by_rank(self) -> pd.DataFrame:
        g = self.null_gap
        return pd.DataFrame(
            {
                "k": np.arange(1, self.k_max + 1),
                "obs_m": self.obs_m,
                "obs_w": self.obs_w,
                "obs_gap": self.obs_gap,
                "exp_m": self.null_m.mean(0),
                "exp_w": self.null_w.mean(0),
                "exp_gap": g.mean(0),
                "null_gap_q025": np.quantile(g, 0.025, axis=0),
                "null_gap_q975": np.quantile(g, 0.975, axis=0),
            }
        )

    def summary(self, tops=(1, 10, 100)) -> pd.DataFrame:
        """Gap averaged over the top-t pairs, for each t in ``tops``."""
        rows = []
        for t in tops:
            if t > self.k_max:
                continue
            obs = float(self.obs_gap[:t].mean())
            null = self.null_gap[:, :t].mean(1)
            exp = float(null.mean())
            rows.append(
                {
                    "top": t,
                    "observed_gap": obs,
                    "expected_gap": exp,
                    "null_q025": float(np.quantile(null, 0.025)),
                    "null_q975": float(np.quantile(null, 0.975)),
                    # one-sided: how often participation alone gives a gap at least as large
                    "p_value": float((np.sum(null >= obs) + 1) / (len(null) + 1)),
                    "share_explained": exp / obs if obs != 0 else np.nan,
                    "residual_gap": obs - exp,
                }
            )
        return pd.DataFrame(rows)


def _top_k_rows(values: np.ndarray, mask: np.ndarray, k: int) -> np.ndarray:
    """For each row, the k largest of ``values`` where ``mask`` is True.

    ``values`` is sorted in descending order, so the first k True positions
    of each row are the answer; rows are guaranteed to have >= k True.
    """
    pos = np.cumsum(mask, axis=1)
    sel = mask & (pos <= k)
    rows, cols = np.nonzero(sel)
    out = values[cols].reshape(mask.shape[0], k)
    return out


def _stratum_draws(r: np.ndarray, n_f: int, k: int, reps: int, rng: np.random.Generator):
    """Top-k female and male ratings of one stratum under random relabelling.

    Only the first M positions of a random permutation are drawn, where M is
    large enough that both sexes almost surely have k members among the
    stratum's M best players. Any replication where that fails is completed
    to a full permutation, so the draw is exact, not approximate.
    """
    n = len(r)
    n_m = n - n_f
    kf, km = min(k, n_f), min(k, n_m)
    if n_f == 0 or n_m == 0:
        f = np.tile(r[:kf], (reps, 1)) if n_f else np.empty((reps, 0))
        m = np.tile(r[:km], (reps, 1)) if n_m else np.empty((reps, 0))
        return f, m
    minority = min(n_f, n_m)
    m_top = n if n <= 600 else min(n, int(np.ceil(6 * k * n / minority)) + 500)
    if m_top == n and n <= 600:
        labels = np.argsort(rng.random((reps, n)), axis=1) < n_f
    else:
        labels = np.empty((reps, m_top), dtype=bool)
        for b in range(reps):
            labels[b] = rng.choice(n, size=m_top, replace=False) < n_f
    ok = (labels.sum(1) >= kf) & ((~labels).sum(1) >= km)
    if not ok.all():
        full = np.empty((reps, n), dtype=bool)
        full[:, :m_top] = labels
        for b in np.flatnonzero(~ok):
            # complete the partial permutation with the labels not yet used
            used_f = labels[b].sum()
            rest = np.zeros(n - m_top, dtype=bool)
            rest[: n_f - used_f] = True
            full[b, m_top:] = rng.permutation(rest)
        for b in np.flatnonzero(ok):
            full[b, m_top:] = False  # never read: k already found in the first m_top
        labels, vals = full, r
    else:
        vals = r[:m_top]
    f = _top_k_rows(vals, labels, kf)
    m = _top_k_rows(vals, ~labels, km)
    return f, m


def _merge_top(a: np.ndarray, b: np.ndarray, k: int) -> np.ndarray:
    if a.shape[1] == 0:
        return b[:, :k]
    if b.shape[1] == 0:
        return a[:, :k]
    c = np.concatenate([a, b], axis=1)
    c = -np.sort(-c, axis=1)
    return c[:, :k]


def permutation_null(
    ratings,
    female,
    strata=None,
    k_max: int = 100,
    n_perm: int = 10_000,
    seed: int = 20261130,
    batch: int = 500,
) -> PermutationResult:
    """Null distribution of the top-k ratings by sex under random relabelling.

    Parameters
    ----------
    ratings, female : array-like of equal length
        Ratings and a boolean "is a woman" indicator.
    strata : array-like, optional
        Labels are permuted only within each stratum (the number of women in
        each stratum is held at its observed value).
    k_max : int
        Deepest rank compared (100 reproduces Bilalic et al. 2009). Reduced
        automatically when one sex has fewer than ``k_max`` players.
    n_perm : int
        Number of relabellings.
    seed : int
        Seed of the NumPy random generator; fixed so results are reproducible.
    """
    ratings = np.asarray(ratings, dtype=float)
    female = np.asarray(female, dtype=bool)
    if strata is None:
        strata = np.zeros(len(ratings), dtype=int)
    strata = pd.factorize(np.asarray(strata))[0]

    n_w = int(female.sum())
    n_m = int((~female).sum())
    k_max = int(min(k_max, n_w, n_m))
    obs_w = np.sort(ratings[female])[::-1][:k_max]
    obs_m = np.sort(ratings[~female])[::-1][:k_max]

    groups = []
    for s in np.unique(strata):
        idx = strata == s
        r = np.sort(ratings[idx])[::-1]
        groups.append((r, int(female[idx].sum())))

    rng = np.random.default_rng(seed)
    null_w = np.empty((n_perm, k_max))
    null_m = np.empty((n_perm, k_max))
    for start in range(0, n_perm, batch):
        reps = min(batch, n_perm - start)
        top_f = np.empty((reps, 0))
        top_m = np.empty((reps, 0))
        for r, n_f in groups:
            f, m = _stratum_draws(r, n_f, k_max, reps, rng)
            top_f = _merge_top(top_f, f, k_max)
            top_m = _merge_top(top_m, m, k_max)
        null_w[start : start + reps] = top_f
        null_m[start : start + reps] = top_m

    return PermutationResult(
        k_max=k_max,
        n_w=n_w,
        n_m=n_m,
        obs_w=obs_w,
        obs_m=obs_m,
        null_w=null_w,
        null_m=null_m,
        strata=len(groups),
        meta={"n_perm": n_perm, "seed": seed},
    )
