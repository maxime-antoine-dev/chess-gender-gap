"""Game-level data: Stafford's FIDE sample (2008-2015) and Lichess broadcasts (2023-2026).

Neither source is committed: both contain names, FIDE IDs and birth years of
private individuals. ``analysis/09_fetch_games.py`` downloads them into
``data/raw/`` and records checksums in ``data/games_manifest.csv``.

Sources
-------
* Stafford, T. (2018). Female chess players outperform expectations when playing
  men. *Psychological Science* 29(3), 429-436. Data and code: https://osf.io/aeksv.
  The full "Sonas 92" game file (9.7 million games, Jan 2008 - Aug 2015) is not
  public. The OSF project shares (a) every game played by a 5% random sample of
  players, with both players' sex, birth year and rating, and the sampled
  players' FIDE IDs; (b) per-woman summaries for all women (``Fdiffs.csv``).
* Lichess broadcast database: https://database.lichess.org/#broadcasts, monthly
  PGN files since 2020, CC BY-SA 4.0. Both players' FIDE IDs appear in the
  headers from 2023 on, so the usable sample starts in 2023.
"""

from __future__ import annotations

import re

import numpy as np
import pandas as pd

from . import fide
from .paths import DATA, PROCESSED

RAW_STAFFORD = DATA / "raw" / "stafford"
RAW_LICHESS = DATA / "raw" / "lichess"
GAMES_MANIFEST = DATA / "games_manifest.csv"

OSF_FILES = {  # file name -> OSF download id (project aeksv, folder data/)
    "games_fivepc.csv": "gx7nf",
    "players_fivepc.csv": "y75eg",
    "ip_fivepc.csv": "68d5a2e9bd79258773e8ccff",
    "Fdiffs.csv": "68d5a2e34978eb0666e8cc0c",
    "prop_fs.csv": "68d5a2e0f9d4e0fd67432d91",
}
OSF_URL = "https://osf.io/download/{}/"
LICHESS_LIST = "https://database.lichess.org/broadcast/list.txt"
LICHESS_SHA = "https://database.lichess.org/broadcast/sha256sums.txt"


# ---------------------------------------------------------------------------
# Players: sex, birth year and federation for every FIDE ID in our lists
# ---------------------------------------------------------------------------

def player_table() -> pd.DataFrame:
    """One row per FIDE ID: canonical sex, birth year (most frequent non-missing
    value across lists), latest federation, and first/last list year seen."""
    cache = PROCESSED / f"players.v{fide.PARSER_VERSION}.parquet"
    if cache.exists():
        return pd.read_parquet(cache)
    frames = []
    for lid in fide.all_lists():
        df = fide.load(lid)[["id", "born", "fed", "title", "wtitle"]].copy()
        df["order"] = lid.year * 100 + lid.month
        frames.append(df)
    long = pd.concat(frames, ignore_index=True)
    long["id"] = long["id"].astype("int64")
    born = (long.dropna(subset=["born"]).groupby(["id", "born"]).size()
            .reset_index(name="n").sort_values(["id", "n", "born"])
            .groupby("id").last()["born"])
    latest = long.sort_values("order").groupby("id").last()
    out = pd.DataFrame({
        "born": born,
        "fed": latest["fed"],
        "title": latest["title"],
        "wtitle": latest["wtitle"],
        "first_list": long.groupby("id")["order"].min() // 100,
        "last_list": long.groupby("id")["order"].max() // 100,
    })
    out["sex"] = fide.canonical_sex().reindex(out.index)
    out.index.name = "id"
    out = out.reset_index()
    out["born"] = out["born"].astype("Int64")
    out.to_parquet(cache)
    return out


def january_ratings(years) -> pd.DataFrame:
    """Long frame (id, year, rating, active) from the January lists."""
    frames = []
    for lid in fide.ANNUAL:
        if lid.year in years:
            df = fide.load(lid)[["id", "rating", "active"]].copy()
            df["year"] = lid.year
            frames.append(df)
    out = pd.concat(frames, ignore_index=True)
    out["id"] = out["id"].astype("int64")
    return out.drop_duplicates(["id", "year"])


# ---------------------------------------------------------------------------
# Time controls
# ---------------------------------------------------------------------------

def base_seconds_from_tc(tc: str | None) -> float:
    """Base time in seconds from the many TimeControl spellings in broadcasts
    ("5400+30", "90+30", "90'+30''", "25m+10s", "40/7200:3600", "3+2")."""
    if not tc or not isinstance(tc, str):
        return np.nan
    s = tc.strip().lower()
    m = re.match(r"(?:\d+/)?(\d+(?:\.\d+)?)\s*(h|m|min|'|s)?", s)
    if not m:
        return np.nan
    v, unit = float(m.group(1)), m.group(2)
    if unit == "h":
        return v * 3600
    if unit in ("m", "min", "'"):
        return v * 60
    if unit == "s":
        return v
    return v if v >= 600 else v * 60  # bare numbers: seconds if large, else minutes


def time_class(base_s: float) -> str:
    """FIDE-style class from the base time: classical >= 50 min, rapid 8-50, blitz < 8."""
    if not np.isfinite(base_s) or base_s <= 0:
        return "unknown"
    if base_s >= 3000:
        return "classical"
    if base_s >= 480:
        return "rapid"
    return "blitz"


# ---------------------------------------------------------------------------
# Elo
# ---------------------------------------------------------------------------

def expected(r: pd.Series, r_opp: pd.Series) -> pd.Series:
    return 1.0 / (1.0 + 10.0 ** ((r_opp - r) / 400.0))


def score_of(result: pd.Series) -> pd.Series:
    """White's score from a PGN result string."""
    return result.map({"1-0": 1.0, "0-1": 0.0, "1/2-1/2": 0.5})
