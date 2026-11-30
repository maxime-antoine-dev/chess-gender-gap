"""Step 1 - download every FIDE list the analysis uses and record checksums.

Writes ``data/raw/fide/*.zip`` (not committed: redistribution of the raw
lists is FIDE's to grant) and ``data/manifest.csv`` (committed), which pins
the exact bytes analysed via SHA-256.

Run:  uv run python analysis/01_fetch_data.py
"""

from chessgap import fide

if __name__ == "__main__":
    lists = fide.all_lists()
    print(f"{len(lists)} lists: {lists[0].label} .. {lists[-1].label}")
    fide.fetch(lists)
