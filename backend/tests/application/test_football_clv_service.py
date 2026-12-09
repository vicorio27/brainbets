from src.application import football_clv_service as clv


def test_our_odds_for_each_football_market():
    reason = {"oddsDecimal": {"home": 1.55, "draw": 4.2, "away": 6.1}}
    assert clv.our_odds(reason, "Match Winner", "Man City", "Man City", "Leeds") == 1.55
    assert clv.our_odds(reason, "Match Winner", "Leeds", "Man City", "Leeds") == 6.1
    assert clv.our_odds(reason, "Match Winner", "Draw", "Man City", "Leeds") == 4.2
    assert clv.our_odds({"oddsDecimal": {"over": 1.8, "under": 2.05, "chosen": 1.8}},
                        "Over/Under 2.5 Goals", "Over 2.5", "A", "B") == 1.8
    assert clv.our_odds({"oddsDecimal": {"yes": 1.7, "no": 2.1, "chosen": 2.1}},
                        "Both Teams To Score", "No", "A", "B") == 2.1


def test_names_match_without_accents_or_case():
    reason = {"oddsDecimal": {"home": 2.0, "draw": 3.1, "away": 3.5}}
    assert clv.our_odds(reason, "Match Winner", "Atlético", "Atletico", "Rival") == 2.0


def test_closing_odds_for_each_football_market():
    closing = {"matchWinner": {"home": 1.5, "draw": 4.4, "away": 6.5},
               "overUnder": {"2.5": {"over": 1.75, "under": 2.15}},
               "btts": {"yes": 1.8, "no": 2.0}}
    assert clv.closing_odds(closing, "Match Winner", "Leeds", "Man City", "Leeds") == 6.5
    assert clv.closing_odds(closing, "Over/Under 2.5 Goals", "Under 2.5", "A", "B") == 2.15
    assert clv.closing_odds(closing, "Both Teams To Score", "Yes", "A", "B") == 1.8
    assert clv.closing_odds(closing, "Something else", "Yes", "A", "B") is None


def test_clv_positive_when_we_beat_the_close():
    assert clv.compute_clv(2.0, 1.8) == 0.1111
    assert clv.compute_clv(1.8, 2.0) == -0.1
    assert clv.compute_clv(None, 2.0) is None and clv.compute_clv(2.0, 1.0) is None


def test_summary_overall_and_by_market():
    items = [
        {"matchId": "1", "date": "2026-12-01", "market": "Match Winner", "ourOdds": 2.0, "closingOdds": 1.8, "clv": 0.1111},
        {"matchId": "2", "date": "2026-12-02", "market": "Match Winner", "ourOdds": 1.5, "closingOdds": 1.6, "clv": -0.0625},
        {"matchId": "2", "date": "2026-12-02", "market": "Over/Under 2.5 Goals", "ourOdds": 2.0, "closingOdds": 2.0, "clv": 0.0},
        {"matchId": "3", "date": "2026-12-03", "market": "Both Teams To Score", "ourOdds": None, "closingOdds": 1.9, "clv": None},
    ]
    s = clv.summarize(items)
    assert s["n"] == 3 and s["matches"] == 2
    assert s["avgClv"] == 0.0162 and s["positivePct"] == 0.333
    assert s["byMarket"][0]["market"] == "Match Winner" and s["byMarket"][0]["n"] == 2
    assert len(s["items"]) == 3                     # the row without a price is not in the sample
