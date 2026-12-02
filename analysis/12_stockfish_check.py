"""Step 12 - check the Lichess server evaluations with our own Stockfish run.

Test 3 (move quality) uses the engine evaluations Lichess stores in broadcast
PGNs, computed on its servers at an unknown depth. Here we re-evaluate a sample
of the same games ourselves at a fixed node count and ask two questions:

1. How closely do the two sets of evaluations agree (per position, per move,
   per player-game)?
2. Do the pairing coefficients of Test 3 change when our evaluations replace
   Lichess's on the same games?

Sample: 30,000 classical games with Lichess evaluations on at least 90% of
moves, stratified by pairing (12,000 mixed, 9,000 woman v woman, 9,000 man v
man). Same-sex games are drawn with weights that match the mixed games'
distribution of average rating, so the three strata cover the same levels.

Engine: Stockfish 19, one thread and 64 MB hash per worker, a fixed number of
nodes per position (never a fixed time, so results do not depend on machine
load). Positions after White's 10th..Black's 50th move (plies 20 to 100) are
evaluated; the comparison restricts Lichess's evaluations to the same plies.

Subcommands:
  sample   draw the sample and extract its moves from the raw PGNs
  run      evaluate (resumable; appends to data/processed/stockfish/evals.jsonl)
  compare  agreement statistics and Test 3 on both evaluation sources

Run:  uv run python analysis/12_stockfish_check.py sample|run|compare [--nodes N] [--workers W] [--limit K]
"""

import argparse
import json
import os
import random
import shutil
import time
from concurrent.futures import ProcessPoolExecutor, as_completed
from pathlib import Path

import numpy as np
import pandas as pd

from chessgap import games, pgn
from chessgap.paths import PROCESSED, TABLES

OUT = PROCESSED / "stockfish"
SAMPLE = OUT / "sample.parquet"
EVALS = OUT / "evals.jsonl"
FIRST_PLY, LAST_PLY = 20, 100  # evaluate positions after ply 20 .. after ply 100
SEED = 20261201
N_MIXED, N_FF, N_MM = 12_000, 9_000, 9_000


# ---------------------------------------------------------------------------
# sample
# ---------------------------------------------------------------------------

def draw_sample():
    g = pd.read_parquet(PROCESSED / "lichess_games.parquet",
                        columns=["GameURL", "source_file", "pair", "time_class", "eval_share", "plies",
                                 "WhiteElo", "BlackElo"])
    g = g[(g.time_class == "classical") & (g.eval_share >= 0.9) & (g.plies >= 30) & g.GameURL.notna()
          & g.WhiteElo.between(1000, 2900) & g.BlackElo.between(1000, 2900)]
    g = g.drop_duplicates("GameURL")
    g["avg_band"] = ((g.WhiteElo + g.BlackElo) / 2 // 100).astype(int)
    rng = np.random.default_rng(SEED)
    mixed = g[g.pair.isin(["FM", "MF"])]
    mixed = mixed.sample(n=min(N_MIXED, len(mixed)), random_state=SEED)
    target = mixed.avg_band.value_counts(normalize=True)
    parts = [mixed]
    for pair, n in (("FF", N_FF), ("MM", N_MM)):
        pool = g[g.pair == pair]
        share = pool.avg_band.value_counts(normalize=True)
        w = pool.avg_band.map(target / share).fillna(0)
        parts.append(pool.sample(n=min(n, (w > 0).sum()), weights=w, random_state=SEED))
    s = pd.concat(parts)
    want = set(s.GameURL)

    moves = {}
    for f in sorted(s.source_file.unique()):
        for headers, movetext in pgn.iter_games(games.RAW_LICHESS / f):
            url = headers.get("GameURL")
            if url in want and url not in moves:
                moves[url] = movetext
    s["movetext"] = s.GameURL.map(moves)
    s = s[s.movetext.notna()]
    order = list(range(len(s)))
    random.Random(SEED).shuffle(order)  # random processing order: any prefix is a random subsample
    s = s.iloc[order].reset_index(drop=True)
    OUT.mkdir(parents=True, exist_ok=True)
    s.to_parquet(SAMPLE)
    print(s.pair.value_counts().to_string())


# ---------------------------------------------------------------------------
# run
# ---------------------------------------------------------------------------

class UCI:
    """Minimal UCI client over pipes. Stockfish exits by itself when stdin closes,
    so worker processes shut down cleanly (python-chess's engine thread did not)."""

    def __init__(self, path):
        import subprocess
        self.p = subprocess.Popen([path], stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True, bufsize=1)
        self.send("uci")
        self.wait_for("uciok")
        self.send("setoption name Threads value 1")
        self.send("setoption name Hash value 64")
        self.send("isready")
        self.wait_for("readyok")

    def send(self, cmd):
        self.p.stdin.write(cmd + "\n")
        self.p.stdin.flush()

    def wait_for(self, token):
        lines = []
        for line in self.p.stdout:
            lines.append(line)
            if line.startswith(token):
                return lines
        raise RuntimeError("engine closed")

    def score_cp(self, uci_moves, nodes, white_to_move):
        """Evaluation (White view, centipawns) of the position after ``uci_moves``."""
        self.send("position startpos moves " + " ".join(uci_moves))
        self.send(f"go nodes {nodes}")
        last = None
        for line in self.wait_for("bestmove"):
            if " score " in line and " bound" not in line:
                last = line
        toks = last.split()
        k = toks.index("score")
        kind, val = toks[k + 1], int(toks[k + 2])
        cp = val if kind == "cp" else (100_000 if val > 0 else -100_000)
        return cp if white_to_move else -cp


_engine = None


def _init(nodes):
    global _engine, _nodes
    _engine = UCI(shutil.which("stockfish"))
    _nodes = nodes


def _evaluate(url_movetext):
    import chess
    url, movetext = url_movetext
    sans, _, _ = pgn.parse_movetext(movetext)
    board = chess.Board()
    played, out = [], {}
    try:
        _engine.send("ucinewgame")
        for i, san in enumerate(sans[:LAST_PLY]):
            mv = board.parse_san(san)
            board.push(mv)
            played.append(mv.uci())
            ply = i + 1  # position after this many plies
            if ply < FIRST_PLY:
                continue
            if board.is_game_over():
                break
            cp = _engine.score_cp(played, _nodes, board.turn == chess.WHITE)
            out[ply] = max(-pgn.CLIP_CP, min(pgn.CLIP_CP, cp))
    except ValueError:
        return {"url": url, "error": "illegal or unparsable move", "evals": out}
    return {"url": url, "evals": out}


def run(nodes, workers, limit):
    s = pd.read_parquet(SAMPLE, columns=["GameURL", "movetext"])
    done = set()
    if EVALS.exists():
        with open(EVALS) as f:
            done = {json.loads(line)["url"] for line in f}
    todo = [(u, m) for u, m in zip(s.GameURL, s.movetext) if u not in done]
    if limit:
        todo = todo[:limit]
    print(f"{len(done):,} done, {len(todo):,} to do, {nodes:,} nodes, {workers} workers", flush=True)
    t0, n = time.time(), 0
    with open(EVALS, "a") as f, ProcessPoolExecutor(workers, initializer=_init, initargs=(nodes,)) as ex:
        futs = [ex.submit(_evaluate, x) for x in todo]
        for fut in as_completed(futs):
            r = fut.result()
            r["nodes"] = nodes
            f.write(json.dumps(r) + "\n")
            n += 1
            if n % 250 == 0:
                f.flush()
                el = time.time() - t0
                print(f"{n:,}/{len(todo):,} games, {el / 60:.1f} min, {n / el * 3600:,.0f} games/h", flush=True)


# ---------------------------------------------------------------------------
# compare
# ---------------------------------------------------------------------------

def compare():
    import statsmodels.api as sm

    s = pd.read_parquet(SAMPLE)
    ev = {}
    with open(EVALS) as f:
        for line in f:
            r = json.loads(line)
            if "error" not in r:
                ev[r["url"]] = {int(k): v for k, v in r["evals"].items()}
    nodes = json.loads(open(EVALS).readline())["nodes"]
    s = s[s.GameURL.isin(ev)]
    g = pd.read_parquet(PROCESSED / "lichess_games.parquet").drop_duplicates("GameURL").set_index("GameURL")

    pos_rows, side_rows = [], []
    for url, movetext in zip(s.GameURL, s.movetext):
        sans, li, clocks = pgn.parse_movetext(movetext)
        n = min(len(sans), LAST_PLY)
        ours = [None] * len(sans)
        lich = [None] * len(sans)
        for ply, cp in ev[url].items():  # position after `ply` plies = eval list index ply-1
            if ply - 1 < len(sans):
                ours[ply - 1] = cp
        for i in range(FIRST_PLY - 1, n):
            lich[i] = li[i]
            if ours[i] is not None and li[i] is not None:
                pos_rows.append((li[i], ours[i]))
        for side, p in ((0, "w"), (1, "b")):
            a = pgn.side_stats(lich, clocks, side)
            b = pgn.side_stats(ours, clocks, side)
            side_rows.append({"GameURL": url, "side": p, "acc_lichess": a["accuracy"], "acc_ours": b["accuracy"],
                              "wpl_lichess": a["wpl"], "wpl_ours": b["wpl"],
                              "n_lichess": a["moves_scored"], "n_ours": b["moves_scored"]})
    pos = pd.DataFrame(pos_rows, columns=["lichess_cp", "ours_cp"])
    sides = pd.DataFrame(side_rows)
    close = pos[(pos.lichess_cp.abs() <= 300) & (pos.ours_cp.abs() <= 300)]
    agree = pd.DataFrame([
        {"measure": "positions compared", "value": len(pos)},
        {"measure": "eval correlation, all positions", "value": pos.corr().iloc[0, 1]},
        {"measure": "eval correlation, both within 3 pawns", "value": close.corr().iloc[0, 1]},
        {"measure": "median absolute eval difference (cp), both within 3 pawns",
         "value": (close.lichess_cp - close.ours_cp).abs().median()},
        {"measure": "player-games compared", "value": int(sides[["acc_lichess", "acc_ours"]].notna().all(axis=1).sum())},
        {"measure": "accuracy correlation per player-game", "value": sides[["acc_lichess", "acc_ours"]].corr().iloc[0, 1]},
        {"measure": "mean accuracy, Lichess evals", "value": sides.acc_lichess.mean()},
        {"measure": "mean accuracy, our evals", "value": sides.acc_ours.mean()},
        {"measure": "nodes per position (ours)", "value": nodes},
    ])

    # Test 3 on the same player-games with each source.
    w = g.loc[sides.GameURL]
    is_w = (sides.side == "w").values
    d = pd.DataFrame({
        "pid": np.where(is_w, w.WhiteFideId, w.BlackFideId).astype("int64"),
        "sex": np.where(is_w, w.w_sex, w.b_sex), "opp_sex": np.where(is_w, w.b_sex, w.w_sex),
        "rating": np.where(is_w, w.WhiteElo, w.BlackElo).astype(float),
        "opp_rating": np.where(is_w, w.BlackElo, w.WhiteElo).astype(float),
        "age": np.where(is_w, w.w_age, w.b_age).astype(float), "opp_age": np.where(is_w, w.b_age, w.w_age).astype(float),
        "white": is_w.astype(float), "year": w.date.dt.year.values,
    })
    d = pd.concat([d.reset_index(drop=True), sides.reset_index(drop=True)], axis=1)
    d["pairing"] = np.where(d.sex == "F", "F", "M") + "v" + np.where(d.opp_sex == "F", "F", "M")
    terms = ["FvM", "MvF", "FvF"]
    for t in terms:
        d[t] = (d.pairing == t).astype(float)
    ctrl = pd.get_dummies(pd.DataFrame({
        "rb": pd.cut(d.rating, np.arange(1000, 3001, 100)), "ob": pd.cut(d.opp_rating, np.arange(1000, 3001, 100)),
        "ab": pd.cut(d.age, [0, 12, 16, 20, 30, 50, 65, 120], right=False),
        "oab": pd.cut(d.opp_age, [0, 12, 16, 20, 30, 50, 65, 120], right=False), "yr": d.year.astype(str)}),
        drop_first=True, dtype=float)
    rows = []
    for src in ("lichess", "ours"):
        y = d[f"acc_{src}"]
        keep = y.notna() & d.age.notna() & d.opp_age.notna() & (d[f"n_{src}"] >= 10)
        X = d.loc[keep, terms + ["white"]].join(ctrl[keep])
        X = sm.add_constant(X.loc[:, X.std() > 0])  # drop bands empty in this subsample
        m = sm.OLS(y[keep], X).fit(cov_type="cluster", cov_kwds={"groups": d.pid[keep]})
        mm = keep & (d.pairing == "MvM") & d.rating.between(1800, 2700)
        slope = sm.OLS(y[mm], sm.add_constant(d.loc[mm, ["rating"]])).fit().params["rating"]
        for t in terms:
            rows.append({"eval_source": src, "term": t, "coef": m.params[t], "ci_low": m.conf_int().loc[t, 0],
                         "ci_high": m.conf_int().loc[t, 1], "elo_equivalent": m.params[t] / slope,
                         "slope_per_elo": slope, "n_rows": int(m.nobs)})
    res = pd.DataFrame(rows)
    agree.to_csv(TABLES / "t27_stockfish_agreement.csv", index=False)
    res.to_csv(TABLES / "t28_stockfish_test3.csv", index=False)
    print(agree.to_string(index=False))
    print(res.round(4).to_string(index=False))


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", choices=["sample", "run", "compare"])
    ap.add_argument("--nodes", type=int, default=40_000)
    ap.add_argument("--workers", type=int, default=max(1, (os.cpu_count() or 2) - 2))
    ap.add_argument("--limit", type=int, default=0)
    a = ap.parse_args()
    {"sample": draw_sample, "run": lambda: run(a.nodes, a.workers, a.limit), "compare": compare}[a.cmd]()
