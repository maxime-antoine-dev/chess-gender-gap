# chess-gender-gap

Reproducible computations for the article

> **Can the Gender Gap in Chess Be Explained by Numbers? A Statistical and Social Analysis of FIDE Ratings**
> Maxime Antoine (2026, draft)

Every number, table and figure in the article's data sections comes from the code in this
repository, run on the official FIDE standard rating lists. Anyone can rebuild them from
scratch with one command.

---

## Contents

| Path | What it holds |
| --- | --- |
| [`analysis/`](analysis) | The pipeline, as numbered scripts run in order (`01_fetch_data.py` to `15_within_woman.py`) |
| [`src/chessgap/`](src/chessgap) | The library: FIDE list download and parsing, the participation model, the player panel, Elo helpers |
| [`tests/`](tests) | Unit tests: parsers on all three FIDE file layouts, estimators checked against published values |
| [`results/tables/`](results/tables) | Every table in the article, as CSV (aggregates only) |
| [`results/figures/`](results/figures) | Every figure, as PNG and PDF |
| [`data/manifest.csv`](data/manifest.csv) | The 37 FIDE files analyzed, with URL, size, retrieval time and SHA-256 checksum |
| [`data/games_manifest.csv`](data/games_manifest.csv) | The game files (Stafford's OSF sample, Lichess broadcasts), with URL, size, retrieval time and SHA-256 checksum |
| [`docs/data-sources.md`](docs/data-sources.md) | Where each piece of data comes from, its terms and its known defects |
| [`docs/methods.md`](docs/methods.md) | Every computation, its definition and its caveats |
| [`docs/literature.md`](docs/literature.md) | The scientific articles each computation replicates, extends or tests |
| [`docs/fide-list-formats.md`](docs/fide-list-formats.md) | The three layouts of FIDE list files, 2001 to 2026 |
| [`references.bib`](references.bib) | BibTeX for every cited work (DOIs checked against Crossref) |
| [`CITATION.cff`](CITATION.cff) | How to cite this repository |

## Reproduce

Requirements: [uv](https://docs.astral.sh/uv/) (it installs Python 3.12 and the pinned
dependencies from `uv.lock`), about 300 MB of disk space for the raw lists, and an internet
connection for the first step.

```bash
make all     # download the 37 FIDE lists, parse them, run every analysis (about 3 minutes after download)
make test    # unit tests
```

Or step by step:

```bash
uv run python analysis/01_fetch_data.py       # download + verify checksums against data/manifest.csv
uv run python analysis/02_build_datasets.py   # parse; per-list summary and sex-coding corrections
uv run python analysis/03_descriptive.py      # headline facts, distributions, age bands, 2001-2026 series
uv run python analysis/04_participation.py    # participation model: 3 estimators, robustness, time series
uv run python analysis/05_decomposition.py    # stratified model: age, activity, federation
uv run python analysis/06_federations.py      # country-level test of the participation hypothesis
uv run python analysis/07_pipeline.py         # games played, entry, dropout
uv run python analysis/08_fact_checks.py      # facts quoted in the article's text, recomputed
```

Game-level tests (women's results against their ratings), about 2 GB of downloads:

```bash
make games       # 09 fetch, 10 build, 11 tests, 13 regression to the mean, 14 matched games and time trouble, 15 same woman
make stockfish   # 12: our own Stockfish 19 evaluation of 30,000 games (about 2.5 hours, resumable)
```

The fetch step stops if a file on the FIDE server no longer matches the checksum in
`data/manifest.csv`, so a silent republication cannot change the results. All random draws use
a fixed seed (`20261130`), so the permutation results are identical on every run.

## Main results (November 2026 list, active players)

| Quantity | Value | Table |
| --- | --- | --- |
| Women among rated players / among active players | 11.1% / 10.8% | `t01_headline` |
| Best man / best woman | 2823 / 2596 (gap 227) | `t01_headline` |
| Top-10 average, men / women | 2776.5 / 2542.6 (gap 233.9) | `t01_headline` |
| Women in the open top 100 | 0 (best woman ranks 160th among active players) | `t01_headline` |
| Share of the top-10 gap expected from participation alone (permutation) | 39% (expected 91 points, 95% null range 43 to 135) | `t07` |
| Same, normal approximation of Bilalić et al. (2009) | 58% | `t07` |
| Bilalić et al.'s German result (96%) recomputed with exact normal order statistics | 83% | `t15` |
| Same, players rated 2000+ only | 58% | `t08` |
| Same, adding age, activity and federation strata | 34% | `t10` |
| Share explained among players rated 2000+, 2001 to 2026 | stable between 53% and 61% | `t09` |
| Federations where the top-10 gap exceeds the participation range (p < 0.05) | 60 of 75 | `t11` |
| Rated games per year, women vs men at equal rating and age | 13% more for women | `t12b` |
| Odds of dropout, women vs men: raw / at equal age, rating and year | 1.18 / 0.90 | `t14b` |

In short: participation explains a large part of the gap at the top, but well under half of
the top-10 gap and about half of the top-100 gap. Age, games played and country do not
explain the rest. The rest of this README and `docs/methods.md` say exactly how each number
is computed.

## Data

The analysis uses the official FIDE standard rating lists (January lists 2001 to 2026, every
monthly list from December 2025 to November 2026). See
[`docs/data-sources.md`](docs/data-sources.md).

**The raw lists are not redistributed here.** They contain names and birth years of private
individuals, many of them minors, and FIDE's terms for redistribution are not stated. The
fetch script downloads them from FIDE, and the manifest pins their exact content. The
repository publishes aggregates only. Game-level data (Stafford's 5% FIDE sample on OSF, 2008-2015, and Lichess
broadcast games, 2023-2026) are not redistributed either: the fetch script downloads them and
`data/games_manifest.csv` pins their content. The one exception is the top-10 table
(`t01b_top10_by_sex.csv`), which names professional players whose ratings FIDE publishes
on its website.

## Known gaps

Deliberate gaps, each a decision rather than an oversight:

- **Game-level analysis is a first pass** (steps 09 to 15, tables `t20` to `t35`). Women's
  score against men of equal rating and age, the same woman against both sexes, regression to
  the mean, time trouble and engine-measured move quality are done. Rating change after
  leaving the women's circuit (Test 2) is not possible: it needs each woman's complete event
  history, which neither source provides. The pool test (women-only events) is unresolved.
- **No data before 2001.** FIDE's server starts in 2001. OlimpBase has older lists in a
  format that needs its own parser.
- **Dropout uses a proxy for results.** The panel sees rating changes, not individual
  losses, so "dropout after a losing streak" is tested with the rating change over the
  previous year.
- **Activity is endogenous.** Stronger players are invited to more events. The activity
  stratum is therefore an upper bound on what practice volume explains.
- **Unverified items** are listed in the article's notes file (outside this repository) and
  marked in `references.bib` (`note` fields).

## License

Code: MIT (see [`LICENSE`](LICENSE)). Tables, figures and documentation: CC BY 4.0. The
FIDE rating data remain FIDE's; this repository does not redistribute them.

## Citation

See [`CITATION.cff`](CITATION.cff). Please cite the article and this repository.
