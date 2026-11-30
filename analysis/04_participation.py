"""Step 4 - the participation model (Bilalic et al. 2009) on FIDE data.

For the current list (active players) the expected top-100 gap is computed
three ways: Bilalic et al.'s closed-form approximation, exact normal order
statistics, and the non-parametric label permutation (10,000 relabellings).
The permutation is then repeated on robustness variants and on every January
list since 2001 (2,000 relabellings each).

Outputs (results/tables):
  t06_participation_by_rank.csv   observed and expected k-th gaps, k = 1..100
  t07_participation_summary.csv   share explained for top 1 / 10 / 100, by method
  t08_participation_robustness.csv
  t09_participation_over_time.csv
Figures: fig4_expected_vs_observed, fig5_share_explained_time

Run:  uv run python analysis/04_participation.py
"""

import numpy as np
import pandas as pd

from chessgap import fide, participation as P, plots
from chessgap.paths import TABLES

N_PERM = 10_000
N_PERM_SECONDARY = 2_000
SRC = "Source: FIDE standard rating lists; computations: github repository chess-gender-gap."


def run(df: pd.DataFrame, n_perm: int, seed: int = 20261130, strata=None) -> P.PermutationResult:
    return P.permutation_null(df.rating.to_numpy(float), (df.sex == "F").to_numpy(), strata=strata,
                              k_max=100, n_perm=n_perm, seed=seed)


def parametric_summary(df: pd.DataFrame, res: P.PermutationResult) -> pd.DataFrame:
    r = df.rating.astype(float)
    g = P.parametric_gaps(res.n_m, res.n_w, r.mean(), r.std(), k_max=res.k_max)
    rows = []
    for method in ("bilalic", "normal"):
        for t in (1, 10, 100):
            obs = res.obs_gap[:t].mean()
            exp = g[f"{method}_gap"].iloc[:t].mean()
            rows.append({"method": method, "top": t, "observed_gap": obs, "expected_gap": exp,
                         "share_explained": exp / obs, "residual_gap": obs - exp})
    return pd.DataFrame(rows), g


def fig_expected_vs_observed(by_rank: pd.DataFrame) -> None:
    fig, ax = plots.plt.subplots(figsize=(7, 3.8))
    k = by_rank.k
    ax.fill_between(k, by_rank.null_gap_q025, by_rank.null_gap_q975, color=plots.EXPECTED, alpha=0.18, lw=0)
    ax.plot(k, by_rank.exp_gap, color=plots.EXPECTED, lw=2)
    ax.plot(k, by_rank.bilalic_gap, color=plots.THIRD, lw=1.5, ls="--")
    ax.plot(k, by_rank.obs_gap, color=plots.MEN, lw=0, marker="o", ms=3.5)
    ax.annotate("observed", (k.iloc[-1], by_rank.obs_gap.iloc[-1]), xytext=(4, 0), textcoords="offset points",
                fontsize=9, va="center", color=plots.TEXT)
    ax.annotate("expected (permutation)\nwith 95% band", (k.iloc[-1], by_rank.exp_gap.iloc[-1]), xytext=(4, -10),
                textcoords="offset points", fontsize=9, va="center", color=plots.TEXT)
    ax.annotate("expected (normal approx.,\nBilalic et al. 2009)", (k.iloc[-1], by_rank.bilalic_gap.iloc[-1]),
                xytext=(4, 8), textcoords="offset points", fontsize=9, va="center", color=plots.TEXT)
    ax.set_xlim(0, 135)
    ax.set_xlabel("Rank k (k-th best man vs k-th best woman)")
    ax.set_ylabel("Rating gap (Elo points)")
    ax.set_title("Observed and expected gaps for the top 100 pairs, November 2026")
    plots.source_note(ax, SRC)
    plots.save(fig, "fig4_expected_vs_observed")


def fig_share_time(ot: pd.DataFrame) -> None:
    fig, axes = plots.plt.subplots(1, 2, figsize=(8.5, 3.6), sharey=True)
    for ax, pool in zip(axes, ("all active", "active, rated 2000+")):
        for top, color, label in ((10, plots.MEN, "top 10"), (100, plots.WOMEN, "top 100")):
            d = ot[(ot.top == top) & (ot.pool == pool)]
            ax.plot(d.year, 100 * d.share_explained, color=color, marker="o", ms=3)
            ax.annotate(label, (d.year.iloc[-1], 100 * d.share_explained.iloc[-1]), xytext=(4, 0),
                        textcoords="offset points", va="center", fontsize=9, color=plots.TEXT)
        ax.axhline(100, color=plots.EXPECTED, lw=0.8, ls=":")
        ax.set_ylim(0, 110)
        ax.set_xlim(ot.year.min() - 0.5, ot.year.max() + 4)
        ax.set_title(pool.capitalize(), fontsize=10)
    axes[0].set_ylabel("Share of the gap explained (%)")
    fig.suptitle("Share of the top-end gap expected from participation alone", x=0.01, ha="left",
                 fontweight="bold", fontsize=11)
    plots.source_note(axes[0], SRC)
    plots.save(fig, "fig5_share_explained_time")


if __name__ == "__main__":
    cur = fide.load(fide.CURRENT)
    act = cur[cur.active]

    # --- main estimate -----------------------------------------------------
    res = run(act, N_PERM)
    par, g = parametric_summary(act, res)
    by_rank = res.by_rank().merge(g[["k", "bilalic_gap", "normal_gap"]], on="k")
    by_rank.to_csv(TABLES / "t06_participation_by_rank.csv", index=False)
    perm = res.summary().assign(method="permutation")
    summary = pd.concat([perm, par], ignore_index=True)
    summary.insert(0, "n_women", res.n_w)
    summary.insert(1, "n_men", res.n_m)
    summary.to_csv(TABLES / "t07_participation_summary.csv", index=False)
    print(summary.round(3).to_string())
    fig_expected_vs_observed(by_rank)

    # --- robustness ----------------------------------------------------------
    age = fide.CURRENT.year - cur.born.astype(float)
    variants = {
        "active (main)": act,
        "all listed players (incl. inactive)": cur,
        "active, rated 2000+": act[act.rating >= 2000],
        "active, adults (20+)": act[age.loc[act.index] >= 20],
        "active, juniors (under 20)": act[age.loc[act.index] < 20],
    }
    rob = []
    for name, d in variants.items():
        s = run(d, N_PERM_SECONDARY).summary()
        s.insert(0, "variant", name)
        s.insert(1, "n_women", int((d.sex == "F").sum()))
        s.insert(2, "n_men", int((d.sex == "M").sum()))
        rob.append(s)
        print(name, s[["top", "observed_gap", "expected_gap", "share_explained"]].round(3).to_string(index=False))
    pd.concat(rob, ignore_index=True).to_csv(TABLES / "t08_participation_robustness.csv", index=False)

    # --- over time ---------------------------------------------------------------
    # Two pools: every active player, and active players rated 2000+. The second
    # holds the pool definition constant: 2000 was the rating floor in 2001-2002,
    # while the floor fell to 1000 by 2013 and rose to 1400 in 2025.
    ot = []
    for lid in fide.ANNUAL + [fide.CURRENT]:
        d = fide.load(lid)
        d = d[d.active]
        for pool, dd in (("all active", d), ("active, rated 2000+", d[d.rating >= 2000])):
            s = run(dd, N_PERM_SECONDARY).summary()
            s.insert(0, "list", lid.label)
            s.insert(1, "year", lid.year + (lid.month - 1) / 12)
            s.insert(2, "pool", pool)
            s.insert(3, "n_women", int((dd.sex == "F").sum()))
            s.insert(4, "n_men", int((dd.sex == "M").sum()))
            ot.append(s)
            print(lid.label, pool, s.set_index("top").share_explained.round(3).to_dict(), flush=True)
    ot = pd.concat(ot, ignore_index=True)
    ot.to_csv(TABLES / "t09_participation_over_time.csv", index=False)
    fig_share_time(ot)
