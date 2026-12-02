"""Step 10 - build the game tables (data/processed, not committed).

* stafford_games.parquet: Stafford's 5% sample, standard games, with both
  players' sex, birth year and rating, and FIDE IDs for the sampled players.
* lichess_games.parquet: one row per broadcast game (FIDE IDs from 2023) with headers,
  time class, per-side move quality and clock use, and both players' sex,
  birth year and federation from our FIDE lists (joined on FIDE ID).

Checks written to results/tables:
  t20_stafford_sex_check.csv   Stafford's sex and birth year vs our FIDE lists
  t21_lichess_build.csv        games kept and dropped at each filter

Run:  uv run python analysis/10_build_games.py
"""

from concurrent.futures import ProcessPoolExecutor

import numpy as np
import pandas as pd

from chessgap import games, pgn
from chessgap.paths import PROCESSED, TABLES


def build_stafford():
    raw = games.RAW_STAFFORD
    g = pd.read_csv(raw / "games_fivepc.csv", index_col=0,
                    usecols=["Unnamed: 0", "GameID", "DayID", "EventID", "WhitePlayerID", "BlackPlayerID",
                             "WhiteScore", "FIDE_TCType", "DayDate", "wBirthYear", "bBirthYear",
                             "wGender", "bGender", "wElo", "bElo"],
                    parse_dates=["DayDate"])
    pl = pd.read_csv(raw / "players_fivepc.csv", index_col=0)
    code = pl.set_index("PlayerID")["FIDE_PlayerCode"]
    g["w_fide"] = g.WhitePlayerID.map(code).astype("Int64")
    g["b_fide"] = g.BlackPlayerID.map(code).astype("Int64")
    g["sampled_white"] = g.w_fide.notna()
    g["sampled_black"] = g.b_fide.notna()
    g = g[g.FIDE_TCType == "S"].drop(columns="FIDE_TCType")

    # Validate Stafford's sex and birth year against our lists for sampled players.
    players = games.player_table().set_index("id")
    chk = pl.merge(players[["sex", "born"]], left_on="FIDE_PlayerCode", right_index=True, how="left")
    out = pd.DataFrame({
        "sampled_players": [len(pl)],
        "found_in_our_lists": [chk.sex.notna().sum()],
        "sex_agrees": [(chk.sex == chk.Gender).sum()],
        "sex_disagrees": [(chk.sex.notna() & chk.Gender.notna() & (chk.sex != chk.Gender)).sum()],
        "sex_missing_in_stafford": [(chk.sex.notna() & chk.Gender.isna()).sum()],
        "women_listed_as_men_by_stafford": [((chk.sex == "F") & (chk.Gender == "M")).sum()],
        "born_agrees": [(chk.born.astype("float") == chk.BirthYear).sum()],
        "born_both_known": [(chk.born.notna() & chk.BirthYear.notna()).sum()],
    })
    out.to_csv(TABLES / "t20_stafford_sex_check.csv", index=False)
    print(out.T)
    g.to_parquet(PROCESSED / "stafford_games.parquet")
    print(f"stafford: {len(g):,} standard games, {g.sampled_white.sum() + g.sampled_black.sum():,} sampled sides")


def build_lichess():
    files = sorted(games.RAW_LICHESS.glob("lichess_db_broadcast_*.pgn.zst"))
    with ProcessPoolExecutor() as ex:
        parts = list(ex.map(pgn.parse_file, files))
    df = pd.DataFrame([r for part in parts for r in part])
    steps = [("parsed", len(df))]

    df = df[df.Variant.fillna("Standard").str.lower().isin(["standard", "from position"]) & df.FEN.isna()]
    steps.append(("standard variant, normal start", len(df)))
    df["score_w"] = games.score_of(df.Result)
    df = df[df.score_w.notna()]
    steps.append(("decisive or drawn result", len(df)))
    for side in ("White", "Black"):
        df[side + "FideId"] = pd.to_numeric(df[side + "FideId"].str.extract(r"(\d+)")[0], errors="coerce").astype("Int64")
        df[side + "Elo"] = pd.to_numeric(df[side + "Elo"], errors="coerce")
    df = df[df.WhiteFideId.notna() & df.BlackFideId.notna() & (df.WhiteFideId > 0) & (df.BlackFideId > 0)
            & (df.WhiteFideId != df.BlackFideId)]
    steps.append(("both FIDE IDs", len(df)))

    df["date"] = pd.to_datetime(df.Date.where(~df.Date.fillna("?").str.contains(r"\?"), df.UTCDate),
                                format="%Y.%m.%d", errors="coerce")
    df["date"] = df["date"].fillna(pd.to_datetime(df.UTCDate, format="%Y.%m.%d", errors="coerce"))
    df = df[df.date.notna() & df.plies.ge(2)]
    steps.append(("valid date, at least one move each", len(df)))

    # The same game is often relayed by several broadcasts: keep the copy with most evals.
    df = (df.sort_values("eval_share", ascending=False)
            .drop_duplicates(["WhiteFideId", "BlackFideId", "date", "moves_hash"]))
    steps.append(("after removing duplicate relays", len(df)))

    base_tc = df.TimeControl.map(games.base_seconds_from_tc)
    base_clk = df[["w_first_clock_s", "b_first_clock_s"]].max(axis=1)
    base_clk = base_clk.where(base_clk.between(30, 4 * 3600))
    df["base_s"] = base_tc.fillna(base_clk)
    df["time_class"] = df.base_s.map(games.time_class)

    players = games.player_table().set_index("id")
    for side, p in (("White", "w"), ("Black", "b")):
        info = players.reindex(df[side + "FideId"].astype("int64").values)
        df[p + "_sex"] = info["sex"].values
        df[p + "_born"] = info["born"].values
        df[p + "_fed"] = info["fed"].values
        df[p + "_age"] = df.date.dt.year - df[p + "_born"].astype("float")
    df = df[df.w_sex.notna() & df.b_sex.notna()]
    steps.append(("both players found in our FIDE lists", len(df)))
    df["pair"] = df.w_sex.astype(str) + df.b_sex.astype(str)

    df.drop(columns=["Site", "FEN", "Variant"]).to_parquet(PROCESSED / "lichess_games.parquet")
    pd.DataFrame(steps, columns=["step", "games"]).to_csv(TABLES / "t21_lichess_build.csv", index=False)
    print(pd.DataFrame(steps, columns=["step", "games"]).to_string(index=False))
    print(df.time_class.value_counts().to_string())
    print(df.pair.value_counts().to_string())


if __name__ == "__main__":
    build_stafford()
    build_lichess()
