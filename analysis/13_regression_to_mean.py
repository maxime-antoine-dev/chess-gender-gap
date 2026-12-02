"""Step 13 - is "equal rating" equal strength? Regression to the group mean.

A rating is a noisy measure of strength. When two groups have different rating
distributions, the best estimate of a player's strength given her rating is
pulled toward her own group's mean (Kelley 1947). At the same rating, a woman's
expected strength may then be lower than a man's, and Test 1 would show women
scoring below expectation against men even with no difference at the board.

Estimator. For a player active in the January list of year t,
    M = (R[t-h] + R[t+h]) / 2 - R[t].
A real trend (improvement or decline) moves R[t-h] and R[t+h] in opposite
directions and cancels to first order; noise in R[t] does not cancel, because
both neighbours regress toward the player's true strength. The difference in M
between women and men at the same rating and age estimates the differential
shrinkage in Elo points. Rating errors persist over time, so with h = 2 years
part of the error is shared with R[t] and M understates the shift; h = 1 and
h = 3 are reported as checks.

Windows end by January 2024, before the March 2024 rating reform, and start in
2008 (the Stafford period) or later.

Then each woman's rating in Test 1 is lowered by the estimated women-minus-men
shift for her age band (and by three times that, as a generous bound), and the
Test 1 model with both ages is re-run with E computed from adjusted ratings.

Outputs (results/tables):
  t29_rtm_female_shift.csv     female coefficient on M, overall and by age / rating band
  t30_rtm_adjusted_test1.csv   Test 1 woman-v-man coefficient before and after adjustment

Run:  uv run python analysis/13_regression_to_mean.py
"""

import importlib.util

import numpy as np
import pandas as pd
import statsmodels.api as sm

from chessgap import panel
from chessgap.paths import TABLES

spec = importlib.util.spec_from_file_location("t11", __file__.replace("13_regression_to_mean.py", "11_game_tests.py"))
t11 = importlib.util.module_from_spec(spec)
spec.loader.exec_module(t11)

RATING_EDGES = list(range(1000, 3001, 100))


def shift_frame(p, h, years):
    """One row per player active in January of t (t in years) with M defined."""
    wide = p.pivot_table(index="id", columns="year", values="rating", aggfunc="first")
    act = p[p.active & p.year.isin(years)][["id", "year", "sex", "rating", "age"]]
    rows = []
    for t in years:
        a = act[act.year == t].set_index("id")
        if t - h not in wide or t + h not in wide:
            continue
        before, after = wide[t - h].reindex(a.index), wide[t + h].reindex(a.index)
        a = a.assign(M=(before + after) / 2 - a.rating, R_before=before, R_after=after)
        rows.append(a[a.M.notna()].reset_index())
    out = pd.concat(rows, ignore_index=True)
    out["female"] = (out.sex == "F").astype(float)
    out["rating_band"] = pd.cut(out.rating, RATING_EDGES, right=False)
    out["age_band"] = t11.age_band(out.age)
    return out[out.rating_band.notna() & out.age_band.notna()]


def female_coef(d, label, extra=None):
    X = d[["female"]].copy()
    cell = d.rating_band.astype(str) + "|" + d.age_band.astype(str) + "|" + d.year.astype(str)
    if extra is not None:
        X = X.join(extra)
    # Cell fixed effects (rating band x age band x year) by demeaning.
    Xd = X - X.groupby(cell.values).transform("mean")
    yd = d.M - d.M.groupby(cell.values).transform("mean")
    m = sm.OLS(yd, Xd).fit(cov_type="cluster", cov_kwds={"groups": d["id"].values})
    rows = []
    for c in X.columns:
        rows.append({"model": label, "term": c, "coef_elo": m.params[c], "se": m.bse[c],
                     "ci_low": m.conf_int().loc[c, 0], "ci_high": m.conf_int().loc[c, 1],
                     "n_player_years": int(m.nobs), "n_women": int(d.loc[d.female == 1, "id"].nunique())})
    return rows


def adjust(p, delta_by_age, scale=1.0):
    """Lower each woman's rating by the estimated women-minus-men shift for her
    age band (men unchanged), recompute E and the residual. Only the differential
    matters for the woman-v-man comparison; absolute shifts also carry the
    curvature of age trajectories, which the age controls already absorb."""
    q = p.copy()
    d_own = q.age_band.astype(str).map(delta_by_age).astype(float).fillna(0) * scale
    d_opp = q.opp_age_band.astype(str).map(delta_by_age).astype(float).fillna(0) * scale
    q["shift"] = np.where(q.sex == "F", d_own, 0.0)
    q["opp_shift"] = np.where(q.opp_sex == "F", d_opp, 0.0)
    q["res_raw"] = q.res
    q["res"] = q.score - t11.expected_capped(q.rating + q["shift"], q.opp_rating + q["opp_shift"])
    return q


def main():
    p = panel.annual_panel(years=range(2005, 2025))
    p["sex"] = p.sex.astype(str)

    rows = []
    specs = {
        "h=2, t=2010-2018 (main)": (2, range(2010, 2019)),
        "h=1, t=2009-2019": (1, range(2009, 2020)),
        "h=3, t=2011-2017": (3, range(2011, 2018)),
        "h=1, t=2023 (Lichess era)": (1, [2023]),
        "h=2, t=2010-2013 (Stafford era)": (2, range(2010, 2014)),
    }
    frames = {}
    for label, (h, years) in specs.items():
        d = shift_frame(p, h, list(years))
        frames[label] = d
        rows += female_coef(d, label)
        print(label, f"{len(d):,} player-years", flush=True)
    main_d = frames["h=2, t=2010-2018 (main)"]
    for name, col in (("by age band", "age_band"), ("by rating band", "rating_band")):
        cats = main_d[col].cat.remove_unused_categories()
        inter = pd.get_dummies(cats, prefix="female", dtype=float).mul(main_d.female, axis=0)
        inter = inter.loc[:, inter.sum() >= 200]
        X = inter
        cell = main_d.rating_band.astype(str) + "|" + main_d.age_band.astype(str) + "|" + main_d.year.astype(str)
        Xd = X - X.groupby(cell.values).transform("mean")
        yd = main_d.M - main_d.M.groupby(cell.values).transform("mean")
        m = sm.OLS(yd, Xd).fit(cov_type="cluster", cov_kwds={"groups": main_d["id"].values})
        for c in X.columns:
            rows.append({"model": f"h=2 main, {name}", "term": c, "coef_elo": m.params[c], "se": m.bse[c],
                         "ci_low": m.conf_int().loc[c, 0], "ci_high": m.conf_int().loc[c, 1],
                         "n_player_years": int(X[c].sum()), "n_women": np.nan})
    shifts = pd.DataFrame(rows)
    shifts.to_csv(TABLES / "t29_rtm_female_shift.csv", index=False)
    print(shifts.round(2).to_string(index=False))

    # Adjusted Test 1: differential shift by age band from the main window.
    by_age = shifts[shifts.model == "h=2 main, by age band"]
    delta = {t.replace("female_", ""): c for t, c in zip(by_age.term, by_age.coef_elo)}
    rows, ps = t11.stafford()
    pl = t11.lichess_rows("classical")
    controls = ["year", "rating_band", "diff_band", "age_band", "opp_age_band"]
    out = []
    for name, p_games in (("Stafford 2008-2015", ps), ("Lichess classical 2023-2026", pl)):
        for label, scale in (("raw", None), ("adjusted (estimated shift)", 1.0),
                             ("adjusted (shift x 3, generous bound)", 3.0)):
            q = adjust(p_games, delta, scale or 0.0)
            if scale is None:
                q = q.assign(res=q.res_raw)
            r = [x for x in t11.fit(q, controls, label=label) if x["term"] == "FvM"][0]
            out.append({"sample": name, "residual": label, "FvM_coef": r["coef"], "ci_low": r["ci_low"],
                        "ci_high": r["ci_high"], "n_rows": r["n_rows"],
                        "mean_shift_women_in_FvM_elo": q.loc[q.FvM == 1, "shift"].mean()})
    out = pd.DataFrame(out)
    out.to_csv(TABLES / "t30_rtm_adjusted_test1.csv", index=False)
    print(out.round(4).to_string(index=False))


if __name__ == "__main__":
    main()
