"""Official FIDE standard rating lists: catalogue, download and parsing.

Source
------
FIDE Rating Administration, archived monthly lists at
https://ratings.fide.com/download_lists.phtml. Each archive holds one
fixed-width text file with one row per rated player.

File naming (observed on the FIDE server, November 2026):

* up to the August 2012 list:  ``{mon}{yy}frl.zip``           e.g. ``jan12frl.zip``
* from the September 2012 list: ``standard_{mon}{yy}frl.zip``  e.g. ``standard_jan13frl.zip``

Three layouts occur (see ``docs/fide-list-formats.md``):

* **legacy** (2001 - Aug 2012): no sex column; sex is coded in the flag
  (``w`` = woman, ``wi`` = inactive woman, ``i`` = inactive man).
  Titles are lowercase codes (``g`` GM, ``wg`` WGM, ``m`` IM, ...).
* **standard** (Sep 2012 onward): explicit ``Sex`` column (``M``/``F``),
  separate open, women's and other titles, K-factor and birth year.
* **standard + FOA** (recent lists): adds the FIDE Online Arena title column.

The parser reads column positions from each file's own header line, so a
layout change shows up as a parsing error rather than silently shifted values.
"""

from __future__ import annotations

import csv
import hashlib
import io
import re
import time
import urllib.error
import urllib.request
import zipfile
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
import pandas as pd

from .paths import MANIFEST, RAW_FIDE

BASE_URL = "https://ratings.fide.com/download/"
MONTHS = ["jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec"]
USER_AGENT = "chessgap-research-fetcher/0.1 (+reproducibility script)"

# ---------------------------------------------------------------------------
# Catalogue
# ---------------------------------------------------------------------------


@dataclass(frozen=True, order=True)
class ListId:
    """One FIDE standard rating list, identified by its publication month."""

    year: int
    month: int  # 1..12

    @property
    def filename(self) -> str:
        mon, yy = MONTHS[self.month - 1], f"{self.year % 100:02d}"
        if (self.year, self.month) < (2012, 9):
            return f"{mon}{yy}frl.zip"
        return f"standard_{mon}{yy}frl.zip"

    @property
    def url(self) -> str:
        return BASE_URL + self.filename

    @property
    def label(self) -> str:
        return f"{self.year}-{self.month:02d}"

    @property
    def date(self) -> pd.Timestamp:
        return pd.Timestamp(year=self.year, month=self.month, day=1)

    def path(self, root: Path = RAW_FIDE) -> Path:
        return root / self.filename


# The list analysed as "today" in the article.
CURRENT = ListId(2026, 11)

# One list per year for the long panel. January lists exist for every year
# since 2001 (quarterly lists 2001-2008, bimonthly 2009-2012, monthly since).
ANNUAL = [ListId(y, 1) for y in range(2001, 2027)]

# Twelve consecutive monthly lists ending with CURRENT, used to count rated
# games played in one year (each list reports games rated in that period).
MONTHLY_WINDOW = [ListId(2025, 12)] + [ListId(2026, m) for m in range(1, 12)]


def all_lists() -> list[ListId]:
    return sorted(set(ANNUAL) | set(MONTHLY_WINDOW) | {CURRENT})


# ---------------------------------------------------------------------------
# Download, with integrity checks and a checksum manifest
# ---------------------------------------------------------------------------

MANIFEST_FIELDS = ["file", "list", "url", "bytes", "sha256", "retrieved_utc"]


def _sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def _valid_zip(path: Path) -> bool:
    if not path.exists() or not zipfile.is_zipfile(path):
        return False
    try:
        with zipfile.ZipFile(path) as zf:
            return zf.testzip() is None and len(zf.namelist()) == 1
    except zipfile.BadZipFile:
        return False


def read_manifest(path: Path = MANIFEST) -> dict[str, dict]:
    if not path.exists():
        return {}
    with path.open(newline="") as fh:
        return {row["file"]: row for row in csv.DictReader(fh)}


def write_manifest(rows: dict[str, dict], path: Path = MANIFEST) -> None:
    with path.open("w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=MANIFEST_FIELDS)
        w.writeheader()
        for key in sorted(rows, key=lambda k: rows[k]["list"]):
            w.writerow({f: rows[key][f] for f in MANIFEST_FIELDS})


def download(lid: ListId, retries: int = 8, timeout: int = 180) -> Path:
    """Download one list to ``data/raw/fide`` unless a valid copy exists.

    The FIDE server sometimes drops connections mid-transfer, so every
    download is written to a ``.part`` file, checked as a complete zip, and
    only then moved into place.
    """
    dest = lid.path()
    if _valid_zip(dest):
        return dest
    part = dest.with_suffix(".zip.part")
    last_err: Exception | None = None
    for attempt in range(1, retries + 1):
        try:
            req = urllib.request.Request(lid.url, headers={"User-Agent": USER_AGENT})
            with urllib.request.urlopen(req, timeout=timeout) as resp, part.open("wb") as fh:
                while chunk := resp.read(1 << 16):
                    fh.write(chunk)
            if _valid_zip(part):
                part.replace(dest)
                return dest
            last_err = RuntimeError("incomplete or invalid zip")
        except (urllib.error.URLError, TimeoutError, ConnectionError, OSError) as err:
            last_err = err
        time.sleep(min(60, 2**attempt))
    part.unlink(missing_ok=True)
    raise RuntimeError(f"could not download {lid.url}: {last_err}")


def fetch(lists: list[ListId], manifest_path: Path = MANIFEST) -> dict[str, dict]:
    """Download ``lists`` and record or verify their checksums in the manifest.

    A file already in the manifest must match its recorded SHA-256; a mismatch
    means FIDE republished the file, and the script stops instead of silently
    analysing different data.
    """
    manifest = read_manifest(manifest_path)
    for lid in lists:
        path = download(lid)
        digest = _sha256(path)
        known = manifest.get(lid.filename)
        if known and known["sha256"] != digest:
            raise RuntimeError(
                f"{lid.filename}: checksum {digest} differs from manifest {known['sha256']}"
            )
        if not known:
            manifest[lid.filename] = {
                "file": lid.filename,
                "list": lid.label,
                "url": lid.url,
                "bytes": path.stat().st_size,
                "sha256": digest,
                "retrieved_utc": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
            }
            write_manifest(manifest, manifest_path)
        print(f"ok  {lid.label}  {lid.filename}  {digest[:12]}", flush=True)
    return manifest


# ---------------------------------------------------------------------------
# Parsing
# ---------------------------------------------------------------------------

# Legacy layout (2001 - Aug 2012). Header spellings and column offsets change
# from year to year and one file (jan04) has no header at all, so rows are
# matched by a regular expression anchored on the federation code, rating and
# games count. Titles are restricted to FIDE's legacy codes so that a short
# lowercase word at the end of a name is never read as a title.
LEGACY_ROW = re.compile(
    r"^\s*(?P<id>\d{3,10})\s+(?P<name>.+?)\s+"
    r"(?:(?P<title>wg|wm|wf|wc|g|m|f|c)\s+)?"
    r"(?P<fed>[A-Za-z]{3})\s+(?P<rating>\d{1,4})\s+(?P<games>\d{1,3})"
    r"(?:\s+(?P<born>\d{1,2}\.\d{1,2}\.\d{2}|\d{1,4}|\.\s*\.))?"  # "0" = unknown (e.g. Oct 2005)
    r"(?:\s+(?P<flag>[a-zA-Z]{1,3}))?\s*$"
)
_LEGACY_TITLES = {
    "g": "GM", "m": "IM", "f": "FM", "c": "CM",
    "wg": "WGM", "wm": "WIM", "wf": "WFM", "wc": "WCM",
}

# Standard layout (Sep 2012 onward): fixed columns announced by the header.
_STANDARD_LABELS = {
    "id": r"ID Number",
    "name": r"\bName\b",
    "fed": r"\bFed\b",
    "sex": r"\bSex\b",
    "title": r"\bTit\b",
    "wtitle": r"\bWTit\b",
    "otitle": r"\bOTit\b",
    "foa": r"\bFOA\b",
    "rating": r"\b(?:" + "|".join(MONTHS) + r")\d{2}\b",
    "games": r"\bGms\b",
    "k": r"\bK\b",
    "born": r"\bB-day\b",
    "flag": r"\bFlag\b",
}

#: bump when parsing changes, so cached Parquet files are rebuilt
PARSER_VERSION = 4

#: share of non-empty rows a parser must read, or the file is rejected
MIN_PARSED_SHARE = 0.995


def _read_lines(path: Path) -> list[str]:
    with zipfile.ZipFile(path) as zf:
        raw = zf.read(zf.namelist()[0])
    text = raw.decode("latin-1").replace("\x1a", "")
    return [l for l in text.replace("\r\n", "\n").replace("\r", "\n").split("\n") if l.strip()]


def _parse_legacy(lines: list[str], list_year: int | None = None) -> pd.DataFrame:
    rows = [m.groupdict() for l in lines if (m := LEGACY_ROW.match(l))]
    # The header line (when present) is the only line expected not to match.
    if len(rows) < MIN_PARSED_SHARE * (len(lines) - 1):
        raise ValueError(f"legacy parser read only {len(rows)} of {len(lines)} rows")
    df = pd.DataFrame(rows)
    flag = df["flag"].fillna("").str.lower()
    title = df["title"].fillna("").map(_LEGACY_TITLES).fillna("")
    is_w_title = title.str.startswith("W")
    born = df["born"].fillna("")
    # Birth dates appear as "dd.mm.yy" (2002-2005) or as a year (2006 onward).
    yy = born.str.extract(r"^\d{1,2}\.\d{1,2}\.(\d{2})$")[0]
    year4 = born.str.extract(r"^(\d{4})$")[0]
    born_year = pd.to_numeric(year4, errors="coerce")
    two_digit = pd.to_numeric(yy, errors="coerce")
    # A two-digit year is 20yy when that leaves the player at least 4 years
    # old on the list date, otherwise 19yy.
    ref = list_year if list_year is not None else 2005
    century = np.where(2000 + two_digit <= ref - 4, 2000, 1900)
    born_year = born_year.fillna(pd.Series(century + two_digit, index=born_year.index))
    return pd.DataFrame(
        {
            "id": df["id"],
            "name": df["name"].str.strip(),
            "fed": df["fed"],
            "sex": np.where(flag.str.contains("w"), "F", "M"),
            "title": title.where(~is_w_title, ""),
            "wtitle": title.where(is_w_title, ""),
            "rating": df["rating"],
            "games": df["games"],
            "k": pd.NA,
            "born": born_year,
            "flag": flag,
        }
    )


def _parse_standard(lines: list[str]) -> pd.DataFrame:
    header = lines[0]
    starts = {}
    for col, pat in _STANDARD_LABELS.items():
        m = re.search(pat, header, flags=re.IGNORECASE if col == "rating" else 0)
        if m:
            starts[col] = m.start()
    for required in ("id", "name", "fed", "sex", "rating", "games", "born", "flag"):
        if required not in starts:
            raise ValueError(f"column {required!r} not found in header {header!r}")
    ordered = sorted(starts.items(), key=lambda kv: kv[1])
    width = max(len(l) for l in lines)
    spans = [
        (col, s, ordered[i + 1][1] if i + 1 < len(ordered) else width)
        for i, (col, s) in enumerate(ordered)
    ]
    body = lines[1:]
    df = pd.DataFrame({c: [l[s:e].strip() for l in body] for c, s, e in spans})
    ok = df["fed"].str.fullmatch(r"[A-Z]{3}") & df["rating"].str.fullmatch(r"\d{3,4}")
    if ok.mean() < MIN_PARSED_SHARE:
        raise ValueError(f"standard parser: only {ok.mean():.4f} of rows look valid")
    df = df[ok]
    flag = df["flag"].str.lower()
    sex = df["sex"].str.upper()
    # FIDE's flag also marks women ("w"/"wi"); use it where the sex cell is empty.
    sex = sex.where(sex.isin(["M", "F"]), np.where(flag.str.contains("w"), "F", "M"))
    return pd.DataFrame(
        {
            "id": df["id"],
            "name": df["name"],
            "fed": df["fed"],
            "sex": sex,
            "title": df.get("title", ""),
            "wtitle": df.get("wtitle", ""),
            "rating": df["rating"],
            "games": df["games"],
            "k": df.get("k", pd.NA),
            "born": df["born"],
            "flag": flag,
        }
    )


def parse_list(path: Path, lid: ListId | None = None) -> pd.DataFrame:
    """Parse one FIDE standard list into a tidy frame (one row per player).

    Output columns: ``id, name, fed, sex, title, wtitle, rating, games, k,
    born, flag, active, list_date``. ``sex`` is ``"F"``/``"M"``; ``active``
    is ``False`` when FIDE flags the player inactive (flag contains ``i``).
    Rows with a rating of 0 (no published rating) are dropped.
    """
    lines = _read_lines(path)
    legacy = not re.search(r"ID Number\s+Name", lines[0])
    df = _parse_legacy(lines, lid.year if lid else None) if legacy else _parse_standard(lines)

    out = pd.DataFrame(
        {
            "id": pd.to_numeric(df["id"], errors="coerce").astype("Int64"),
            "name": df["name"].astype(str),
            "fed": df["fed"].str.upper(),
            "sex": pd.Categorical(df["sex"], categories=["F", "M"]),
            "title": pd.Series(df["title"]).replace("", pd.NA),
            "wtitle": pd.Series(df["wtitle"]).replace("", pd.NA),
            "rating": pd.to_numeric(df["rating"], errors="coerce").astype("Int64"),
            "games": pd.to_numeric(df["games"], errors="coerce").astype("Int64"),
            "k": pd.to_numeric(pd.Series(df["k"]), errors="coerce").astype("Int64"),
            "born": pd.to_numeric(pd.Series(df["born"]), errors="coerce").astype("Int64"),
            "flag": df["flag"].astype(str),
        }
    )
    out["active"] = ~out["flag"].str.contains("i")
    # Birth year 0 / implausible values mean "unknown".
    out.loc[(out["born"] < 1900) | (out["born"] > 2026), "born"] = pd.NA
    out = out[out["rating"].fillna(0) > 0].dropna(subset=["id"])
    if lid is not None:
        out["list_date"] = lid.date
        out.loc[out["born"] > lid.year, "born"] = pd.NA
    return out.reset_index(drop=True)


def _load_parsed(lid: ListId, cache_dir: Path | None = None) -> pd.DataFrame:
    """Parse a downloaded list, caching the result as Parquet (not committed)."""
    from .paths import PROCESSED

    cache_dir = cache_dir or PROCESSED / "lists"
    cache_dir.mkdir(parents=True, exist_ok=True)
    cache = cache_dir / f"{lid.label}.v{PARSER_VERSION}.parquet"
    if cache.exists() and cache.stat().st_mtime >= lid.path().stat().st_mtime:
        return pd.read_parquet(cache)
    df = parse_list(lid.path(), lid)
    df.to_parquet(cache, index=False)
    return df


# First list with an explicit Sex column.
FIRST_STANDARD = ListId(2012, 9)


def canonical_sex() -> pd.Series:
    """One sex per FIDE ID, used for every list.

    Legacy lists (before September 2012) carry sex only through the "w" flag,
    and that flag is missing for many women who entered in those years: in the
    January 2007 and 2008 lists about 1,200 players flagged as men are listed
    as women in every later list (see results/tables/t00_sex_corrections.csv).
    The canonical sex is therefore the sex recorded in the most recent list
    that contains the ID; IDs that appear only in legacy lists are women if any
    legacy list flags them "w".
    """
    from .paths import PROCESSED

    cache = PROCESSED / f"canonical_sex.v{PARSER_VERSION}.parquet"
    lists = all_lists()
    newest_raw = max(l.path().stat().st_mtime for l in lists)
    if cache.exists() and cache.stat().st_mtime >= newest_raw:
        return pd.read_parquet(cache)["sex"]
    frames = [
        _load_parsed(l)[["id", "sex"]].assign(order=i, legacy=l < FIRST_STANDARD)
        for i, l in enumerate(lists)
    ]
    long = pd.concat(frames, ignore_index=True)
    long["sex"] = long["sex"].astype(str)
    std = long[~long.legacy].sort_values("order").groupby("id")["sex"].last()
    leg = long[long.legacy & ~long["id"].isin(std.index)]
    leg_sex = leg.groupby("id")["sex"].agg(lambda x: "F" if (x == "F").any() else "M")
    out = pd.concat([std, leg_sex]).rename("sex")
    out.index = out.index.astype("int64")
    out.to_frame().to_parquet(cache)
    return out


def load(lid: ListId, canonical: bool = True) -> pd.DataFrame:
    """A parsed list. With ``canonical`` (default), ``sex`` is replaced by the
    canonical sex of each ID and the list's own value is kept as ``sex_list``."""
    df = _load_parsed(lid)
    if not canonical:
        return df
    sex = canonical_sex()
    df = df.rename(columns={"sex": "sex_list"})
    mapped = df["id"].astype("int64").map(sex)
    df["sex"] = pd.Categorical(mapped.fillna(df["sex_list"].astype(str)), categories=["F", "M"])
    return df
