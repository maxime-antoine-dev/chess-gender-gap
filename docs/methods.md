# Methods

Each computation, with its exact definition, the script and table that hold it, and its
caveats. References are in [`../references.bib`](../references.bib); the papers behind each
method are in [`literature.md`](literature.md).

## 0. Populations

| Term | Definition |
| --- | --- |
| Player | A row with a published standard rating on a FIDE list |
| Active player | A player FIDE does not flag inactive. FIDE flags a player inactive after one year without a rated game (Handbook B.02, 7.2.2) |
| Woman / man | Canonical sex of the FIDE ID (see `docs/data-sources.md`, defect 1). "Girls" and "boys" in the article mean players under 20 |
| Age | List year minus birth year |
| Pool 2000+ | Active players rated 2000 or more. Its definition is unaffected by the floor changes of 2003-2025 |

Unless stated otherwise, results use active players on the November 2026 list.

## 1. Descriptive statistics (`03_descriptive.py`)

| Stat | Definition | Table |
| --- | --- | --- |
| Headline | Counts, best ratings, top-10 and top-100 means by sex, rank of the best woman, GM counts | `t01_headline` |
| Expected score | Elo expected score for a rating gap d: 1 / (1 + 10^(-d/400)) (Elo 1978) | `t01_headline` |
| Share by band | Share of women in rating bands (blueprint bands and 200-point bands) | `t02` |
| Distribution | Mean, s.d., percentiles by sex. Variance ratio F test and Brown-Forsythe test (Brown & Forsythe 1974) | `t03`, `t03b` |
| Age bands | Female share, mean gap and top-10 gap by age band (U12, 12-15, 16-19, 20-29, 30-49, 50+) | `t04` |
| Time series | The same quantities on every January list since 2001 | `t05` |

**Caveat.** The rating floor (1400 since 2025) truncates the bottom of both distributions and
truncates women's more, since more of them sit near it. Standard deviations and mean gaps are
therefore not comparable across floor regimes, and the variance comparison is descriptive
only. Top-end statistics (best player, top 10, top 100) are not affected by the floor.

## 2. The participation model (`04_participation.py`)

**Question.** If women and men were drawn from the same rating distribution and differed only
in number, what gap would we expect between the k-th best man and the k-th best woman?

**Share explained** (as in Bilalić et al. 2009): the expected gap averaged over the top-t
pairs, divided by the observed gap averaged over the same pairs, for t = 1, 10, 100.
Bilalić et al. report 341 / 353 = 96% for the top 100 German players.

Three estimators of the expected gap:

1. **Bilalić et al. (2009) approximation** (`participation.bilalic_expected`). Their
   appendix A: for n normal draws with mean mu and s.d. sigma,
   E[X(n,k)] ≈ (mu + c1 sigma) + c2 sigma · n! / ((n-k)! n^k) · (ln n − H(k−1)),
   with c1 = 1.25, c2 = 0.287 and H the harmonic number. mu and sigma are those of the pooled
   distribution (men and women together). Our implementation reproduces their published
   German figures (about 270 points for the best pair, about 440 for the 100th pair, mean 341),
   which is tested in `tests/test_participation.py`.
2. **Exact normal order statistics** (`participation.normal_expected`). Same assumption,
   without the approximation: numerical integration of the density of the k-th largest of n
   normal draws (David & Nagaraja 2003) on a grid of step 5e-4 in z. Tested against
   tabulated values (Harter 1961).
3. **Label permutation** (`participation.permutation_null`), the main estimator. The
   observed ratings are kept; the n_w "woman" labels are reassigned uniformly at random
   among all players; the top-k of each relabelled group is recorded. 10,000 relabellings
   for the main estimate, 2,000 for secondary analyses, seed 20261130. This drops the
   normality assumption, which matters because the rating distribution is truncated at the
   floor and skewed (see `fig2_distribution`).

   *Outputs.* The mean over relabellings is the expected gap. The 2.5% and 97.5% quantiles
   give the range of gaps that participation alone produces. The one-sided p-value is
   (b + 1) / (m + 1), where b counts relabellings with a gap at least as large as the observed
   one (Phipson & Smyth 2010).

   *Implementation.* Only the top of the distribution can reach a top-100 position, so each
   relabelling draws the first M positions of a random permutation, with M large enough that
   each sex almost surely has 100 members among them. A relabelling where that fails is
   completed to a full permutation, so the draw is exact. Tests compare it with full
   enumeration (6 players) and with brute-force permutations (5,000 players).

**Robustness** (`t08`): all listed players including inactive ones; pool 2000+; adults (20+);
juniors (under 20).

**Over time** (`t09`): the permutation on every January list since 2001, for all active
players and for the pool 2000+.

**Caveat: sampling noise at the very top.** Even when women are a random subset, the
observed top-1 and top-10 gaps vary a lot from one draw to another: in simulations the
top-10 share explained ranged from 0.86 to 1.40. This is why the article reports the null
range with each figure and puts more weight on the top-100 statistic.

## 3. Decomposition by strata (`05_decomposition.py`)

The permutation is repeated with labels reassigned only *within* strata, holding each
stratum's number of women at its observed value. The expected gap then answers: what gap
would remain if women differed from men only in their numbers within each stratum?

| Step | Strata |
| --- | --- |
| participation only | none |
| + age | 7 age bands (6 bands + unknown) |
| + age × activity | age band × games in 12 months (0, 1-9, 10-29, 30+) |
| + age × activity × federation | as above × federation (3,149 non-empty strata) |
| federation only | federation (208) |

Run on all active players and on the pool 2000+, 2,000 relabellings each (`t10`, `fig6`).

**Caveats.** (a) Activity partly follows from strength: strong players are invited to more
events. The activity step is an upper bound on what practice explains. (b) With thousands of
strata many contain few players, which narrows the null distribution; the expected value is
still unbiased.

## 4. Federations (`06_federations.py`)

For each federation with at least 50 active women and 50 active men (75 federations): female
share, observed top-10 gap, expected top-10 gap from a within-federation permutation (2,000
relabellings) and the residual. Associations between female share and gaps: Spearman rank
correlation, and weighted least squares with the number of active women as weights (`t11`,
`t11b`, `fig7`). This tests the claim of Howard (2014) that the gap does not shrink as the
national share of women rises.

## 5. The pipeline: games, entry, dropout (`07_pipeline.py`, `panel.py`)

**Games played** (`t12`, `t12b`). Rated standard games summed over the 12 monthly lists
December 2025 to November 2026, for players active in November 2026. Means and medians by sex
and 200-point rating band; OLS of log(1 + games) on a female indicator, then adding rating
band and age band (heteroskedasticity-robust HC1 errors).

**Entry** (`t13`). A player enters in year t when the FIDE ID first appears in a January list.
Lists keep inactive players, so a first appearance is a first rating. Entry is computed from
2004, so that each entrant has at least three earlier lists to be checked against. Reported
by year: share of women and girls among entrants, median entry age, mean entry rating, and
the boys-minus-girls entry gap among entrants under 16. The entry rating depends heavily on
the floor in force that year, so only within-year comparisons are meaningful.

**Dropout** (`t14`, `t14b`, `fig8`). A player active in January of year t drops out if not
active (inactive or absent) in January of t+1 and of t+2. Years t = 2004 to 2024, excluding
t = 2019, 2020, 2021 whose windows cover the COVID-19 suspension of over-the-board play:
1,699,132 player-years. Covariates: age band, 200-point rating band, year, and the rating
change over the previous year (a proxy for recent results: a player gains rating by scoring
above expectation). Models: logistic regressions estimated as binomial GLMs on covariate
cells (identical maximum-likelihood estimates to the player-year logit). Odds ratios with 95%
Wald intervals. Standard errors ignore the repeated observation of players and are too narrow;
with 1.7 million player-years this does not change any conclusion, but the intervals should
not be read literally.

## 6. Fact checks (`08_fact_checks.py`)

Facts quoted in the article's prose, recomputed from the lists (`t15`): Judit Polgar's rating
and rank on every January list, Hou Yifan's ranks, the open top-100 cutoff, the age structure
of the active population, Elo expected scores, and our implementation of the Bilalić et al.
(2009) formula on their published German inputs. The last check shows that exact normal order
statistics give an expected top-100 gap of 294 points on those inputs, against 341 with the
published approximation: a share explained of 83% instead of 96%. The approximation is
weakest for deep ranks in the smaller group (for the 100th-best of 7,013 it gives 1.769 s.d.
against 2.192 exact, confirmed by simulation in `tests/test_participation.py`).

## 7. Game-level tests (`09_fetch_games.py` to `15_within_woman.py`)

Status: first pass, 2026-12-01. Not yet used in the article.

**Data.** Stafford's 5% player sample of FIDE standard games, January 2008 to August 2015
(every game of 8,379 randomly drawn players, with both players' sex, birth year and rating,
and the sampled players' FIDE IDs), plus his per-woman summary for all women. Lichess
broadcast games with both FIDE IDs (2023 to 2026), joined to our lists for sex, birth year
and federation. Provenance in [`data-sources.md`](data-sources.md), section 4.

**Residual.** r = s - E, with s the result (1, 0.5, 0) and E the FIDE expected score for the
rating difference capped at 400 points. One row per player-game, from the player's side.
OLS of r on pairing dummies (woman v man, man v woman, woman v woman; man v man is the
baseline) plus a White dummy and dummy-coded controls: year, own rating (100-point bands),
rating difference (bands), and both players' ages (bands U12, 12-15, 16-19, 20-29, 30-49,
50-64, 65+; single years as a check). Within-player models demean by player; with player
fixed effects only the "against the other sex" terms are identified. Standard errors are
clustered by player.

**Women-only events.** Lichess: a broadcast in which every identified player is a woman (at
least 6 players). Stafford: an event in which every observed game of the sampled players is
woman v woman (at least 5 games). The pool test regresses a woman's residual against men in
open events on her share of games in women-only events (women with at least 10 games).

**Move quality.** Lichess games with an engine evaluation on at least 90% of moves and at
least 10 scored moves per side. Definitions (win probability, accuracy, scored moves) are in
`src/chessgap/pgn.py`. The Elo equivalent divides a coefficient by the slope of accuracy on
rating in men-v-men games rated 1800-2700.

**Not possible with these sources.** Test 2 (switchers from women-only to open events) needs
each woman's complete event history. Stafford's public file has it for only 5% of players,
and broadcasts cover only relayed events.

**Regression to the group mean (`13_regression_to_mean.py`).** Equal ratings need not mean
equal expected strength: a rating is a noisy measure, and the best estimate of a player's
strength is pulled toward the mean of her group (Kelley 1947). Estimator: for a player
active in the January list of year t, M = (R[t-h] + R[t+h]) / 2 - R[t]. A linear trend
cancels; noise in R[t] does not. The women-minus-men difference in M within cells of rating
band x age band x year is the differential shift (h = 2, t = 2010-2018 main; h = 1 and 3,
and the Stafford and Lichess eras, as checks; windows end before the March 2024 reform).
Rating errors persist, so M understates the shift; the Test 1 adjustment is therefore also
run with three times the estimate. Women's ratings are lowered by the shift for their age
band before E is recomputed.

**Matched games and time trouble (`14_matched_and_time.py`).** Matched: both players within
50 Elo points and 3 years; same-sex games reweighted to the mixed games' cells (average
rating band x average age band). Time trouble: a move started with under 5 minutes (or 1
minute) on the mover's clock; models as in Test 1, also within event (fixed time control).

**Stockfish check (`12_stockfish_check.py`).** 30,000 classical games with Lichess
evaluations (12,000 mixed, 9,000 per same-sex pairing, same-sex games weighted to the mixed
games' rating distribution), re-evaluated with Stockfish 19 at 20,000 nodes per position,
one thread, positions after plies 20 to 100. 20,000 nodes was chosen to finish in about
three hours on a MacBook M3 Pro; the Data plan's 1 million nodes would take about 150 hours.
Lichess's evaluations are restricted to the same plies for the comparison. Result
(2026-12-02, 148 minutes with 10 workers): evaluation correlation 0.974 over 1,842,034
positions, accuracy correlation 0.905 per player-game, and the Test 3 woman-v-man coefficient
-0.25 with Lichess's evaluations against -0.23 with ours on the same games
(`t27_stockfish_agreement`, `t28_stockfish_test3`).

**The same woman against women and against men (`15_within_woman.py`).** For each woman with
at least 5 games against each sex: her mean residual against men minus her mean residual
against women, averaged over women (each woman counts once). Raw residuals, then residuals
net of both players' ages, rating difference, rating level, colour and year, with those
effects estimated on men-v-men games only, so the women's own games do not shape the
correction. Checks: at least 10 games against each sex; the same difference within each
tournament where she met both sexes (weights = the harmonic mean of her two game counts
there); a split by the share of her games played against women; and the mirror for men
(against women minus against men).
