# Literature behind each computation

Which scientific work each computation replicates, extends or tests, and what was checked.
Full references with DOIs: [`../references.bib`](../references.bib) (keys in brackets).

**Status column.** *Read* = the method or figure was checked against the paper itself.
*Abstract* = checked against the abstract only. *Secondary* = taken from a secondary summary
or from the research notes behind the article; check the paper before relying on details.

## Computations and their sources

| Computation (script, table) | Builds on | What we take from it | Status |
| --- | --- | --- | --- |
| Participation model, normal approximation (`04`, `t07`) | Bilalić, Smallbone, McLeod & Gobet 2009 [`bilalic2009`] | The question, the share-explained ratio, the closed-form estimator (appendix A, c1 = 1.25, c2 = 0.287), the German benchmark (113,386 men, 7,013 women, 341 / 353 = 96%) | Read (authors' repository PDF) |
| Log-linear law for expected maxima | Charness & Gerchak 1996 [`charness1996`] | Origin of the participation-rate argument that Bilalić et al. build on | Secondary |
| Exact normal order statistics (`participation.normal_expected`) | David & Nagaraja 2003 [`david2003`]; Harter 1961 [`harter1961`] | Order-statistic density; tabulated values used in tests | Standard results |
| Non-parametric permutation (`participation.permutation_null`) | Knapp 2010 [`knapp2010`]; Phipson & Smyth 2010 [`phipson2010`] | Knapp's comment questions whether participation rates are sufficient; our estimator removes the normality assumption. P-value convention (b+1)/(m+1) | Knapp: title and record only (full text not accessible). Phipson & Smyth: standard |
| Constant pool 2000+ over time (`04`, `t09`) | Blueprint note on the rating floor | Floor changes distort whole-distribution comparisons | Read (floor read from the lists themselves) |
| Gap vs national female share (`06`, `t11`) | Howard 2014 [`howard2014jbs`, `howard2014paid`]; Howard 2005 [`howard2005`] | The counter-claim that the gap does not shrink as female participation rises (female shares 4.2% to 32.3% in his data) | Secondary |
| Participation does not fully explain the gap | Blanch, Aluja & Cornadó 2015 [`blanch2015`] | Practice and age controls in Spanish tournaments | Secondary |
| Entry and dropout (`07`, `t13`, `t14`) | Chabris & Glickman 2006 [`chabris2006`]; Li, Glickman & Chabris 2025 [`li2025`] | More boys at entry; boys start with a modest rating edge; girls drop out faster overall but similarly when matched on age and rating | Secondary (abstracts not accessible) |
| Games per year (`07`, `t12`) | Howard 2014 (ChessBase summary) | The claim that women play about one third as many rated games | Secondary |
| Dropout after poor results (`07`, `t14b`) | de Sousa & Hollard 2023 [`desousa2023`]; blueprint section 3c | A small score gap against men leads to less effort and more quitting | Secondary |
| Variance comparison (`03`, `t03b`) | Brown & Forsythe 1974 [`brown1974`]; Deary et al. 2003 [`deary2003`]; Chabris & Glickman 2006 | Robust variance test; greater male variability in IQ; no greater variability in US chess ratings | Brown & Forsythe: standard. Others: secondary |
| Elo expected score (`elo.py`) | Elo 1978 [`elo1978`]; Glickman 1995 [`glickman1995`] | Logistic expected-score formula | Standard |
| Definitions of activity, K-factor, floor | FIDE Handbook B.02 (2017, 2024) [`fide_b02_2017`, `fide_b02_2024`] | Inactivity after one year without games; initial ratings at least 1400 since March 2024; floor 1000 in 2017-2021 | Read |

## Cited in the article's discussion, not used in any computation

| Topic | References | Status |
| --- | --- | --- |
| Score against expectation by opponent sex | Stafford 2018 [`stafford2018`]; Smerdon et al. 2020 [`smerdon2020`] | Secondary |
| Errors and play against the opposite sex | Backus et al. 2023 [`backus2023`] | Secondary |
| Risk-taking | Gerdes & Gränsmark 2010 [`gerdes2010`] | Secondary |
| Time pressure | Dilmaghani 2020 [`dilmaghani2020`] | Secondary |
| Willingness to compete | Niederle & Vesterlund 2007 [`niederle2007`]; Gneezy, Leonard & List 2009 [`gneezy2009`]; Booth & Nolen 2012 [`booth2012`]; Buser, Niederle & Oosterbeek 2014 [`buser2014`] | Secondary |
| Cross-country participation paradox | Vishkin 2022 [`vishkin2022`]; Napp & Breda 2023 [`napp2023`]; Vishkin 2023 [`vishkin2023`] | Secondary |
| Cognitive ability and chess | Burgoyne et al. 2016 [`burgoyne2016`]; Deary et al. 2003 [`deary2003`] | Secondary |
| Reviews | Brancaccio & Gobet 2023 [`brancaccio2023`]; Chassy 2023 [`chassy2023`] | Title pages read |
| History of the queen | Yalom 2004 [`yalom2004`] | Secondary |
| Harassment and discrimination survey | FIDE Women in Chess survey 2026, via chess.com [`fide_survey2026`] | Secondary |

## Corrections to the article's research notes

Found while checking references against Crossref:

- The commentary on Vishkin (2022) is by **Napp & Breda** (2023), not Breda & Napp.
- The 2024 study of board games and autism is by **Cross, Belshaw, Piovesan & Atherton**
  (J. Autism Dev. Disord., doi:10.1007/s10803-024-06408-0), not "Atherton et al.". The
  article does not use it.
- Howard (2014) in the *Journal of Biosocial Science* is titled "Gender differences in
  intellectual performance persist at the limits of individual capabilities".
