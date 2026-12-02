# Data sources

Every number in the article's data sections comes from one source: the official FIDE
standard rating lists. This page says exactly which files, where they come from, what they
contain, what is wrong with them, and how this repository deals with it.

## 1. FIDE standard rating lists (primary data)

| Item | Value |
| --- | --- |
| Publisher | FIDE (Fédération Internationale des Échecs), Rating Administration |
| Landing page | <https://ratings.fide.com/download_lists.phtml> |
| File URL pattern | `https://ratings.fide.com/download/{file}`; names in [`fide-list-formats.md`](fide-list-formats.md) |
| Files used | 37 (listed with checksums in [`../data/manifest.csv`](../data/manifest.csv)) |
| Retrieved | 2026-11-30 (UTC times per file in the manifest) |
| Terms | Publicly downloadable without registration. Redistribution terms are not stated, so the raw files are **not** redistributed here |
| Personal data | Names, federation, sex, birth year, titles of every rated player, many of them minors. Only aggregates are published |

### Which lists, and why

| Set | Lists | Used for |
| --- | --- | --- |
| Current cross-section | November 2026 | Headline facts, distributions, participation model, decomposition, federations |
| Annual panel | January of every year, 2001 to 2026 (26 lists) | Time series, participation over time, entry, dropout |
| Twelve-month window | December 2025 to November 2026 (12 monthly lists) | Rated games played in one year |

January is used for the panel because it is the only month with a list in every year since
2001 (FIDE published quarterly lists until 2008, every two months until mid-2012 and monthly
since).

### Fields used

| Field | Meaning | Notes |
| --- | --- | --- |
| ID | FIDE ID, stable across lists | Used to link a player across lists |
| Sex | `M` / `F` | Explicit column since September 2012; before that only the `w` flag (see defects) |
| Fed | Federation (3-letter code) | `FID` marks players under the FIDE flag |
| Rating | Standard rating on that list | Rows with rating 0 (no published rating) are dropped |
| Games | Rated standard games in the rating period of that list | Summed over 12 monthly lists to get games per year |
| Birth year | Year of birth | Given as `dd.mm.yy` in 2002-2005 lists, as a year afterwards; missing in 2001 |
| Flag | `i` inactive, `w` woman, `wi` inactive woman | Inactive = no rated game for one year (FIDE Handbook B.02, 7.2.2) |
| Titles | GM, IM, FM, CM and women's titles WGM, WIM, WFM, WCM | Lowercase codes in legacy files (`g`, `wg`, ...) |

### Known defects and how they are handled

1. **Missing women's flags in legacy lists.** Before September 2012 sex is coded only by the
   `w` flag, and the flag is missing for many women who entered in those years. In the
   January 2007 and 2008 lists 1,210 players coded as men are coded as women in every later
   list (about 20% of all women in those lists). The repository gives each FIDE ID one
   *canonical sex*: the sex in the most recent list that contains the ID. IDs that appear
   only in legacy lists are women if any legacy list flags them. The number of corrections
   per list is in [`../results/tables/t00_sex_corrections.csv`](../results/tables/t00_sex_corrections.csv).
2. **The rating floor changed five times.** The lowest published rating, read from the lists
   themselves, was 2000 (2001-2002), 1800 (2003-2004), 1600 (2005), about 1400 (2006-2009),
   1200 (2010-2012), 1000 (2013-2024) and 1400 again from 2025 (column `min_rating_active`
   in [`../results/tables/list_summary.csv`](../results/tables/list_summary.csv)). A lower
   floor adds many low-rated players and changes every whole-distribution statistic. Every
   time comparison is therefore also run on players rated 2000+, a pool whose definition
   never changes.
3. **The January 2002 list omits most inactive players** and uses an undocumented flag `n`
   (4,891 rows). It holds 29,283 players against 36,978 a year earlier. Active-player
   statistics are unaffected; all-player counts for 2002 are not comparable.
4. **One file has no header.** `jan04frl.zip` starts directly with data rows. The legacy
   parser does not rely on headers (see [`fide-list-formats.md`](fide-list-formats.md)).
5. **Stale header label.** `jan11frl.zip` labels its rating column `Nov10`. The ratings are
   those of January 2011 (Carlsen 2814, his January 2011 rating, against 2802 in November 2010).
6. **COVID-19.** Over-the-board play stopped for much of 2020 and 2021, so many players
   became inactive without leaving chess. Dropout windows covering those years are excluded.
7. **Two-digit birth years** (2002-2005 lists) are read as 20yy when that makes the player at
   least 4 years old on the list date, otherwise 19yy.

## 2. Published figures used for comparison (not re-computed)

| Figure | Source | Use |
| --- | --- | --- |
| German players 2007: 113,386 men, 7,013 women; mean 1461, s.d. 342; expected vs real top-100 gap 341 vs 353 (96%) | Bilalić et al. (2009), sections 2-3 and appendix A, read from the authors' repository copy (<https://eprints.maths.manchester.ac.uk/1225/>) | Replication test of our implementation of their formula (`tests/test_participation.py`) |
| FIDE rating regulations: inactivity after one year without games, K-factors, initial rating at least 1400 | FIDE Handbook B.02 applied from 1 March 2024 (<https://handbook.fide.com/chapter/B022024>) | Definitions in `docs/methods.md` |
| Rating floor 1000 before 2024 | FIDE Handbook B.02 effective 1 July 2017 (<https://handbook.fide.com/chapter/B022017>) | Cross-check of defect 2 |
| One-off adjustment of 0.40 x (2000 - R) for players under 2000 | FIDE news item 2784, 5 December 2023 (a proposal; adopted text not located) | Context only; not used in any computation |

## 3. Data sources considered and not used

| Source | Why not |
| --- | --- |
| OlimpBase historical FIDE lists (<https://olimpbase.org/Elo/summary.html>) | Pre-2001 lists in another format; a deliberate follow-up |
| US Chess database (Chabris & Glickman 2006; Li et al. 2025) | Not public; access on request from the authors |
| Lichess open database (<https://database.lichess.org>) | Records no gender, so it cannot measure a gender gap |
| FIDE tournament reports, TWIC, ChessBase Mega Database | Game-level data from 2016 on; not collected yet (see section 4) |
| Hugging Face copy of the Lichess broadcasts (`coryvegan/tournament-chess-games`) | A conversion of the same Lichess files that stops in November 2025; we use the originals |

## 4. Game-level data (not committed: personal data)

Downloaded by `analysis/09_fetch_games.py`; sizes and SHA-256 in `data/games_manifest.csv`.

| Source | Content | Licence |
| --- | --- | --- |
| Stafford (2018), OSF project <https://osf.io/aeksv>, folder `data/` | `games_fivepc.csv`: all 553,441 standard games of a 5% random sample of the 167,593 players in his analysis (Jan 2008 to Aug 2015), with both players' sex, birth year and rating. `players_fivepc.csv`: the 8,379 sampled players with FIDE IDs. `Fdiffs.csv`: residual against women and against men for every woman in the full data | No licence stated on the project; cited as Stafford (2018) |
| Lichess broadcast database <https://database.lichess.org/#broadcasts> | Monthly PGN files of every relayed over-the-board game since January 2020: 1,299,343 games to November 2026. Both FIDE IDs appear from 2023. Most games carry a server engine evaluation and the clock after each move | CC BY-SA 4.0 |

The full "Sonas 92" file behind Stafford (2018), 9.7 million games, is not public "for
commercial reasons" (Stafford 2018, p. 3). The 5% file is a sample of players, not of games:
every game of a sampled player is included.

Checks (`results/tables/t20_stafford_sex_check.csv`): 8,372 of the 8,379 sampled FIDE IDs are
in our lists. Sex agrees for 8,335; 13 disagree (10 women listed as men in Stafford's file,
the legacy-list problem described above) and the rest have no sex in his file. Birth year
agrees for 8,100 of 8,124.

