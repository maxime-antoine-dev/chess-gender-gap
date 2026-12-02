"""Step 9 - download the game-level data (not committed: personal data).

* Stafford (2018) OSF files: 5% player sample of the "Sonas 92" FIDE games,
  2008-2015, with FIDE IDs for sampled players -> data/raw/stafford/
* Lichess broadcast PGNs, every month since 2020 -> data/raw/lichess/
  (checked against Lichess's published SHA-256 sums)

Every file's size and SHA-256 is recorded in data/games_manifest.csv (committed),
so later runs can tell whether a source changed.

Run:  uv run python analysis/09_fetch_games.py
"""

import csv
import hashlib
import subprocess
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

from chessgap.games import (GAMES_MANIFEST, LICHESS_LIST, LICHESS_SHA, OSF_FILES, OSF_URL,
                            RAW_LICHESS, RAW_STAFFORD)

UA = {"User-Agent": "chessgap-research/0.1"}


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def fetch_text(url: str) -> str:
    with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=60) as r:
        return r.read().decode()


def download(url: str, dest: Path) -> None:
    if dest.exists() and dest.stat().st_size > 0:
        return
    tmp = dest.with_suffix(dest.suffix + ".part")
    # --speed-limit/--speed-time abort a stalled transfer so --retry can start it again.
    subprocess.run(["curl", "-sSfL", "--retry", "8", "--retry-all-errors", "--speed-limit", "2000",
                    "--speed-time", "30", "-A", UA["User-Agent"], "-o", str(tmp), url], check=True)
    tmp.rename(dest)


def main():
    RAW_STAFFORD.mkdir(parents=True, exist_ok=True)
    RAW_LICHESS.mkdir(parents=True, exist_ok=True)
    rows = []
    now = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")

    for name, osf_id in OSF_FILES.items():
        dest = RAW_STAFFORD / name
        download(OSF_URL.format(osf_id), dest)
        rows.append(["stafford", name, OSF_URL.format(osf_id), dest.stat().st_size, sha256(dest), now])
        print(f"stafford  {name:24s} {dest.stat().st_size:>12,d} bytes")

    expected = {}
    for line in fetch_text(LICHESS_SHA).splitlines():
        parts = line.split()
        if len(parts) == 2:
            expected[parts[1]] = parts[0]
    for url in fetch_text(LICHESS_LIST).split():
        name = url.rsplit("/", 1)[-1]
        dest = RAW_LICHESS / name
        download(url, dest)
        digest = sha256(dest)
        if name in expected and digest != expected[name]:
            raise SystemExit(f"checksum mismatch for {name}: delete it and rerun")
        rows.append(["lichess", name, url, dest.stat().st_size, digest, now])
    print(f"lichess   {sum(r[0] == 'lichess' for r in rows)} monthly files, checksums verified")

    with open(GAMES_MANIFEST, "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["source", "file", "url", "bytes", "sha256", "retrieved_utc"])
        w.writerows(sorted(rows))


if __name__ == "__main__":
    main()
