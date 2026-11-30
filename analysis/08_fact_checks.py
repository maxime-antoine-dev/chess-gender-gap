"""Step 8 - facts quoted in the article's text, recomputed from the lists.

Each row is one claim, the value found, and the list it comes from, so a
reader can check the prose against the data without rerunning everything.

Outputs: t15_fact_checks.csv
Run:  uv run python analysis/08_fact_checks.py
"""

import pandas as pd

from chessgap import elo, fide, participation as P
from chessgap.paths import TABLES

POLGAR_JUDIT = 700070  # FIDE ID
HOU_YIFAN = 8602980


def rank_among_active(df: pd.DataFrame, rating: float) -> int:
    act = df[df.active]
    return int((act.rating > rating).sum()) + 1


def player(df: pd.DataFrame, fide_id: int) -> pd.Series | None:
    row = df[df.id == fide_id]
    return None if row.empty else row.iloc[0]


if __name__ == "__main__":
    rows = []

    # Judit Polgar on every January list of her career.
    for lid in fide.ANNUAL:
        df = fide.load(lid)
        p = player(df, POLGAR_JUDIT)
        if p is None:
            continue
        rows.append({"claim": "Judit Polgar: rating and rank among active players", "list": lid.label,
                     "value": f"{int(p.rating)} / #{rank_among_active(df, p.rating)}" + ("" if p.active else " (inactive)")})

    cur = fide.load(fide.CURRENT)
    act = cur[cur.active].sort_values("rating", ascending=False)
    h = player(cur, HOU_YIFAN)
    facts = {
        "Best man (rating)": int(act[act.sex == "M"].rating.iloc[0]),
        "Hou Yifan: rating": int(h.rating),
        "Hou Yifan: rank among active players": rank_among_active(cur, h.rating),
        "Hou Yifan: rank among all listed players": int((cur.rating > h.rating).sum()) + 1,
        "Open top 100 cutoff (active)": int(act.rating.iloc[99]),
        "Women in the open top 100 (active)": int((act.iloc[:100].sex == "F").sum()),
        "Share of active players under 20, women": round(
            float(((fide.CURRENT.year - act.born) < 20)[act.sex == "F"].mean()), 3),
        "Share of active players under 20, men": round(
            float(((fide.CURRENT.year - act.born) < 20)[act.sex == "M"].mean()), 3),
        "Men per woman among active players": round(float((act.sex == "M").sum() / (act.sex == "F").sum()), 2),
        "Elo expected score for a 100-point gap": round(float(elo.expected_score(100)), 3),
        "Elo expected score for a 234-point gap": round(float(elo.expected_score(234)), 3),
    }
    for k, v in facts.items():
        rows.append({"claim": k, "list": fide.CURRENT.label, "value": v})

    # Our implementation of Bilalic et al. (2009) on their published German inputs.
    g = P.parametric_gaps(113_386, 7_013, 1461.0, 342.0, k_max=100)
    rows += [
        {"claim": "Bilalic et al. formula, German inputs: expected gap, best pair (paper: ~270)", "list": "Germany 2007",
         "value": round(float(g.bilalic_gap.iloc[0]), 1)},
        {"claim": "Bilalic et al. formula, German inputs: expected gap, 100th pair (paper: ~440)", "list": "Germany 2007",
         "value": round(float(g.bilalic_gap.iloc[99]), 1)},
        {"claim": "Bilalic et al. formula, German inputs: mean expected gap, top 100 (paper: 341)", "list": "Germany 2007",
         "value": round(float(g.bilalic_gap.mean()), 1)},
        {"claim": "Exact normal, German inputs: mean expected gap, top 100", "list": "Germany 2007",
         "value": round(float(g.normal_gap.mean()), 1)},
    ]

    t = pd.DataFrame(rows)
    t.to_csv(TABLES / "t15_fact_checks.csv", index=False)
    print(t.to_string(index=False))
