"""Annual player panel built from the January lists: entry, activity, dropout.

Definitions (documented in ``docs/methods.md``):

* **Active** - FIDE's own flag: a player is inactive after one year without
  a rated game (FIDE Handbook B.02, 7.2.2 in the 2024 regulations).
* **Entry year** - the first January list in which a FIDE ID appears. Lists
  are cumulative (inactive players stay listed), so a player who appears for
  the first time has just received a first rating. Entry is only computed
  from 2004 onward, so that every entrant has at least three earlier lists
  to be checked against.
* **Dropout at t** - a player active in January of year t who is not active
  (inactive or absent) in January of t+1 *and* t+2. Requiring two years
  separates leaving chess from a one-year break. Years whose window covers
  the COVID-19 suspension of over-the-board play (t = 2019, 2020, 2021) are
  excluded, because inactivity then reflects cancelled events.
* **Recent rating change** - rating at t minus rating at t-1, a proxy for
  recent results relative to expectation (a player who scores above
  expectation gains rating).
"""

from __future__ import annotations

import numpy as np
import pandas as pd

from . import fide

AGE_BANDS = [0, 12, 16, 20, 30, 50, 200]
AGE_LABELS = ["U12", "12-15", "16-19", "20-29", "30-49", "50+"]
COVID_EXCLUDED = {2019, 2020, 2021}


def age_band(age: pd.Series) -> pd.Series:
    return pd.cut(age, AGE_BANDS, right=False, labels=AGE_LABELS)


def rating_band(r: pd.Series, edges=(0, 1400, 1600, 1800, 2000, 2200, 2400, 3000)) -> pd.Series:
    labels = [f"<{edges[1]}"] + [f"{a}-{b - 1}" for a, b in zip(edges[1:-2], edges[2:-1])] + [f"{edges[-2]}+"]
    return pd.cut(r, list(edges), right=False, labels=labels)


def annual_panel(years=None) -> pd.DataFrame:
    """Long frame: one row per (player, January list)."""
    lists = [l for l in fide.ANNUAL if years is None or l.year in years]
    frames = []
    for lid in lists:
        df = fide.load(lid)[["id", "sex", "fed", "rating", "born", "active"]].copy()
        df["year"] = lid.year
        frames.append(df)
    panel = pd.concat(frames, ignore_index=True)
    panel["id"] = panel["id"].astype("int64")
    # A handful of IDs are listed twice in some files; keep the first row.
    panel = panel.drop_duplicates(["id", "year"])
    panel["rating"] = panel["rating"].astype("float32")
    panel["age"] = (panel["year"] - panel["born"]).astype("float32")
    return panel


def entrants(panel: pd.DataFrame, first_year: int = 2004) -> pd.DataFrame:
    """Players at their first appearance, for entry years >= ``first_year``."""
    first = panel.groupby("id")["year"].transform("min")
    ent = panel[(panel["year"] == first) & (panel["year"] >= first_year)].copy()
    return ent


def dropout_frame(panel: pd.DataFrame, first_year: int = 2004, last_year: int = 2024) -> pd.DataFrame:
    """Player-years at risk of dropout with outcome and covariates."""
    wide = panel.set_index(["id", "year"])
    act = wide["active"].astype("boolean").unstack()
    rat = wide["rating"].unstack()
    rows = []
    for t in range(first_year, last_year + 1):
        if t in COVID_EXCLUDED or t + 2 not in act.columns:
            continue
        # absent from a list (NA) counts as not active
        at_risk = act[t].eq(True).fillna(False).astype(bool)
        nxt1 = act[t + 1].eq(True).fillna(False).astype(bool)
        nxt2 = act[t + 2].eq(True).fillna(False).astype(bool)
        idx = at_risk[at_risk].index
        d = pd.DataFrame(
            {
                "id": idx,
                "year": t,
                "dropout": ~(nxt1.loc[idx] | nxt2.loc[idx]).to_numpy(),
                "rating": rat.loc[idx, t].to_numpy(),
                "delta": (rat.loc[idx, t] - rat.loc[idx, t - 1]).to_numpy() if t - 1 in rat.columns else np.nan,
            }
        )
        rows.append(d)
    out = pd.concat(rows, ignore_index=True)
    info = panel[["id", "year", "sex", "age", "fed"]]
    out = out.merge(info, on=["id", "year"], how="left")
    out["female"] = (out["sex"] == "F").astype(int)
    out["age_band"] = age_band(out["age"])
    out["rating_band"] = rating_band(out["rating"])
    out["delta_band"] = pd.cut(
        out["delta"], [-np.inf, -50, -10, 10, 50, np.inf], right=False,
        labels=["<= -50", "-50 to -11", "-10 to +9", "+10 to +49", ">= +50"],
    ).cat.add_categories("new").fillna("new")
    return out


def games_last_12_months() -> pd.DataFrame:
    """Rated standard games per player summed over the 12 monthly lists."""
    frames = []
    for lid in fide.MONTHLY_WINDOW:
        df = fide.load(lid)[["id", "games"]]
        frames.append(df)
    g = pd.concat(frames).groupby("id")["games"].sum(min_count=1).rename("games_12m")
    return g.reset_index()
