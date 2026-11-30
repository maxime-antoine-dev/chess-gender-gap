"""Step 3 - descriptive statistics (blueprint stats 1-5 and the headline facts).

Outputs (results/tables):
  t01_headline.csv            headline facts on the current list
  t01b_top10_by_sex.csv       the 10 best active players of each sex
  t02_share_by_band.csv       share of women by rating band (stat 2)
  t03_distribution.csv        mean, s.d. and percentiles by sex (stat 4)
  t03b_variance_tests.csv     variance-ratio and Brown-Forsythe tests (stat 4)
  t04_by_age.csv              the gap by age band (stat 5)
  t05_time_series.csv         share of women and top-end gaps by year (stats 1, 3)
Figures (results/figures):
  fig1_share_women_time, fig2_distribution, fig3_top_gap_time

Run:  uv run python analysis/03_descriptive.py
"""

import numpy as np
import pandas as pd
from scipy import stats

from chessgap import elo, fide, panel, plots
from chessgap.paths import TABLES

SRC = "Source: FIDE standard rating lists; computations: github repository chess-gender-gap."


def top_mean(r: pd.Series, k: int) -> float:
    s = r.sort_values(ascending=False)
    return float(s.iloc[:k].mean()) if len(s) >= k else np.nan


def headline(df: pd.DataFrame, lid: fide.ListId) -> pd.DataFrame:
    act = df[df.active]
    w, m = act[act.sex == "F"], act[act.sex == "M"]
    ranked = act.sort_values("rating", ascending=False).reset_index(drop=True)
    best_w = w.sort_values("rating", ascending=False).iloc[0]
    best_w_rank_active = int((act.rating > best_w.rating).sum()) + 1
    best_w_rank_all = int((df.rating > best_w.rating).sum()) + 1
    top10_m, top10_w = top_mean(m.rating, 10), top_mean(w.rating, 10)
    rows = {
        "list": lid.label,
        "players_all": len(df),
        "women_all": int((df.sex == "F").sum()),
        "share_women_all": (df.sex == "F").mean(),
        "players_active": len(act),
        "women_active": len(w),
        "share_women_active": len(w) / len(act),
        "best_man_rating": int(m.rating.max()),
        "best_woman_rating": int(best_w.rating),
        "gap_best": int(m.rating.max() - best_w.rating),
        "best_woman_rank_among_active": best_w_rank_active,
        "best_woman_rank_among_all": best_w_rank_all,
        "open_rank100_cutoff_active": int(ranked.rating.iloc[99]),
        "women_in_open_top100_active": int((ranked.iloc[:100].sex == "F").sum()),
        "top10_mean_men": top10_m,
        "top10_mean_women": top10_w,
        "gap_top10": top10_m - top10_w,
        "expected_score_top10_men_vs_women": float(elo.expected_score(top10_m - top10_w)),
        "top100_mean_men": top_mean(m.rating, 100),
        "top100_mean_women": top_mean(w.rating, 100),
        "gm_all": int((df.title == "GM").sum()),
        "gm_women": int(((df.title == "GM") & (df.sex == "F")).sum()),
        "wgm_all": int((df.wtitle == "WGM").sum()),
    }
    rows["gap_top100"] = rows["top100_mean_men"] - rows["top100_mean_women"]
    rows["share_women_gm"] = rows["gm_women"] / rows["gm_all"]
    return pd.DataFrame([rows]).T.rename(columns={0: "value"})


def top10_table(df: pd.DataFrame) -> pd.DataFrame:
    act = df[df.active]
    out = []
    for sex in ("M", "F"):
        t = act[act.sex == sex].nlargest(10, "rating")[["name", "fed", "title", "rating", "born"]]
        t.insert(0, "rank", range(1, 11))
        t.insert(0, "sex", sex)
        out.append(t)
    return pd.concat(out, ignore_index=True)


def share_by_band(df: pd.DataFrame) -> pd.DataFrame:
    act = df[df.active].copy()
    blueprint = pd.cut(act.rating, [0, 1600, 2000, 2300, 3000], right=False,
                       labels=["<1600", "1600-1999", "2000-2299", "2300+"])
    fine = panel.rating_band(act.rating)
    rows = []
    for name, band in (("blueprint", blueprint), ("fine", fine)):
        g = act.groupby(band, observed=True).sex.agg(players="size", women=lambda s: (s == "F").sum())
        g["share_women"] = g.women / g.players
        g.insert(0, "scheme", name)
        rows.append(g.reset_index(names="band"))
    return pd.concat(rows, ignore_index=True)


def distribution(df: pd.DataFrame):
    act = df[df.active]
    q = [0.01, 0.1, 0.25, 0.5, 0.75, 0.9, 0.99, 0.999]
    rows = []
    for sex, g in act.groupby("sex", observed=True):
        r = g.rating.astype(float)
        row = {"sex": sex, "n": len(r), "mean": r.mean(), "sd": r.std(), "max": r.max()}
        row.update({f"p{int(x * 1000) / 10:g}": r.quantile(x) for x in q})
        rows.append(row)
    dist = pd.DataFrame(rows)
    w = act[act.sex == "F"].rating.astype(float)
    m = act[act.sex == "M"].rating.astype(float)
    f_ratio = m.var() / w.var()
    f_p = 2 * min(stats.f.sf(f_ratio, len(m) - 1, len(w) - 1), stats.f.cdf(f_ratio, len(m) - 1, len(w) - 1))
    bf = stats.levene(m, w, center="median")
    tests = pd.DataFrame(
        [
            {"test": "variance ratio (men/women)", "statistic": f_ratio, "p_value": f_p},
            {"test": "Brown-Forsythe (Levene, median-centred)", "statistic": bf.statistic, "p_value": bf.pvalue},
            {"test": "mean difference men - women (Welch t)", "statistic": m.mean() - w.mean(),
             "p_value": stats.ttest_ind(m, w, equal_var=False).pvalue},
        ]
    )
    return dist, tests


def by_age(df: pd.DataFrame, year: int) -> pd.DataFrame:
    act = df[df.active].copy()
    act["age_band"] = panel.age_band(year - act.born.astype(float))
    rows = []
    for band, g in act.groupby("age_band", observed=True):
        w, m = g[g.sex == "F"].rating, g[g.sex == "M"].rating
        rows.append(
            {
                "age_band": band,
                "players": len(g),
                "women": len(w),
                "share_women": len(w) / len(g),
                "mean_men": m.mean(),
                "mean_women": w.mean(),
                "mean_gap": m.mean() - w.mean(),
                "top10_gap": top_mean(m, 10) - top_mean(w, 10),
            }
        )
    return pd.DataFrame(rows)


def time_series() -> pd.DataFrame:
    rows = []
    for lid in fide.ANNUAL + [fide.CURRENT]:
        df = fide.load(lid)
        act = df[df.active]
        w, m = act[act.sex == "F"].rating, act[act.sex == "M"].rating
        rows.append(
            {
                "list": lid.label,
                "year": lid.year + (lid.month - 1) / 12,
                "players_active": len(act),
                "women_active": len(w),
                "share_women_active": len(w) / len(act),
                "share_women_all": (df.sex == "F").mean(),
                "min_rating": int(act.rating.min()),
                "best_men": m.max(),
                "best_women": w.max(),
                "gap_best": m.max() - w.max(),
                "gap_top10": top_mean(m, 10) - top_mean(w, 10),
                "gap_top100": top_mean(m, 100) - top_mean(w, 100),
                "mean_gap": m.mean() - w.mean(),
            }
        )
    return pd.DataFrame(rows)


def fig_share(ts: pd.DataFrame) -> None:
    fig, ax = plots.plt.subplots(figsize=(7, 3.6))
    ax.plot(ts.year, 100 * ts.share_women_active, color=plots.WOMEN, marker="o", ms=4)
    ax.set_ylabel("Women among active players (%)")
    ax.set_ylim(0, max(12, 100 * ts.share_women_active.max() + 1))
    # mark changes of the rating floor (lowest published rating)
    prev = None
    for _, r in ts.iterrows():
        floor = int(round(r.min_rating, -2))
        if prev is not None and floor != prev:
            ax.axvline(r.year, color=plots.EXPECTED, lw=0.8, ls=":")
            ax.text(r.year, 0.6, f"floor {floor}", rotation=90, fontsize=7, color=plots.TEXT_2, ha="right")
        prev = floor
    last = ts.iloc[-1]
    ax.annotate(f"{100 * last.share_women_active:.1f}%", (last.year, 100 * last.share_women_active),
                xytext=(4, 0), textcoords="offset points", va="center", fontsize=9, color=plots.TEXT)
    ax.set_title("Share of women among active FIDE-rated players, 2001-2026")
    plots.source_note(ax, SRC)
    plots.save(fig, "fig1_share_women_time")


def fig_distribution(df: pd.DataFrame) -> None:
    act = df[df.active]
    bins = np.arange(1400, 2900, 25)
    fig, ax = plots.plt.subplots(figsize=(7, 3.6))
    for sex, color, label in (("M", plots.MEN, "Men"), ("F", plots.WOMEN, "Women")):
        r = act[act.sex == sex].rating.astype(float)
        h, e = np.histogram(r, bins=bins, density=True)
        ax.step(e[:-1], 100 * 25 * h, where="post", color=color, lw=1.8)
        peak = np.argmax(h)
        ax.annotate(f"{label} (n = {len(r):,})", (e[peak] + 120, 100 * 25 * h[peak]), color=plots.TEXT, fontsize=9)
    ax.set_xlabel("Standard rating (25-point bins)")
    ax.set_ylabel("Share of players in bin (%)")
    ax.set_title("Rating distributions of active players by sex, November 2026")
    plots.source_note(ax, SRC)
    plots.save(fig, "fig2_distribution")


def fig_top_gap(ts: pd.DataFrame) -> None:
    fig, ax = plots.plt.subplots(figsize=(7, 3.6))
    for col, color, label in (("gap_best", plots.THIRD, "#1 vs #1"), ("gap_top10", plots.MEN, "top-10 average"),
                              ("gap_top100", plots.WOMEN, "top-100 average")):
        ax.plot(ts.year, ts[col], color=color, marker="o", ms=3)
        ax.annotate(label, (ts.year.iloc[-1], ts[col].iloc[-1]), xytext=(4, 0), textcoords="offset points",
                    va="center", fontsize=9, color=plots.TEXT)
    ax.set_ylabel("Men minus women (Elo points)")
    ax.set_xlim(ts.year.min() - 0.5, ts.year.max() + 4)
    ax.set_title("Top-end rating gap between men and women, active players")
    plots.source_note(ax, SRC)
    plots.save(fig, "fig3_top_gap_time")


if __name__ == "__main__":
    cur = fide.load(fide.CURRENT)
    h = headline(cur, fide.CURRENT)
    h.to_csv(TABLES / "t01_headline.csv")
    print(h.to_string())
    top10_table(cur).to_csv(TABLES / "t01b_top10_by_sex.csv", index=False)
    share_by_band(cur).to_csv(TABLES / "t02_share_by_band.csv", index=False)
    dist, tests = distribution(cur)
    dist.to_csv(TABLES / "t03_distribution.csv", index=False)
    tests.to_csv(TABLES / "t03b_variance_tests.csv", index=False)
    print(dist.round(1).to_string(), "\n", tests.to_string())
    ages = by_age(cur, fide.CURRENT.year)
    ages.to_csv(TABLES / "t04_by_age.csv", index=False)
    print(ages.round(3).to_string())
    ts = time_series()
    ts.to_csv(TABLES / "t05_time_series.csv", index=False)
    print(ts.round(3).to_string())
    fig_share(ts)
    fig_distribution(cur)
    fig_top_gap(ts)
