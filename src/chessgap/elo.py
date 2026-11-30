"""Elo helpers.

The Elo model (Elo 1978) gives the expected score of player A against
player B as a logistic function of the rating difference:

    E_A = 1 / (1 + 10 ** (-(R_A - R_B) / 400))

FIDE applies the same relation through a lookup table and, from 1 October
2025, a 400-point cap on the difference for players rated below 2650
(FIDE Handbook B.02, section 8.3.1). The article uses the formula only to
translate a rating gap into an expected score, so the cap does not matter.
"""

from __future__ import annotations

import numpy as np


def expected_score(diff):
    """Expected score of the higher-rated side for a rating difference ``diff``."""
    return 1.0 / (1.0 + 10.0 ** (-np.asarray(diff, dtype=float) / 400.0))


def diff_for_score(p):
    """Rating difference that corresponds to an expected score ``p`` (0 < p < 1)."""
    p = np.asarray(p, dtype=float)
    return 400.0 * np.log10(p / (1.0 - p))
