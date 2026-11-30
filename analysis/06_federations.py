"""Step 6 - does more participation shrink the gap? Country-level test (stat 7).

Howard (2014) reported that the gap stays roughly constant as the national
share of women rises. Here, for every federation with at least 50 active
women and 50 active men on the current list:

* female share among active players,
* observed top-10 gap (men minus women),
* top-10 gap expected from participation inside that federation
  (label permutation, 2,000 relabellings),
* residual = observed - expected.

If participation explained the gap, the residual would be centred on zero
and unrelated to the female share. Associations are measured with Spearman
rank correlations and with a weighted least-squares slope (weights = number
of active women).

Outputs: t11_federations.csv, t11b_federation_tests.csv, fig7_federations
Run:  uv run python analysis/06_federations.py
"""

import numpy as np
import pandas as pd
import statsmodels.api as sm
from scipy import stats

from chessgap import fide, participation as P, plots
from chessgap.paths import TABLES

MIN_EACH = 50
N_PERM = 2_000
LABEL = {"GEO", "CHN", "IND", "VIE", "RUS", "UKR", "USA", "GER", "FRA", "ESP", "IRI", "MGL", "KAZ", "AZE", "POL", "ENG", "NED", "UZB"}
SRC = "Source: FIDE standard rating lists; computations: github repository chess-gender-gap."

if __name__ == "__main__":
    cur = fide.load(fide.CURRENT)
    act = cur[cur.active]
    rows = []
    for fed, d in act.groupby("fed"):
        n_w, n_m = int((d.sex == "F").sum()), int((d.sex == "M").sum())
        if n_w < MIN_EACH or n_m < MIN_EACH:
            continue
        res = P.permutation_null(d.rating.to_numpy(float), (d.sex == "F").to_numpy(), k_max=10, n_perm=N_PERM, seed=7)
        s = res.summary(tops=(1, 10)).set_index("top")
        rows.append(
            {
                "fed": fed, "women": n_w, "men": n_m, "share_women": n_w / (n_w + n_m),
                "best_men": res.obs_m[0], "best_women": res.obs_w[0],
                "observed_top10_gap": s.loc[10, "observed_gap"], "expected_top10_gap": s.loc[10, "expected_gap"],
                "residual_top10_gap": s.loc[10, "residual_gap"], "p_value_top10": s.loc[10, "p_value"],
                "mean_gap": d[d.sex == "M"].rating.mean() - d[d.sex == "F"].rating.mean(),
            }
        )
    t = pd.DataFrame(rows).sort_values("share_women", ascending=False)
    t.to_csv(TABLES / "t11_federations.csv", index=False)
    print(t.round(3).head(25).to_string())

    tests = []
    for y in ("observed_top10_gap", "residual_top10_gap", "mean_gap"):
        rho, p = stats.spearmanr(t.share_women, t[y])
        wls = sm.WLS(t[y], sm.add_constant(100 * t.share_women), weights=t.women).fit()
        tests.append({"outcome": y, "federations": len(t), "spearman_rho": rho, "spearman_p": p,
                      "wls_slope_per_pct_point": wls.params.iloc[1], "wls_slope_p": wls.pvalues.iloc[1]})
    tests.append({"outcome": "residual_top10_gap (weighted mean)", "federations": len(t),
                  "spearman_rho": np.nan, "spearman_p": np.nan,
                  "wls_slope_per_pct_point": np.average(t.residual_top10_gap, weights=t.women), "wls_slope_p": np.nan})
    tests = pd.DataFrame(tests)
    tests.to_csv(TABLES / "t11b_federation_tests.csv", index=False)
    print(tests.round(4).to_string())

    fig, ax = plots.plt.subplots(figsize=(7, 4))
    size = 12 + 120 * np.sqrt(t.women / t.women.max())
    ax.scatter(100 * t.share_women, t.residual_top10_gap, s=size, color=plots.MEN, alpha=0.55, edgecolor="white", lw=1)
    ax.axhline(0, color=plots.EXPECTED, lw=1, ls=":")
    for _, r in t[t.fed.isin(LABEL)].iterrows():
        ax.annotate(r.fed, (100 * r.share_women, r.residual_top10_gap), xytext=(4, 2), textcoords="offset points",
                    fontsize=8, color=plots.TEXT)
    ax.set_xlabel("Women among active players in the federation (%)")
    ax.set_ylabel("Top-10 gap not explained by\nparticipation (Elo points)")
    ax.set_title(f"Residual top-10 gap by federation ({len(t)} federations, November 2026)")
    plots.source_note(ax, SRC)
    plots.save(fig, "fig7_federations")
