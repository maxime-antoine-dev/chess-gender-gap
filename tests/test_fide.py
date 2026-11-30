import zipfile

import pytest

from chessgap import fide
from chessgap.elo import diff_for_score, expected_score

# Synthetic rows in the three layouts found on the FIDE server (names invented).
LEGACY_2001 = """  ID_NUMBER NAME                             TITLE COUNTRY JAN01 GAMES FLAG
   1000001  Alpha, Anna                       wm     SWE     2300    0   wi
   1000002  Beta, Bruno                       m      DEN     2374   18
   1000003  Gamma, Carla                             NED     2117    4   w
"""

LEGACY_2004_NO_HEADER = """ 1000004  Delta, Dirk                           DEN  2108    0  26.06.85
 1000005  Epsilon, Eva                      wg  HUN  2470   12  01.03.02  w
 1000006  Zeta, Zoran                       g   SRB  2601    9  31.07.73  i
"""

LEGACY_2012 = """ID number Name                              TitlFed  Jan12 GamesBorn  Flag
 1000007  Eta, Elena                        wf  Col  1946   11  1990  w
 1000008  Theta, Tom                            ENG     0    0  1932
 1000009  Iota, Ivan                        g   NOR  2835   17  1990
"""

STANDARD = (
    "ID Number      Name                                                         Fed Sex Tit  WTit OTit           FOA NOV26 Gms K  B-day Flag\n"
    "1000010        Kappa, Kim                                                   CHN F   GM   WGM  FA                 2596  0   10 1994  w   \n"
    "1000011        Lambda, Leo                                                  NOR M   GM                           2823  3   10 1990      \n"
    "1000012        Mu, Mia                                                      NED F                                1733  0   40 1990  wi  \n"
)


def _zip(tmp_path, name, text):
    p = tmp_path / name
    with zipfile.ZipFile(p, "w") as zf:
        zf.writestr(name.replace(".zip", ".txt"), text.replace("\n", "\r\n").encode("latin-1"))
    return p


def test_filenames_follow_the_server_convention():
    assert fide.ListId(2012, 8).filename == "aug12frl.zip"
    assert fide.ListId(2012, 9).filename == "standard_sep12frl.zip"
    assert fide.ListId(2026, 11).filename == "standard_nov26frl.zip"


def test_legacy_2001(tmp_path):
    df = fide.parse_list(_zip(tmp_path, "jan01frl.zip", LEGACY_2001), fide.ListId(2001, 1))
    assert list(df.sex) == ["F", "M", "F"]
    assert list(df.active) == [False, True, True]
    assert df.wtitle.iloc[0] == "WIM" and df.title.iloc[1] == "IM"
    assert list(df.rating) == [2300, 2374, 2117]


def test_legacy_without_header_and_two_digit_birth_years(tmp_path):
    df = fide.parse_list(_zip(tmp_path, "jan04frl.zip", LEGACY_2004_NO_HEADER), fide.ListId(2004, 1))
    assert len(df) == 3
    assert list(df.born) == [1985, 1902, 1973]  # 2002 would make a 2-year-old: read as 1902
    assert df.sex.tolist() == ["M", "F", "M"]
    assert df.active.tolist() == [True, True, False]


def test_two_digit_year_resolves_to_2000s_when_plausible(tmp_path):
    row = " 1000013  Nu, Nora                          wf  FRA  1850    3  01.03.95  w\n"
    row2 = " 1000014  Xi, Xavier                            FRA  1700    3  01.03.00\n"
    df = fide.parse_list(_zip(tmp_path, "jan05frl.zip", row + row2), fide.ListId(2005, 1))
    assert df.born.tolist() == [1995, 2000]  # a 5-year-old, not a 105-year-old


def test_legacy_birth_year_zero_means_unknown(tmp_path):
    # Layout of the October 2005 list: birth year written as "0".
    text = (
        "ID number Name                            Title Fed Oct05 Games Born Flag\n"
        "10204067  Omicron, Otto                         BAN  1960   10     0     \n"
        "  411744  Pi, Paula                             ENG  1862    0     0  w  \n"
    )
    df = fide.parse_list(_zip(tmp_path, "oct05frl.zip", text), fide.ListId(2005, 10))
    assert len(df) == 2
    assert df.born.isna().all()
    assert df.sex.tolist() == ["M", "F"]


def test_legacy_2012_drops_unrated_and_uppercases_federation(tmp_path):
    df = fide.parse_list(_zip(tmp_path, "jan12frl.zip", LEGACY_2012), fide.ListId(2012, 1))
    assert len(df) == 2  # the rating-0 row is dropped
    assert df.fed.tolist() == ["COL", "NOR"]
    assert df.title.tolist()[1] == "GM"


def test_standard_layout(tmp_path):
    df = fide.parse_list(_zip(tmp_path, "standard_nov26frl.zip", STANDARD), fide.ListId(2026, 11))
    assert df.sex.tolist() == ["F", "M", "F"]
    assert df.rating.tolist() == [2596, 2823, 1733]
    assert df.title.tolist()[:2] == ["GM", "GM"] and df.wtitle.iloc[0] == "WGM"
    assert df.k.tolist() == [10, 10, 40]
    assert df.active.tolist() == [True, True, False]
    assert df.born.tolist() == [1994, 1990, 1990]


def test_parser_rejects_a_garbled_file(tmp_path):
    garbled = STANDARD.splitlines()[0] + "\n" + "x" * 140 + "\n" + "y" * 140 + "\n"
    with pytest.raises(ValueError):
        fide.parse_list(_zip(tmp_path, "standard_nov26frl.zip", garbled))


def test_elo_expected_score():
    assert expected_score(0) == pytest.approx(0.5)
    assert expected_score(234) == pytest.approx(0.7936, abs=1e-4)
    assert diff_for_score(expected_score(227)) == pytest.approx(227)
