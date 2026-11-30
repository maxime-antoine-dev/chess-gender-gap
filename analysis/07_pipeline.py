"""Step 7 - where the pipeline leaks: entry, dropout and games played.

Blueprint stats 6 (games at equal rating) and 12 (dropout hazard), plus the
entry analysis of Chabris & Glickman (2006) and Li, Glickman & Chabris (2025)
transposed to FIDE lists. Panel definitions are in chessgap/panel.py.

Outputs (results/tables):
  t12_games_by_band.csv        rated games in 12 months, by sex x rating band
  t12b_games_model.csv         log(1 + games) regression, female coefficient
  t13_entry_by_year.csv        entrants per year: girls' share, age, rating
  t14_dropout_rates.csv        raw dropout rates by sex x age band
  t14b_dropout_models.csv      logit odds ratios (aggregated binomial GLM)
Figures: fig8_dropout_by_age, fig9_games_by_band

Run:  uv run python analysis/07_pipeline.py
"""

import numpy as np
import pandas as pd
import statsmodels.api as sm
import statsmodels.formula.api as smf

from chessgap import fide, panel, plots
from chessgap.paths import TABLES

SRC = "Source: FIDE standard rating lists; computations: github repository chess-gender-gap."


def games_analysis():
    cur = fide.load(fide.CURRENT)
    act = cur[cur.active].merge(panel.games_last_12_months(), on="id", how="left")
    act["games_12m"] = act.games_12m.fillna(0).astype(float)
    act["rating_band"] = panel.rating_band(act.rating.astype(float))
    act["age_band"] = panel.age_band(fide.CURRENT.year - act.born.astype(float))
    g = act.groupby(["rating_band", "sex"], observed=True).games_12m.agg(["size", "mean", "median"]).unstack("sex")
    g.columns = [f"{a}_{b}" for a, b in g.columns]
    g["ratio_mean_F_over_M"] = g.mean_F / g.mean_M
    g = g.reset_index()
    act["female"] = (act.sex == "F").astype(int)
    act["log_games"] = np.log1p(act.games_12m)
    d = act.dropna(subset=["age_band"])
    rows = []
    for name, formula in (
        ("raw", "log_games ~ female"),
        ("+ rating band", "log_games ~ female + C(rating_band)"),
        ("+ rating band + age band", "log_games ~ female + C(rating_band) + C(age_band)"),
    ):
        m = smf.ols(formula, data=d).fit(cov_type="HC1")
        rows.append({"model": name, "n": int(m.nobs), "female_coef": m.params["female"],
                     "ci_low": m.conf_int().loc["female", 0], "ci_high": m.conf_int().loc["female", 1],
                     "ratio_games_F_over_M": float(np.exp(m.params["female"]))})
    return g, pd.DataFrame(rows)


def entry_analysis(pnl: pd.DataFrame) -> pd.DataFrame:
    ent = panel.entrants(pnl, first_year=2004)
    rows = []
    for year, d in ent.groupby("year"):
        w, m = d[d.sex == "F"], d[d.sex == "M"]
        jw, jm = w[w.age < 16], m[m.age < 16]
        rows.append(
            {
                "year": year, "entrants": len(d), "share_girls_women": len(w) / len(d),
                "median_age_women": w.age.median(), "median_age_men": m.age.median(),
                "mean_rating_women": w.rating.mean(), "mean_rating_men": m.rating.mean(),
                "u16_share_girls": len(jw) / max(1, len(jw) + len(jm)),
                "u16_mean_rating_girls": jw.rating.mean(), "u16_mean_rating_boys": jm.rating.mean(),
                "floor": int(d.rating.min()),
            }
        )
    t = pd.DataFrame(rows)
    t["u16_entry_gap"] = t.u16_mean_rating_boys - t.u16_mean_rating_girls
    return t


def dropout_analysis(pnl: pd.DataFrame):
    d = panel.dropout_frame(pnl)
    d = d.dropna(subset=["age_band", "rating_band"])
    rates = (
        d.groupby(["age_band", "sex"], observed=True).dropout.agg(["size", "mean"]).unstack("sex").reset_index()
    )
    rates.columns = ["age_band"] + [f"{a}_{b}" for a, b in rates.columns[1:]]
    # Aggregate to covariate cells: the binomial GLM on cell counts has the same
    # maximum-likelihood estimates as a player-year logit with these covariates.
    cells = (
        d.groupby(["female", "age_band", "rating_band", "delta_band", "year"], observed=True)
        .dropout.agg(n="size", k="sum").reset_index()
    )
    cells = cells[cells.n > 0]
    specs = {
        "raw": "female",
        "+ age, rating, year": "female + C(age_band) + C(rating_band) + C(year)",
        "+ recent rating change": "female + C(age_band) + C(rating_band) + C(year) + C(delta_band)",
        "+ female x rating change": "female * C(delta_band) + C(age_band) + C(rating_band) + C(year)",
        "+ female x age": "female * C(age_band) + C(rating_band) + C(year) + C(delta_band)",
    }
    rows = []
    for name, rhs in specs.items():
        model =smf.glm(f"k + I(n - k) ~ {rhs}", data=cells, family=sm.families.Binomial()).fit()
        for term in model.params.index:
            if term.startswith("female"):
                lo, hi = model.conf_int().loc[term]
                rows.append({"model": name, "term": term, "odds_ratio": np.exp(model.params[term]),
                             "ci_low": np.exp(lo), "ci_high": np.exp(hi), "p_value": model.pvalues[term],
                             "player_years": int(cells.n.sum())})
    return rates, pd.DataFrame(rows), d


def fig_dropout(rates: pd.DataFrame) -> None:
    fig, ax = plots.plt.subplots(figsize=(7, 3.6))
    x = np.arange(len(rates))
    ax.plot(x, 100 * rates.mean_M, color=plots.MEN, marker="o", ms=5)
    ax.plot(x, 100 * rates.mean_F, color=plots.WOMEN, marker="o", ms=5)
    ax.annotate("men", (x[-1], 100 * rates.mean_M.iloc[-1]), xytext=(6, 0), textcoords="offset points",
                va="center", fontsize=9, color=plots.TEXT)
    ax.annotate("women", (x[-1], 100 * rates.mean_F.iloc[-1]), xytext=(6, 0), textcoords="offset points",
                va="center", fontsize=9, color=plots.TEXT)
    ax.set_xticks(x, rates.age_band)
    ax.set_xlim(-0.3, len(x) - 0.2)
    ax.set_xlabel("Age band in year t")
    ax.set_ylabel("Inactive in t+1 and t+2 (%)")
    ax.set_title("Two-year dropout rate of active players, 2004-2024 (COVID years excluded)")
    plots.source_note(ax, SRC)
    plots.save(fig, "fig8_dropout_by_age")


def fig_games(g: pd.DataFrame) -> None:
    fig, ax = plots.plt.subplots(figsize=(7, 3.6))
    x = np.arange(len(g))
    ax.plot(x, g.mean_M, color=plots.MEN, marker="o", ms=5)
    ax.plot(x, g.mean_F, color=plots.WOMEN, marker="o", ms=5)
    ax.annotate("men", (x[-1], g.mean_M.iloc[-1]), xytext=(6, 0), textcoords="offset points", va="center",
                fontsize=9, color=plots.TEXT)
    ax.annotate("women", (x[-1], g.mean_F.iloc[-1]), xytext=(6, 0), textcoords="offset points", va="center",
                fontsize=9, color=plots.TEXT)
    ax.set_xticks(x, g.rating_band)
    ax.set_xlim(-0.3, len(x) - 0.2)
    ax.set_xlabel("Standard rating, November 2026")
    ax.set_ylabel("Rated games, Dec 2025 - Nov 2026")
    ax.set_title("Rated standard games per active player in 12 months, by rating")
    plots.source_note(ax, SRC)
    plots.save(fig, "fig9_games_by_band")


if __name__ == "__main__":
    g, gm = games_analysis()
    g.to_csv(TABLES / "t12_games_by_band.csv", index=False)
    gm.to_csv(TABLES / "t12b_games_model.csv", index=False)
    print(g.round(2).to_string(), "\n", gm.round(3).to_string())
    fig_games(g)

    pnl = panel.annual_panel()
    ent = entry_analysis(pnl)
    ent.to_csv(TABLES / "t13_entry_by_year.csv", index=False)
    print(ent.round(3).to_string())

    rates, models, d = dropout_analysis(pnl)
    rates.to_csv(TABLES / "t14_dropout_rates.csv", index=False)
    models.to_csv(TABLES / "t14b_dropout_models.csv", index=False)
    print(rates.round(3).to_string(), "\n", models.round(3).to_string())
    fig_dropout(rates)
