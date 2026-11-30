"""Repository paths, resolved from this file so scripts run from any directory."""

from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
DATA = ROOT / "data"
RAW_FIDE = DATA / "raw" / "fide"
PROCESSED = DATA / "processed"
MANIFEST = DATA / "manifest.csv"
RESULTS = ROOT / "results"
TABLES = RESULTS / "tables"
FIGURES = RESULTS / "figures"

for _p in (RAW_FIDE, PROCESSED, TABLES, FIGURES):
    _p.mkdir(parents=True, exist_ok=True)
