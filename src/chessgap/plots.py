"""Shared figure style.

Colors are slots 1-3 of a categorical palette validated for colour-vision
deficiency (all pairs, light surface): men = blue, women = orange, a third
series = aqua; model expectations are drawn in neutral grey. Orange and aqua
sit below 3:1 contrast on white, so every figure labels its series directly
and every figure has a CSV table next to it in ``results/tables``.
"""

from __future__ import annotations

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

from .paths import FIGURES  # noqa: E402

MEN = "#257de0"
WOMEN = "#f47230"
THIRD = "#00b894"
EXPECTED = "#8c8c8c"
TEXT = "#191919"
TEXT_2 = "#666666"
GRID = "#e6e6e6"

plt.rcParams.update(
    {
        "figure.dpi": 110,
        "savefig.dpi": 220,
        "font.size": 10,
        "axes.edgecolor": TEXT_2,
        "axes.labelcolor": TEXT,
        "axes.titlesize": 11,
        "axes.titleweight": "bold",
        "axes.titlelocation": "left",
        "axes.spines.top": False,
        "axes.spines.right": False,
        "axes.grid": True,
        "axes.axisbelow": True,
        "grid.color": GRID,
        "grid.linewidth": 0.8,
        "xtick.color": TEXT_2,
        "ytick.color": TEXT_2,
        "lines.linewidth": 2,
        "legend.frameon": False,
    }
)


def save(fig, name: str) -> None:
    """Write ``results/figures/<name>.png`` and ``.pdf``."""
    fig.tight_layout()
    for ext in ("png", "pdf"):
        fig.savefig(FIGURES / f"{name}.{ext}", bbox_inches="tight")
    plt.close(fig)


def source_note(ax, text: str) -> None:
    ax.annotate(
        text, xy=(0, 0), xycoords="figure fraction", xytext=(6, 4),
        textcoords="offset points", fontsize=7.5, color=TEXT_2, va="bottom",
    )
