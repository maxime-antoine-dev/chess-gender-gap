"""Step 15 - the same woman against women and against men.

For every woman with at least K games against each sex, compare her average
result against men with her average result against women, then average that
difference over women (each woman counts once). Her own strength, rating and
style are held fixed by construction.

Result measure: each game's residual (result minus FIDE expected score), so the
opponent's rating is accounted for. Three versions:

  raw          the residual itself (Stafford's per-woman measure)
  age-adjusted the residual minus what the two players' ages, the rating
               difference, the rating level, colour and year predict, with
               those effects estimated on men-v-men games only
  same event   the age-adjusted difference within each tournament in which she
               met both men and women, averaged over her events (weights = the
               harmonic mean of her two game counts in the event)

The same is done for men who play both (their result against women minus
against men), and women are split by age and by the share of their games
played against women.

Outputs: results/tables/t35_within_woman.csv
Run:  uv run python analysis/15_within_woman.py
"""

import importlib.util

import numpy as np
import pandas as pd
import statsmodels.api as sm

from chessgap.paths import TABLES

spec = importlib.util.spec_from_file_location("t11", __file__.replace("15_within_woman.py", "11_game_tests.py"))
t11 = importlib.util.module_from_spec(spec)
spec.loader.exec_module(t11)

CONTROLS = ["age_band", "opp_age_band", "diff_band", "rating_band", "year"]


def age_adjust(p):
    """Residual net of age, rating-difference, rating-level, colour and year
    effects, estimated on men-v-men games."""
    p = p[p.age.notna() & p.opp_age.notna() & p.rating_band.notna() & p.diff_band.notna()].copy()
    X = pd.get_dummies(p[CONTROLS].astype(str), drop_first=True, dtype=float)
    X["white"] = p.white.astype(float)
    X = sm.add_constant(X)
    mm = (p.pairing == "MvM").values
    beta = np.linalg.lstsq(X.values[mm], p.res.values[mm], rcond=None)[0]
    p["adj"] = p.res.values - X.values @ beta
    return p


def summarise(diffs, label, sample, who, version, weights=None):
    diffs = diffs.dropna()
    if weights is not None:
        weights = weights.reindex(diffs.index)
    n = len(diffs)
    mean = diffs.mean()
    se = diffs.std(ddof=1) / np.sqrt(n) if n > 1 else np.nan
    return {"sample": sample, "players": who, "version": version, "group": label, "n_players": n,
            "mean_diff_points": 100 * mean, "ci_low": 100 * (mean - 1.96 * se), "ci_high": 100 * (mean + 1.96 * se),
            "share_negative": float((diffs < 0).mean())}


def per_player(d, col, k):
    """Each player's mean residual against the other sex minus against the same sex."""
    g = d.groupby(["pid", "opp_sex"])[col].agg(["mean", "size"]).unstack("opp_sex")
    g = g[(g[("size", "M")] >= k) & (g[("size", "F")] >= k)]
    own = d.groupby("pid").sex.first().reindex(g.index)
    other_minus_same = np.where(own == "F", g[("mean", "M")] - g[("mean", "F")], g[("mean", "F")] - g[("mean", "M")])
    out = pd.DataFrame({"diff": other_minus_same,
                        "n_v_women": g[("size", "F")], "n_v_men": g[("size", "M")]}, index=g.index)
    out["share_v_women"] = out.n_v_women / (out.n_v_women + out.n_v_men)
    out["mean_age"] = d.groupby("pid").age.mean().reindex(g.index)
    return out


def same_event(d, col):
    """Within-event difference (other sex minus same sex), averaged per player."""
    g = d.groupby(["pid", "event", "opp_sex"])[col].agg(["mean", "size"]).unstack("opp_sex")
    g = g.dropna(subset=[("size", "M"), ("size", "F")])
    own = d.groupby("pid").sex.first()
    s = own.reindex(g.index.get_level_values("pid")).values
    diff = np.where(s == "F", g[("mean", "M")] - g[("mean", "F")], g[("mean", "F")] - g[("mean", "M")])
    nm, nf = g[("size", "M")].values, g[("size", "F")].values
    w = 2 * nm * nf / (nm + nf)
    e = pd.DataFrame({"pid": g.index.get_level_values("pid"), "diff": diff, "w": w})
    per = e.groupby("pid").apply(lambda x: np.average(x["diff"], weights=x["w"]), include_groups=False)
    return per, e.groupby("pid").size()


def run(p, sample, k=5):
    rows = []
    p = age_adjust(p)
    for who in ("F", "M"):
        d = p[p.sex == who]
        label_who = "women" if who == "F" else "men"
        for col, version in (("res", "raw"), ("adj", "age-adjusted")):
            for kk in (k, 2 * k):
                pp = per_player(d, col, kk)
                rows.append(summarise(pp["diff"], f"all, at least {kk} games v each sex", sample, label_who, version))
        if who == "F":
            pp = per_player(d, "adj", k)
            for lab, mask in (("aged under 20", pp.mean_age < 20), ("aged 20 and over", pp.mean_age >= 20)):
                rows.append(summarise(pp.loc[mask, "diff"], lab, sample, label_who, "age-adjusted"))
            for lab, lo, hi in (("under 30% of games v women", 0, 0.3), ("30-70% v women", 0.3, 0.7),
                                ("over 70% v women", 0.7, 1.01)):
                mask = (pp.share_v_women >= lo) & (pp.share_v_women < hi)
                rows.append(summarise(pp.loc[mask, "diff"], lab, sample, label_who, "age-adjusted"))
        per, nev = same_event(d, "adj")
        rows.append(summarise(per, "same tournament, met both sexes there", sample, label_who, "age-adjusted"))
    return rows


def main():
    rows = []
    _, ps = t11.stafford()
    rows += run(ps, "Stafford 2008-2015")
    pl = t11.lichess_rows("classical")
    rows += run(pl, "Lichess classical 2023-2026")
    out = pd.DataFrame(rows)
    out.to_csv(TABLES / "t35_within_woman.csv", index=False)
    print(out.round(2).to_string(index=False))


if __name__ == "__main__":
    main()
