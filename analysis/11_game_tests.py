"""Step 11 - game-level tests: do women score and play as their rating predicts?

Data plan, Tests 1 and 3 (Test 2, the switchers, needs complete event histories
and is not possible with these sources).

A. Stafford's 5% sample (FIDE standard games, 2008-2015)
   A1  his headline from the full per-woman file (Fdiffs.csv): vsM - vsF
   A2  the same quantity recomputed from the 5% game file, as a pipeline check
   A3  score residual (result minus Elo expectation) by pairing, with and
       without both players' ages, and within player (player fixed effects)
B. Lichess broadcasts (over-the-board games with both FIDE IDs, 2023-2026)
   B1  the same residual models on classical games
   B2  pool test: do women who play mostly in women-only events score above
       expectation against men?
   B3  move quality (engine accuracy) by sex and opponent sex at equal rating,
       converted to Elo points

Residual: r = s - E, with E the FIDE expected score for the rating difference
capped at 400 points. Standard errors are clustered by player.

Outputs (results/tables):
  t22_stafford_headline.csv, t23_residual_models.csv, t24_pool_test.csv,
  t25_move_quality.csv, t26_game_samples.csv

Run:  uv run python analysis/11_game_tests.py
"""

import numpy as np
import pandas as pd
import statsmodels.api as sm

from chessgap import games
from chessgap.paths import PROCESSED, TABLES

AGE_EDGES = [0, 12, 16, 20, 30, 50, 65, 120]
AGE_LABELS = ["U12", "12-15", "16-19", "20-29", "30-49", "50-64", "65+"]
TERMS = ["FvM", "MvF", "FvF"]  # player sex v opponent sex; baseline MvM


def expected_capped(r, r_opp):
    d = np.clip(r_opp - r, -400, 400)
    return 1.0 / (1.0 + 10.0 ** (d / 400.0))


def age_band(age):
    return pd.cut(age, AGE_EDGES, right=False, labels=AGE_LABELS)


def player_rows(df, cols_w, cols_b, score_w):
    """Two sides of each game -> one row per player-game, from the player's view."""
    w = pd.DataFrame({k: df[v] for k, v in cols_w.items()})
    w["score"], w["white"] = score_w, 1
    b = pd.DataFrame({k: df[v] for k, v in cols_b.items()})
    b["score"], b["white"] = 1 - score_w, 0
    return pd.concat([w, b], ignore_index=True)


def add_terms(p):
    p["E"] = expected_capped(p.rating.astype(float), p.opp_rating.astype(float))
    p["res"] = p.score - p.E
    p["pairing"] = np.where(p.sex == "F", "F", "M") + "v" + np.where(p.opp_sex == "F", "F", "M")
    for t in TERMS:
        p[t] = (p.pairing == t).astype(float)
    p["age_band"] = age_band(p.age)
    p["opp_age_band"] = age_band(p.opp_age)
    p["age1"] = p.age.clip(6, 75).round()  # single-year age, for robustness
    p["opp_age1"] = p.opp_age.clip(6, 75).round()
    p["rating_band"] = pd.cut(p.rating, np.arange(1000, 3001, 100))
    p["diff_band"] = pd.cut(p.opp_rating - p.rating, [-2000, -400, -300, -200, -100, 0, 100, 200, 300, 400, 2000])
    return p


def within(df, cols, fes, iters=30, tol=1e-8):
    """Demean ``cols`` by one or more fixed effects (alternating projections)."""
    out = df[cols].astype(float).copy()
    for _ in range(iters):
        before = out.values.copy()
        for fe in fes:
            out = out - out.groupby(df[fe].values).transform("mean")
        if np.abs(out.values - before).max() < tol:
            break
    return out


def fit(p, controls, fes=(), cluster="pid", label="", terms=None):
    """OLS of the residual on pairing terms + dummy-coded controls, clustered SEs.

    With player fixed effects FvF is not identified (for a woman FvM + FvF = 1),
    so ``terms`` defaults to FvM and MvF: each player's result against the other
    sex minus her or his result against the same sex."""
    terms = terms or (["FvM", "MvF"] if "pid" in fes else TERMS)
    X = p[terms + ["white"]].astype(float)
    for c in controls:
        X = X.join(pd.get_dummies(p[c], prefix=c, drop_first=True, dtype=float))
    data = X.join(p[["res"]])
    keep = data.notna().all(axis=1) & p[cluster].notna()
    for fe in fes:
        keep &= p[fe].notna()
    data, pk = data[keep], p[keep]
    if fes:
        data = within(pk.assign(**{c: data[c] for c in data.columns}), list(data.columns), list(fes))
        data = data.loc[:, data.abs().sum() > 1e-9]
        Xm = data.drop(columns="res")
    else:
        Xm = sm.add_constant(data.drop(columns="res"))
    m = sm.OLS(data["res"], Xm).fit(cov_type="cluster", cov_kwds={"groups": pk[cluster].astype("int64").values})
    rows = []
    for t in terms:
        if t in m.params:
            rows.append({"model": label, "term": t, "coef": m.params[t], "se": m.bse[t],
                         "ci_low": m.conf_int().loc[t, 0], "ci_high": m.conf_int().loc[t, 1],
                         "n_rows": int(m.nobs), "n_players": pk[cluster].nunique(),
                         "n_term_rows": int(pk[t].sum())})
    return rows


def heterogeneity(p, prefix, controls):
    """FvM coefficient split by the woman's age and by her rating."""
    rows = []
    splits = {
        "woman's age": pd.cut(p.age, [0, 16, 20, 30, 120], right=False, labels=["U16", "16-19", "20-29", "30+"]),
        "woman's rating": pd.cut(p.rating, [0, 1800, 2000, 2200, 3000], right=False,
                                 labels=["<1800", "1800-1999", "2000-2199", "2200+"]),
    }
    for name, cat in splits.items():
        q = p.copy()
        terms = []
        for g in cat.cat.categories:
            col = f"FvM[{g}]"
            q[col] = q.FvM * (cat == g).astype(float)
            terms.append(col)
        rows += fit(q, controls, label=f"{prefix} by {name}", terms=terms + ["MvF", "FvF"])
    return rows


# ---------------------------------------------------------------------------
# A. Stafford
# ---------------------------------------------------------------------------

def stafford():
    raw = games.RAW_STAFFORD
    fd = pd.read_csv(raw / "Fdiffs.csv", index_col=0)
    both = fd.dropna(subset=["vsF", "vsM"])
    st = both.vsM - both.vsF
    head = [{"source": "Fdiffs.csv (all women, full data)", "women": len(both),
             "mean_vsM_minus_vsF": st.mean(), "ci_low": st.mean() - 1.96 * st.sem(),
             "ci_high": st.mean() + 1.96 * st.sem(), "paper": "0.013 (0.010, 0.017)"}]

    g = pd.read_parquet(PROCESSED / "stafford_games.parquet")
    g = g[g.WhiteScore.notna() & g.wElo.notna() & g.bElo.notna()]
    year = g.DayDate.dt.year
    p = player_rows(
        g,
        {"pid": "WhitePlayerID", "fide": "w_fide", "sex": "wGender", "opp_sex": "bGender",
         "rating": "wElo", "opp_rating": "bElo", "sampled": "sampled_white", "event": "EventID"},
        {"pid": "BlackPlayerID", "fide": "b_fide", "sex": "bGender", "opp_sex": "wGender",
         "rating": "bElo", "opp_rating": "wElo", "sampled": "sampled_black", "event": "EventID"},
        g.WhiteScore)
    p["age"] = pd.concat([year - g.wBirthYear, year - g.bBirthYear], ignore_index=True)
    p["opp_age"] = pd.concat([year - g.bBirthYear, year - g.wBirthYear], ignore_index=True)
    p["year"] = pd.concat([year, year], ignore_index=True)
    p = add_terms(p[p.sampled].copy())

    # A2: Stafford's own measure on the sample, using his fitted curve's residual
    # replaced by the Elo residual (his curve is not published as parameters).
    w = p[p.sex == "F"]
    per = w.groupby(["pid", "pairing"]).res.mean().unstack()
    per = per.dropna(subset=["FvF", "FvM"])
    d = per.FvM - per.FvF
    head.append({"source": "5% sample, Elo residual", "women": len(per),
                 "mean_vsM_minus_vsF": d.mean(), "ci_low": d.mean() - 1.96 * d.sem(),
                 "ci_high": d.mean() + 1.96 * d.sem(), "paper": ""})
    # Same women in Fdiffs (full-data values) for a like-for-like comparison.
    common = both.index.intersection(per.index)
    if len(common):
        s2 = (both.vsM - both.vsF).loc[common]
        head.append({"source": "Fdiffs.csv, same women as the 5% sample", "women": len(common),
                     "mean_vsM_minus_vsF": s2.mean(), "ci_low": s2.mean() - 1.96 * s2.sem(),
                     "ci_high": s2.mean() + 1.96 * s2.sem(), "paper": ""})
    pd.DataFrame(head).to_csv(TABLES / "t22_stafford_headline.csv", index=False)
    print(pd.DataFrame(head).to_string(index=False))

    rows = []
    rows += fit(p, ["year"], label="A: Stafford sample | no controls")
    rows += fit(p, ["year", "rating_band", "diff_band"], label="A: + rating level")
    rows += fit(p, ["year", "rating_band", "diff_band", "age_band", "opp_age_band"], label="A: + both ages")
    rows += fit(p, ["year", "rating_band", "diff_band", "age1", "opp_age1"], label="A: + both ages (single years)")
    rows += fit(p, ["year", "diff_band", "age_band", "opp_age_band"], fes=["pid"], label="A: within player + both ages")
    rows += heterogeneity(p, "A: + both ages,", ["year", "rating_band", "diff_band", "age_band", "opp_age_band"])
    return rows, p


def stafford_women_events(p, min_games=5):
    """Events (EventID) in which every observed game of the sampled players is
    woman v woman, with at least ``min_games`` observed games."""
    ev = p.groupby("event").agg(n=("res", "size"), all_f=("pairing", lambda s: (s == "FvF").all()))
    return set(ev[(ev.n >= min_games) & ev.all_f].index)


# ---------------------------------------------------------------------------
# B. Lichess broadcasts
# ---------------------------------------------------------------------------

def lichess_rows(time_class="classical"):
    g = pd.read_parquet(PROCESSED / "lichess_games.parquet")
    g = g[(g.time_class == time_class) & g.WhiteElo.notna() & g.BlackElo.notna()]
    g = g[g.WhiteElo.between(1000, 2900) & g.BlackElo.between(1000, 2900)]
    g["event"] = g.BroadcastName.fillna(g.Event)
    p = player_rows(
        g,
        {"pid": "WhiteFideId", "sex": "w_sex", "opp_sex": "b_sex", "rating": "WhiteElo", "opp_rating": "BlackElo",
         "age": "w_age", "opp_age": "b_age", "event": "event", "fed": "w_fed",
         "acc": "w_accuracy", "wpl": "w_wpl", "acpl": "w_acpl", "blunders": "w_blunders",
         "moves_scored": "w_moves_scored", "low_clock": "w_low_clock_moves"},
        {"pid": "BlackFideId", "sex": "b_sex", "opp_sex": "w_sex", "rating": "BlackElo", "opp_rating": "WhiteElo",
         "age": "b_age", "opp_age": "w_age", "event": "event", "fed": "b_fed",
         "acc": "b_accuracy", "wpl": "b_wpl", "acpl": "b_acpl", "blunders": "b_blunders",
         "moves_scored": "b_moves_scored", "low_clock": "b_low_clock_moves"},
        g.score_w)
    p["year"] = pd.concat([g.date.dt.year, g.date.dt.year], ignore_index=True)
    p["eval_share"] = pd.concat([g.eval_share, g.eval_share], ignore_index=True)
    p["plies"] = pd.concat([g.plies, g.plies], ignore_index=True)
    p["pid"] = p.pid.astype("int64")
    return add_terms(p)


def women_only_events(p, min_players=6):
    """Events in which every identified player is a woman."""
    ev = p.groupby("event").agg(players=("pid", "nunique"), share_f=("sex", lambda s: (s == "F").mean()))
    return set(ev[(ev.players >= min_players) & (ev.share_f == 1.0)].index)


def pool_test(p, wo):
    p = p.assign(women_event=p.event.isin(wo))
    f = p[p.sex == "F"]
    share = f.groupby("pid").women_event.mean().rename("women_event_share")
    ngames = f.groupby("pid").size().rename("n_games")
    vm = f[(f.pairing == "FvM") & ~f.women_event].join(share, on="pid").join(ngames, on="pid")
    vm = vm[vm.n_games >= 10]
    vm["pool_group"] = pd.cut(vm.women_event_share, [-0.01, 0.0, 0.25, 0.5, 1.0],
                              labels=["none", "1-25%", "25-50%", "over 50%"])
    rows = []
    for grp, d in vm.groupby("pool_group", observed=True):
        rows.append({"women_event_share": grp, "women": d.pid.nunique(), "games_v_men": len(d),
                     "mean_residual": d.res.mean(), "se": d.res.std() / np.sqrt(d.pid.nunique())})
    X = sm.add_constant(vm[["women_event_share"]].join(
        pd.get_dummies(vm[["age_band", "opp_age_band", "diff_band", "rating_band"]], drop_first=True, dtype=float)))
    keep = X.notna().all(axis=1)
    m = sm.OLS(vm.res[keep], X[keep]).fit(cov_type="cluster", cov_kwds={"groups": vm.pid[keep].values})
    rows.append({"women_event_share": "slope (0 to 100% women-only), with age and rating controls",
                 "women": vm.pid[keep].nunique(), "games_v_men": int(keep.sum()),
                 "mean_residual": m.params["women_event_share"], "se": m.bse["women_event_share"]})
    return pd.DataFrame(rows)


def move_quality(p):
    q = p[(p.eval_share >= 0.9) & (p.moves_scored >= 10) & p.acc.notna()].copy()
    rows = []
    for outcome in ["acc", "wpl"]:
        q["res"] = q[outcome]  # reuse fit(); "res" is the outcome here
        for label, controls, fes in [
            ("rating + diff + year", ["rating_band", "diff_band", "year"], []),
            ("+ both ages", ["rating_band", "diff_band", "year", "age_band", "opp_age_band"], []),
            ("+ event fixed effects", ["rating_band", "diff_band", "age_band", "opp_age_band"], ["event"]),
        ]:
            for r in fit(q, controls, fes=fes, label=f"B3 {outcome}: {label}"):
                rows.append(r)
    # Elo conversion: slope of accuracy on own rating among men v men, 1800-2700.
    mm = q[(q.pairing == "MvM") & q.rating.between(1800, 2700)]
    slope = {}
    for outcome in ["acc", "wpl"]:
        X = sm.add_constant(mm[["rating"]].astype(float).join(
            pd.get_dummies(mm[["diff_band", "year"]], drop_first=True, dtype=float)))
        slope[outcome] = sm.OLS(mm[outcome], X).fit().params["rating"]
    out = pd.DataFrame(rows)
    out["outcome"] = out.model.str.extract(r"B3 (\w+):")[0]
    out["elo_equivalent"] = out.coef / out.outcome.map(slope)
    out["slope_per_elo_point_MvM"] = out.outcome.map(slope)
    return out, len(q)


def main():
    rows, ps = stafford()
    pl = lichess_rows("classical")
    rows += fit(pl, ["year"], label="B1: Lichess classical | no controls")
    rows += fit(pl, ["year", "rating_band", "diff_band"], label="B1: + rating level")
    rows += fit(pl, ["year", "rating_band", "diff_band", "age_band", "opp_age_band"], label="B1: + both ages")
    rows += fit(pl, ["year", "rating_band", "diff_band", "age1", "opp_age1"], label="B1: + both ages (single years)")
    rows += fit(pl, ["year", "diff_band", "age_band", "opp_age_band"], fes=["pid"], label="B1: within player + both ages")
    rows += fit(pl, ["diff_band", "age_band", "opp_age_band"], fes=["event"], label="B1: within event + both ages")
    rows += heterogeneity(pl, "B1: + both ages,", ["year", "rating_band", "diff_band", "age_band", "opp_age_band"])
    res = pd.DataFrame(rows)
    res.to_csv(TABLES / "t23_residual_models.csv", index=False)
    print(res[["model", "term", "coef", "ci_low", "ci_high", "n_rows", "n_term_rows"]].round(4).to_string(index=False))

    pools = []
    for name, p, wo in (("Stafford 5% sample 2008-2015", ps, stafford_women_events(ps)),
                        ("Lichess classical 2023-2026", pl, women_only_events(pl))):
        t = pool_test(p, wo)
        t.insert(0, "women_only_events", len(wo))
        t.insert(0, "sample", name)
        pools.append(t)
    pool = pd.concat(pools, ignore_index=True)
    pool.to_csv(TABLES / "t24_pool_test.csv", index=False)
    print(pool.round(4).to_string(index=False))

    mq, nq = move_quality(pl)
    mq.to_csv(TABLES / "t25_move_quality.csv", index=False)
    print(f"\nmove-quality rows: {nq:,}")
    print(mq[["model", "term", "coef", "ci_low", "ci_high", "elo_equivalent", "n_rows", "n_term_rows"]]
          .round(4).to_string(index=False))

    samples = []
    for name, p in (("Stafford 5% sample (sampled sides)", ps), ("Lichess classical (both sides)", pl)):
        c = p.pairing.value_counts()
        samples.append({"sample": name, "player_games": len(p), "players": p.pid.nunique(),
                        "women": p[p.sex == "F"].pid.nunique(), **{k: int(c.get(k, 0)) for k in ["MvM", "MvF", "FvM", "FvF"]},
                        "first_year": int(p.year.min()), "last_year": int(p.year.max())})
    pd.DataFrame(samples).to_csv(TABLES / "t26_game_samples.csv", index=False)
    print(pd.DataFrame(samples).to_string(index=False))


if __name__ == "__main__":
    main()
