# FIDE list file formats, 2001 to 2026

Observed on the files downloaded on 2026-11-30. Each zip holds one fixed-width text file,
Latin-1 encoded, with CRLF line ends; legacy files may end with a `0x1A` byte.

## File names

| Lists | Name | Example |
| --- | --- | --- |
| Up to August 2012 | `{mon}{yy}frl.zip` | `jan12frl.zip` |
| From September 2012 | `standard_{mon}{yy}frl.zip` | `standard_nov26frl.zip` |

## Layout 1: legacy (2001 to August 2012)

Headers change almost every year (`ID_NUMBER NAME TITLE COUNTRY JAN01 GAMES FLAG`,
`ID number Name Title Fed Jan06 Games Born Flag`, `ID number Name TitlFed Jan07 GamesBorn Flag`)
and `jan04frl.zip` has no header at all. Column offsets also move. Sample rows (names replaced):

```
   1000001  Alpha, Anna                       wm     SWE     2300    0   wi      (2001)
 1000004  Delta, Dirk                           DEN  2108    0  26.06.85       (2004, no header)
 1000007  Eta, Elena                        wf  COL  1946   11  1990  w        (2012)
```

The parser therefore ignores the header and matches each row with a regular expression
anchored on the federation code, rating and games count (`chessgap.fide.LEGACY_ROW`).
Titles are restricted to FIDE's legacy codes (`g` GM, `m` IM, `f` FM, `c` CM, `wg` WGM,
`wm` WIM, `wf` WFM, `wc` WCM), so a short word at the end of a name is never read as a title.
Sex is the `w` in the flag; `i` marks inactivity. The parser reads more than 99.9% of rows in
every legacy file; the rest are header lines and rows without a rating.

## Layout 2: standard (September 2012 onward)

```
ID Number      Name                                                         Fed Sex Tit  WTit OTit           FOA NOV26 Gms K  B-day Flag
```

Fixed columns announced by the header. `Sex` is explicit; `Tit`, `WTit` and `OTit` hold the
open, women's and other titles; `K` is the K-factor; `B-day` is the birth year. The `FOA`
column (FIDE Online Arena title) appears from 2017. The parser reads column offsets from each
file's own header and rejects the file if fewer than 99.5% of rows have a valid federation
code and rating, so a layout change fails loudly instead of shifting values.

## Checks

`tests/test_fide.py` runs the parser on synthetic rows in each layout, including the
header-less file, two-digit birth years, lowercase federation codes and unrated rows.
`results/tables/list_summary.csv` gives, for every list, the number of players, women,
active players, the lowest rating and the share of rows with a birth year.
