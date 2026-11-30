"""Step 5 - how much more of the gap do age, activity and country explain?

Stratified label permutation: the sex labels are reassigned only among
players of the same stratum, so the expected gap is the gap that would remain
if women differed from men *only* in how many of them there are in each
stratum. Adding strata one at a time decomposes the observed top-end gap into

    participation alone
  + composition (age, activity, federation)
  + residual (not explained by these factors)

Strata (current list, active players):
  age band       U12, 12-15, 16-19, 20-29, 30-49, 50+, unknown
  activity band  standard games rated in the 12 lists Dec 2025 - Nov 2026:
                 0, 1-9, 10-29, 30+
  federation     FIDE federation code

Caveat recorded in docs/methods.md: activity is partly a consequence of
strength (stronger players are invited to more events), so the activity step
is an upper bound on what practice volume explains.

Outputs: t10_decomposition.csv, fig6_decomposition
Run:  uv run python analysis/05_decomposition.py
"""

import numpy as np
import pandas as pd

from chessgap import fide, panel, participation as P, plots
from chessgap.paths import TABLES

N_PERM = 2_000
SRC = "Source: FIDE standard rating lists; computations: github repository chess-gender-gap."


def prepare() -> pd.DataFrame:
    cur = fide.load(fide.CURRENT)
    act = cur[cur.active].copy()
    act["age_band"] = panel.age_band(fide.CURRENT.year - act.born.astype(float)).astype(str).replace("nan", "unknown")
    games = panel.games_last_12_months()
    act = act.merge(games, on="id", how="left")
    act["games_12m"] = act["games_12m"].fillna(0)
    act["activity"] = pd.cut(act.games_12m, [-1, 0, 9, 29, np.inf], labels=["0", "1-9", "10-29", "30+"]).astype(str)
    return act


STEPS = [
    ("participation only", []),
    ("+ age", ["age_band"]),
    ("+ age x activity", ["age_band", "activity"]),
    ("+ age x activity x federation", ["age_band", "activity", "fed"]),
    ("federation only", ["fed"]),
]


def decompose(df: pd.DataFrame, pool: str) -> pd.DataFrame:
    rows = []
    for name, cols in STEPS:
        strata = None if not cols else df.groupby(cols, dropna=False, observed=True).ngroup().to_numpy()
        res = P.permutation_null(df.rating.to_numpy(float), (df.sex == "F").to_numpy(), strata=strata,
                                 k_max=100, n_perm=N_PERM, seed=20261130)
        s = res.summary()
        s.insert(0, "pool", pool)
        s.insert(1, "step", name)
        s.insert(2, "strata", res.strata)
        rows.append(s)
        print(pool, "|", name, "|", res.strata, "strata |",
              s.set_index("top")[["expected_gap", "share_explained"]].round(3).to_dict("index"), flush=True)
    return pd.concat(rows, ignore_index=True)


def fig_decomposition(t: pd.DataFrame) -> None:
    d = t[(t.pool == "all active") & (t.top == 10) & (t.step != "federation only")].reset_index(drop=True)
    observed = d.observed_gap.iloc[0]
    fig, ax = plots.plt.subplots(figsize=(8, 3.6))
    y = np.arange(len(d))[::-1]
    ax.barh(y, d.expected_gap, color=plots.MEN, height=0.55)
    ax.axvline(observed, color=plots.TEXT, lw=1.2)
    ax.annotate(f"observed\ngap {observed:.0f}", (observed, y.min() - 0.1), xytext=(-5, 0),
                textcoords="offset points", ha="right", va="center", fontsize=9, color=plots.TEXT)
    for yi, (_, r) in zip(y, d.iterrows()):
        ax.annotate(f"{r.expected_gap:.0f} pts ({100 * r.share_explained:.0f}%)", (r.expected_gap, yi),
                    xytext=(4, 0), textcoords="offset points", va="center", fontsize=9, color=plots.TEXT)
    ax.set_yticks(y, d.step)
    ax.set_xlim(0, observed * 1.15)
    ax.grid(axis="y", visible=False)
    ax.set_xlabel("Expected top-10 gap (Elo points)")
    ax.set_title("Expected top-10 gap when women are drawn like men within strata")
    plots.source_note(ax, SRC)
    plots.save(fig, "fig6_decomposition")


if __name__ == "__main__":
    act = prepare()
    print(act.groupby(["sex", "activity"], observed=True).size().unstack())
    t = pd.concat(
        [decompose(act, "all active"), decompose(act[act.rating >= 2000], "active, rated 2000+")],
        ignore_index=True,
    )
    t.to_csv(TABLES / "t10_decomposition.csv", index=False)
    fig_decomposition(t)
