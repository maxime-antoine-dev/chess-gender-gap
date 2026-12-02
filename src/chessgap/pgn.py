"""Stream Lichess broadcast PGN files and reduce each game to one row.

Lichess publishes every broadcast game monthly (database.lichess.org/#broadcasts,
CC BY-SA 4.0). Most games carry both players' FIDE IDs in the headers, and many
carry a server-side engine evaluation and the clock after every move as PGN
comments: ``1. e4 { [%eval 0.23] [%clk 1:59:41] }``.

We keep the headers we need and compute, for each side, move-quality and
time-use measures. Definitions (also in docs/methods.md, "Game data"):

* Evaluations are White-perspective pawns; mate scores become +/-10 pawns.
  Evaluations are clipped to +/-10 pawns before any loss is computed.
* Win probability (Lichess formula): W(cp) = 50 + 50 * (2 / (1 + exp(-0.00368208 * cp)) - 1).
* A move's win-probability loss is W(before) - W(after) from the mover's side,
  floored at 0; centipawn loss likewise, in centipawns.
* Move accuracy (Lichess formula): 103.1668 * exp(-0.04354 * wpl) - 3.1669, in [0, 100].
* Inaccuracy, mistake, blunder: win-probability loss of at least 5, 10 and 15
  points (Lichess's 0.1 / 0.2 / 0.3 thresholds on the [-1, 1] winning-chances scale).
* Time trouble: a move started with under 5 minutes on the mover's clock (the
  clock after the mover's previous move; increments are not added back).
  ``acc_pressure`` / ``acc_calm`` = accuracy on non-decided moves after move 10
  started under / over 5 minutes, including moves under 60 seconds.
* Scored moves exclude the first 10 moves of each side (opening preparation),
  positions already decided before the move (|eval| > 3 pawns), moves without
  an evaluation before and after, and moves started with under 60 seconds on
  the mover's clock when clocks are recorded.
"""

from __future__ import annotations

import hashlib
import math
import re
import subprocess
from pathlib import Path

HEADER_RE = re.compile(r'^\[(\w+) "(.*)"\]\s*$')
TOKEN_RE = re.compile(r"\{[^}]*\}|\(|\)|\d+\.(?:\.\.)?|\$\d+|[^\s{}()]+")
EVAL_RE = re.compile(r"\[%eval\s+(#?-?[\d.]+)")
CLK_RE = re.compile(r"\[%clk\s+(\d+):(\d+):(\d+(?:\.\d+)?)")
RESULTS = {"1-0", "0-1", "1/2-1/2", "*"}

KEEP_HEADERS = [
    "Event", "Site", "Date", "Round", "White", "Black", "Result",
    "WhiteElo", "BlackElo", "WhiteTitle", "BlackTitle", "WhiteFideId", "BlackFideId",
    "WhiteTeam", "BlackTeam", "TimeControl", "Variant", "UTCDate", "Termination",
    "BroadcastName", "BroadcastURL", "GameURL", "FEN",
]

OPENING_PLIES = 20     # skip each side's first 10 moves
DECIDED_CP = 300       # skip moves played in positions beyond +/-3 pawns
LOW_CLOCK_S = 60       # skip moves started with under a minute
PRESSURE_S = 300       # "time trouble": a move started with under 5 minutes
CLIP_CP = 1000


def win_pct(cp: float) -> float:
    return 50.0 + 50.0 * (2.0 / (1.0 + math.exp(-0.00368208 * cp)) - 1.0)


def move_accuracy(wpl: float) -> float:
    return min(100.0, max(0.0, 103.1668 * math.exp(-0.04354 * wpl) - 3.1669))


def _eval_cp(tok: str) -> float:
    if tok.startswith("#"):
        return CLIP_CP if not tok.startswith("#-") else -CLIP_CP
    return max(-CLIP_CP, min(CLIP_CP, float(tok) * 100.0))


def parse_movetext(text: str):
    """Return SAN moves, evals (cp, White view, or None) and clocks (s or None) per ply."""
    sans, evals, clocks = [], [], []
    depth = 0
    for tok in TOKEN_RE.findall(text):
        if tok == "(":
            depth += 1
            continue
        if tok == ")":
            depth = max(0, depth - 1)
            continue
        if depth:
            continue
        if tok.startswith("{"):
            if sans:
                m = EVAL_RE.search(tok)
                if m:
                    evals[-1] = _eval_cp(m.group(1))
                c = CLK_RE.search(tok)
                if c:
                    clocks[-1] = int(c.group(1)) * 3600 + int(c.group(2)) * 60 + float(c.group(3))
            continue
        if tok in RESULTS:
            break
        if tok[0].isdigit() and tok.endswith(".") or tok.startswith("$"):
            continue
        tok = tok.rstrip("!?")  # Lichess appends ?!, ? and ?? to moves its analysis flags
        if not tok:
            continue
        sans.append(tok)
        evals.append(None)
        clocks.append(None)
    return sans, evals, clocks


def side_stats(evals, clocks, side: int) -> dict:
    """Move-quality and clock measures for one side (0 = White, 1 = Black)."""
    sign = 1.0 if side == 0 else -1.0
    n = len(evals)
    scored = cpl_sum = wpl_sum = acc_sum = 0.0
    inacc = mist = blund = 0
    low_clock_moves = tt5_moves = moves_made = clocked_moves = 0
    first_tt5_move = None
    press_n = press_acc = calm_n = calm_acc = 0.0
    own_clock_prev = None
    first_clock = None
    clock_after = {20: None, 30: None, 40: None}  # own clock after own move k
    for i in range(side, n, 2):
        move_no = i // 2 + 1
        moves_made += 1
        clk_before = own_clock_prev
        if clocks[i] is not None:
            if first_clock is None:
                first_clock = clocks[i]
            if move_no in clock_after:
                clock_after[move_no] = clocks[i]
            own_clock_prev = clocks[i]
        if clk_before is not None:
            clocked_moves += 1
            if clk_before < LOW_CLOCK_S:
                low_clock_moves += 1
            if clk_before < PRESSURE_S:
                tt5_moves += 1
                if first_tt5_move is None:
                    first_tt5_move = move_no
        if i < OPENING_PLIES:
            continue
        before = evals[i - 1] if i >= 1 else None
        after = evals[i]
        if before is None or after is None:
            continue
        if abs(before) > DECIDED_CP:
            continue
        b, a = sign * before, sign * after
        if clk_before is not None:  # accuracy with and without time pressure (all clocked moves)
            acc_i = move_accuracy(max(0.0, win_pct(b) - win_pct(a)))
            if clk_before < PRESSURE_S:
                press_n += 1
                press_acc += acc_i
            else:
                calm_n += 1
                calm_acc += acc_i
        if clk_before is not None and clk_before < LOW_CLOCK_S:
            continue
        cpl = max(0.0, b - a)
        wpl = max(0.0, win_pct(b) - win_pct(a))
        scored += 1
        cpl_sum += cpl
        wpl_sum += wpl
        acc_sum += move_accuracy(wpl)
        if wpl >= 15:
            blund += 1
        elif wpl >= 10:
            mist += 1
        elif wpl >= 5:
            inacc += 1
    out = {
        "moves_scored": int(scored),
        "acpl": cpl_sum / scored if scored else math.nan,
        "wpl": wpl_sum / scored if scored else math.nan,
        "accuracy": acc_sum / scored if scored else math.nan,
        "inaccuracies": inacc,
        "mistakes": mist,
        "blunders": blund,
        "first_clock_s": first_clock if first_clock is not None else math.nan,
        "clock_after_20_s": clock_after[20] if clock_after[20] is not None else math.nan,
        "clock_after_30_s": clock_after[30] if clock_after[30] is not None else math.nan,
        "clock_after_40_s": clock_after[40] if clock_after[40] is not None else math.nan,
        "moves_made": moves_made,
        "clocked_moves": clocked_moves,
        "low_clock_moves": low_clock_moves,
        "tt5_moves": tt5_moves,
        "first_tt5_move": first_tt5_move if first_tt5_move is not None else math.nan,
        "acc_pressure": press_acc / press_n if press_n else math.nan,
        "n_pressure": int(press_n),
        "acc_calm": calm_acc / calm_n if calm_n else math.nan,
        "n_calm": int(calm_n),
    }
    return out


def iter_games(path: Path):
    """Yield (headers, movetext) for every game in a .pgn.zst file."""
    proc = subprocess.Popen(["zstd", "-dcq", str(path)], stdout=subprocess.PIPE, text=True,
                            encoding="utf-8", errors="replace", bufsize=1 << 20)
    headers: dict[str, str] = {}
    moves: list[str] = []
    for line in proc.stdout:
        if line.startswith("["):
            if moves:
                yield headers, " ".join(moves)
                headers, moves = {}, []
            m = HEADER_RE.match(line)
            if m:
                headers[m.group(1)] = m.group(2)
        elif line.strip():
            moves.append(line.strip())
    if headers:
        yield headers, " ".join(moves)
    proc.wait()


def game_row(headers: dict, movetext: str) -> dict:
    sans, evals, clocks = parse_movetext(movetext)
    row = {k: headers.get(k) for k in KEEP_HEADERS}
    n = len(sans)
    row["plies"] = n
    row["eval_share"] = (sum(e is not None for e in evals) / n) if n else 0.0
    row["clock_share"] = (sum(c is not None for c in clocks) / n) if n else 0.0
    row["moves_hash"] = hashlib.blake2b(" ".join(sans).encode(), digest_size=8).hexdigest()
    for side, prefix in ((0, "w_"), (1, "b_")):
        for k, v in side_stats(evals, clocks, side).items():
            row[prefix + k] = v
    return row


def parse_file(path: Path) -> list[dict]:
    rows = []
    for headers, movetext in iter_games(path):
        row = game_row(headers, movetext)
        row["source_file"] = path.name
        rows.append(row)
    return rows
