from src.application import user_bet_clv_service as clv

MK = {
    "matchWinner": {"p1": 1.5, "p2": 2.5, "home": 2.0, "draw": 3.3, "away": 3.8},
    "set1Winner": {"p1": 1.7, "p2": 2.2},
    "oneSet": {"p1": {"yes": 1.2, "no": 4.0}, "p2": {"yes": 2.4, "no": 1.5}},
    "setBetting": {"2:0": 2.5, "0:2": 3.1},
    "numberOfSets": {"2": 1.8, "3": 2.0},
    "btts": {"yes": 1.9, "no": 1.9},
}
LINES = {
    "set1TotalGames": {"book": "X", "lines": {"8.5": {"over": 1.9, "under": 1.9}}},
    "totalGames": {"book": "X", "lines": {"22.5": {"over": 2.05, "under": 1.8}}},
}
EXTRAS = {
    "doubleChance": {"1X": 1.2, "X2": 1.5, "12": 1.4},
    "goals": {"2.5": {"over": 1.9, "under": 1.9}, "1.5": {"over": 1.2, "under": 4.0}},
    "firstHalf": {"1.5": {"over": 2.4, "under": 1.55}},
    "secondHalf": {"1.5": {"over": 2.0, "under": 1.8}},
    "corners": {"9.5": {"over": 1.95, "under": 1.85}},
}


def test_tennis_markets_are_repriced_exactly():
    assert clv.closing_odds_for_leg("partido", {"side": "p1"}, MK, LINES) == 1.5
    assert clv.closing_odds_for_leg("set1", {"side": "p2"}, MK, LINES) == 2.2
    assert clv.closing_odds_for_leg("unSet", {"side": "p2"}, MK, LINES) == 2.4
    assert clv.closing_odds_for_leg("sinCeder", {"side": "p1"}, MK, LINES) == 2.5
    assert clv.closing_odds_for_leg("sinCeder", {"side": "p2"}, MK, LINES) == 3.1
    assert clv.closing_odds_for_leg("sets", {"sets": "corridos"}, MK, LINES) == 1.8
    assert clv.closing_odds_for_leg("sets", {"sets": "largo"}, MK, LINES) == 2.0


def test_games_markets_need_the_exact_line():
    assert clv.closing_odds_for_leg("gamesSet", {"set": 1, "line": 8.5, "pick": "mas"}, MK, LINES) == 1.9
    assert clv.closing_odds_for_leg("gamesSet", {"set": "ultimo", "line": 9.5, "pick": "mas"}, MK, LINES) is None
    assert clv.closing_odds_for_leg("gamesMatch", {"line": 22.5, "pick": "menos"}, MK, LINES) == 1.8
    assert clv.closing_odds_for_leg("gamesMatch", {"line": 21.5, "pick": "menos"}, MK, LINES) is None


def test_football_markets_use_markets_and_extras():
    assert clv.closing_odds_for_leg("fResult", {"pick": "1X"}, MK, LINES, EXTRAS) == 1.2
    assert clv.closing_odds_for_leg("fResult", {"pick": "2"}, MK, LINES, EXTRAS) == 3.8
    assert clv.closing_odds_for_leg("fBtts", {"pick": "si"}, MK, LINES, EXTRAS) == 1.9
    assert clv.closing_odds_for_leg("fGoals", {"line": 2.5, "pick": "mas"}, MK, LINES, EXTRAS) == 1.9
    assert clv.closing_odds_for_leg("fHalf", {"half": 1, "line": 1.5, "pick": "menos"}, MK, LINES, EXTRAS) == 1.55
    assert clv.closing_odds_for_leg("fCorners", {"line": 9.5, "pick": "mas"}, MK, LINES, EXTRAS) == 1.95
    assert clv.closing_odds_for_leg("manual", {"side": "p1"}, MK, LINES, EXTRAS) is None


def test_clv_and_summary():
    assert clv.compute_clv(2.0, 1.8) == 0.1111
    items = [
        {"kind": "partido", "clv": 0.1, "ourOdds": 2.0, "closingOdds": 1.8, "date": "2026-12-02"},
        {"kind": "partido", "clv": -0.05, "ourOdds": 1.9, "closingOdds": 2.0, "date": "2026-12-01"},
        {"kind": "unSet", "clv": 0.0, "ourOdds": 1.2, "closingOdds": 1.2, "date": "2026-12-03"},
    ]
    out = clv.summarize(items, [{"date": "2026-12-01", "clv": 0.1}])
    assert out["n"] == 3 and out["byKind"][0]["kind"] == "partido"
    assert out["avgClv"] == 0.0167 and out["positivePct"] == 0.333
