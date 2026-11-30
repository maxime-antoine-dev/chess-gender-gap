"""Step 2 - parse every downloaded list and write a per-list summary.

Parsed lists are cached as Parquet in ``data/processed/lists`` (not
committed: they hold names and birth years of private individuals).
The committed output is aggregate only:

* ``results/tables/list_summary.csv`` - per list: players, women, active
  players, active women, lowest published rating (the effective rating
  floor) and the share of rows with a birth year. Women are counted with
  the canonical sex (see ``fide.canonical_sex``).
* ``results/tables/t00_sex_corrections.csv`` - per list: players whose
  list-reported sex differs from their canonical sex.

Run:  uv run python analysis/02_build_datasets.py
"""

import pandas as pd

from chessgap import fide
from chessgap.paths import TABLES

if __name__ == "__main__":
    rows, corrections = [], []
    for lid in fide.all_lists():
        df = fide.load(lid)
        act = df[df["active"]]
        rows.append(
            {
                "list": lid.label,
                "players": len(df),
                "women": int((df["sex"] == "F").sum()),
                "active": len(act),
                "active_women": int((act["sex"] == "F").sum()),
                "share_women_all": round((df["sex"] == "F").mean(), 4),
                "share_women_active": round((act["sex"] == "F").mean(), 4),
                "min_rating_active": int(act["rating"].min()),
                "p01_rating_active": float(act["rating"].quantile(0.001)),
                "max_rating": int(df["rating"].max()),
                "share_with_birth_year": round(df["born"].notna().mean(), 4),
                "games_reported": bool(df["games"].notna().any()),
            }
        )
        listed = df["sex_list"].astype(str)
        canon = df["sex"].astype(str)
        corrections.append(
            {
                "list": lid.label,
                "players": len(df),
                "women_by_list_flag": int((listed == "F").sum()),
                "women_canonical": int((canon == "F").sum()),
                "listed_M_canonical_F": int(((listed == "M") & (canon == "F")).sum()),
                "listed_F_canonical_M": int(((listed == "F") & (canon == "M")).sum()),
            }
        )
        print(rows[-1]["list"], corrections[-1], flush=True)
    pd.DataFrame(rows).to_csv(TABLES / "list_summary.csv", index=False)
    pd.DataFrame(corrections).to_csv(TABLES / "t00_sex_corrections.csv", index=False)
