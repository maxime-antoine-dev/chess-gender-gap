"""Step 14 - like-for-like games and time trouble (Lichess classical, 2023-2026).

A. Matched games: both players within 50 Elo points and 3 years of age.
   Women v women, women v men and men v men are compared on the same levels:
   same-sex games are reweighted to the mixed games' distribution of average
   rating (100-point bands) and average age (bands). In a same-sex game the two
   scores always add up to 1, so the average score is 50% by construction; the
   informative comparisons there are draw rate, game length, accuracy, blunders
   and time trouble. In mixed games the woman's score itself is informative.
B. Time trouble: a move started with under 5 minutes (or 1 minute) on the
   mover's clock. Same pairing models as Test 1 (both ages, rating, year; and
   within event, which also fixes the time control). Then accuracy under time
   pressure, and how much of the Test 1 deficit sits in games where the woman
   was short of time.

Outputs (results/tables):
  t31_matched_games.csv    per pairing, matched and reweighted
  t32_time_trouble.csv     pairing coefficients for time-trouble outcomes
  t33_test1_by_time.csv    Test 1 woman-v-man coefficient by time-trouble status
  t34_time_trouble_by_group.csv  time trouble by the woman's age and rating

Run:  uv run python analysis/14_matched_and_time.py
"""

import importlib.util

import numpy as np
import pandas as pd

from chessgap.paths import PROCESSED, TABLES

spec = importlib.util.spec_from_file_location("t11", __file__.replace("14_matched_and_time.py", "11_game_tests.py"))
t11 = importlib.util.module_from_spec(spec)
spec.loader.exec_module(t11)

SIDE_COLS = ["accuracy", "blunders", "moves_scored", "tt5_moves", "low_clock_moves", "clocked_moves",
             "acc_pressure", "n_pressure", "acc_calm", "n_calm", "clock_after_30_s", "first_clock_s"]


def load_games():
    g = pd.read_parquet(PROCESSED / "lichess_games.parquet")
    g = g[(g.time_class == "classical") & g.WhiteElo.between(1000, 2900) & g.BlackElo.between(1000, 2900)
          & g.w_age.notna() & g.b_age.notna()].copy()
    g["event"] = g.BroadcastName.fillna(g.Event)
    return g


# ---------------------------------------------------------------------------
# A. Matched games
# ---------------------------------------------------------------------------

def matched(g, max_elo=50, max_age=3):
    m = g[((g.WhiteElo - g.BlackElo).abs() <= max_elo) & ((g.w_age - g.b_age).abs() <= max_age)].copy()
    m["kind"] = np.select([m.pair == "FF", m.pair.isin(["FM", "MF"]), m.pair == "MM"], ["WvW", "WvM", "MvM"], "")
    m["cell"] = (((m.WhiteElo + m.BlackElo) / 2 // 100).astype(int).astype(str) + "|"
                 + t11.age_band((m.w_age + m.b_age) / 2).astype(str))
    target = m[m.kind == "WvM"].cell.value_counts(normalize=True)
    has_eval = m.eval_share >= 0.9
    has_clock = m.clock_share >= 0.9

    def side(df, s):
        o = pd.DataFrame({c: df[f"{s}_{c}"] for c in SIDE_COLS})
        o["score"] = df.score_w if s == "w" else 1 - df.score_w
        o["E"] = t11.expected_capped(df.WhiteElo if s == "w" else df.BlackElo, df.BlackElo if s == "w" else df.WhiteElo)
        o["has_eval"], o["has_clock"], o["cell"] = has_eval.loc[df.index], has_clock.loc[df.index], df.cell
        o["draw"] = (df.score_w == 0.5).astype(float)
        o["plies"] = df.plies
        return o

    groups = {}
    for kind in ("WvW", "MvM"):
        d = m[m.kind == kind]
        groups[kind] = pd.concat([side(d, "w"), side(d, "b")])
    mix = m[m.kind == "WvM"]
    wom = pd.concat([side(mix[mix.w_sex == "F"], "w"), side(mix[mix.b_sex == "F"], "b")])
    men = pd.concat([side(mix[mix.w_sex == "M"], "w"), side(mix[mix.b_sex == "M"], "b")])
    groups["Woman v man (woman's side)"] = wom
    groups["Woman v man (man's side)"] = men

    def wmean(d, col, mask=None):
        d = d if mask is None else d[mask]
        d = d[d[col].notna()]
        cm = d.groupby("cell")[col].mean()
        w = target.reindex(cm.index).fillna(0)
        return float((cm * w).sum() / w.sum()) if w.sum() else np.nan

    rows = []
    for name, d in groups.items():
        e, c = d.has_eval, d.has_clock
        d = d.assign(tt5_any=(d.tt5_moves > 0).astype(float), tt1_any=(d.low_clock_moves > 0).astype(float),
                     blunders_per_40=d.blunders / d.moves_scored.replace(0, np.nan) * 40,
                     press_drop=np.where((d.n_pressure >= 3) & (d.n_calm >= 5), d.acc_calm - d.acc_pressure, np.nan),
                     res=d.score - d.E)
        rows.append({
            "pairing": "Woman v woman" if name == "WvW" else "Man v man" if name == "MvM" else name,
            "player_games": len(d),
            "score": wmean(d, "score"), "score_minus_expected": wmean(d, "res"),
            "draw_rate": wmean(d, "draw"), "plies": wmean(d, "plies"),
            "accuracy": wmean(d, "accuracy", e & (d.moves_scored >= 10)),
            "blunders_per_40_moves": wmean(d, "blunders_per_40", e & (d.moves_scored >= 10)),
            "time_trouble_5min_share": wmean(d, "tt5_any", c),
            "time_trouble_1min_share": wmean(d, "tt1_any", c),
            "accuracy_drop_under_pressure": wmean(d, "press_drop", e & c),
        })
    out = pd.DataFrame(rows)
    out.insert(1, "games_matched", [len(m[m.kind == "WvW"]), len(m[m.kind == "MvM"]), len(mix), len(mix)])
    return out, m


# ---------------------------------------------------------------------------
# B. Time trouble
# ---------------------------------------------------------------------------

def time_models(p):
    p = p.copy()
    p["tt5_any"] = (p.tt5_moves > 0).astype(float)
    p["tt1_any"] = (p.low_clock_moves > 0).astype(float)
    p["tt5_share"] = p.tt5_moves / p.clocked_moves.replace(0, np.nan)
    p["clock30_frac"] = p.clock_after_30_s / p.first_clock_s
    p["press_drop"] = np.where((p.n_pressure >= 3) & (p.n_calm >= 5), p.acc_calm - p.acc_pressure, np.nan)
    rows = []
    has_clock = (p.clock_share >= 0.9) & (p.clocked_moves >= 20)
    for outcome, mask in (("tt5_any", has_clock), ("tt1_any", has_clock), ("tt5_share", has_clock),
                          ("clock30_frac", has_clock & p.clock30_frac.between(0, 3)),
                          ("press_drop", has_clock & (p.eval_share >= 0.9))):
        q = p[mask & p[outcome].notna()].assign(res=lambda d: d[outcome])
        for label, controls, fes in (("rating, diff, both ages, year", ["rating_band", "diff_band", "age_band", "opp_age_band", "year"], []),
                                     ("within event (same time control)", ["rating_band", "diff_band", "age_band", "opp_age_band"], ["event"])):
            for r in t11.fit(q, controls, fes=fes, label=label):
                r["outcome"] = outcome
                r["mean_MvM"] = q.loc[q.pairing == "MvM", outcome].mean()
                rows.append(r)
    return pd.DataFrame(rows)


def time_by_group(p):
    """Time trouble (any move under 5 minutes): woman v man and woman v woman
    coefficients split by the woman's age band and by her rating band."""
    p = p[(p.clock_share >= 0.9) & (p.clocked_moves >= 20)].copy()
    p["res"] = (p.tt5_moves > 0).astype(float)
    splits = {
        "age": pd.cut(p.age, [0, 16, 20, 30, 120], right=False, labels=["U16", "16-19", "20-29", "30+"]),
        "rating": pd.cut(p.rating, [0, 1800, 2000, 2200, 3000], right=False,
                         labels=["<1800", "1800-1999", "2000-2199", "2200+"]),
    }
    rows = []
    for name, cat in splits.items():
        q = p.copy()
        terms = []
        for g in cat.cat.categories:
            for base in ("FvM", "FvF"):
                col = f"{base}[{g}]"
                q[col] = q[base] * (cat == g).astype(float)
                terms.append(col)
        for r in t11.fit(q, ["rating_band", "diff_band", "age_band", "opp_age_band", "year"],
                         label=f"under 5 min, by woman's {name}", terms=terms + ["MvF"]):
            rows.append(r)
    return pd.DataFrame(rows)


def test1_by_time(p):
    """Test 1 FvM coefficient, split by whether the woman (or the man) got short of time."""
    p = p[(p.clock_share >= 0.9) & (p.clocked_moves >= 20)].copy()
    own = p.tt5_moves > 0
    opp = p.opp_tt5 > 0
    rows = []
    controls = ["year", "rating_band", "diff_band", "age_band", "opp_age_band"]
    for label, mask in (("all games with clocks", pd.Series(True, index=p.index)),
                        ("neither player under 5 min", ~own & ~opp),
                        ("player under 5 min, opponent not", own & ~opp),
                        ("opponent under 5 min, player not", ~own & opp),
                        ("both under 5 min", own & opp)):
        q = p[mask]
        for r in t11.fit(q, controls, label=label):
            if r["term"] == "FvM":
                rows.append({"subset": label, "FvM_coef": r["coef"], "ci_low": r["ci_low"], "ci_high": r["ci_high"],
                             "women_v_men_rows": r["n_term_rows"],
                             "share_of_FvM_rows": r["n_term_rows"] / p.FvM.sum()})
    # Share of women's v-men games in each state, vs men's v-women games.
    return pd.DataFrame(rows)


def main():
    g = load_games()
    mt, m = matched(g)
    mt.to_csv(TABLES / "t31_matched_games.csv", index=False)
    print(f"matched games: {len(m):,}")
    print(mt.round(4).T.to_string())

    p = t11.lichess_rows("classical")
    extra = g.set_index("GameURL")
    gg = pd.read_parquet(PROCESSED / "lichess_games.parquet",
                         columns=["GameURL", "clock_share", "w_tt5_moves", "b_tt5_moves", "w_low_clock_moves",
                                  "b_low_clock_moves", "w_clocked_moves", "b_clocked_moves", "w_acc_pressure",
                                  "b_acc_pressure", "w_n_pressure", "b_n_pressure", "w_acc_calm", "b_acc_calm",
                                  "w_n_calm", "b_n_calm", "w_clock_after_30_s", "b_clock_after_30_s",
                                  "w_first_clock_s", "b_first_clock_s", "time_class", "WhiteElo", "BlackElo"])
    gg = gg[(gg.time_class == "classical") & gg.WhiteElo.between(1000, 2900) & gg.BlackElo.between(1000, 2900)]
    # lichess_rows stacks White rows then Black rows in the same game order.
    def stack(c):
        return pd.concat([gg[f"w_{c}"], gg[f"b_{c}"]], ignore_index=True)
    def stack_opp(c):
        return pd.concat([gg[f"b_{c}"], gg[f"w_{c}"]], ignore_index=True)
    assert len(p) == 2 * len(gg), "row alignment with lichess_rows failed"
    for c in ["tt5_moves", "low_clock_moves", "clocked_moves", "acc_pressure", "n_pressure", "acc_calm", "n_calm",
              "clock_after_30_s", "first_clock_s"]:
        p[c] = stack(c).values
    p["opp_tt5"] = stack_opp("tt5_moves").values
    p["clock_share"] = pd.concat([gg.clock_share, gg.clock_share], ignore_index=True).values

    tm = time_models(p)
    tm.to_csv(TABLES / "t32_time_trouble.csv", index=False)
    print(tm[["outcome", "model", "term", "coef", "ci_low", "ci_high", "mean_MvM", "n_rows"]].round(4).to_string(index=False))

    tg = time_by_group(p)
    tg.to_csv(TABLES / "t34_time_trouble_by_group.csv", index=False)
    print(tg[["model", "term", "coef", "ci_low", "ci_high", "n_term_rows"]].round(4).to_string(index=False))

    tb = test1_by_time(p)
    tb.to_csv(TABLES / "t33_test1_by_time.csv", index=False)
    print(tb.round(4).to_string(index=False))


if __name__ == "__main__":
    main()
