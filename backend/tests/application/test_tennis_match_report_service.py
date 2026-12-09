from src.application import tennis_match_report_service as tr


def extra(aces=(7, 5), df=(2, 1), breaks=(3, 1), sets=((6, 4), (7, 6)), points=((40, 35), (40, 38)), best_of=3):
    def serve(ace_side, df_side, brk):
        stats = {
            "serveGamesWon": 8, "serveGamesTotal": 10, "servePtsTotal": 60, "secondServeTotal": 20,
            "firstServeTotal": 40, "firstServeWon": 30, "secondServeWon": 10,
            "servePtsWon": 40, "returnPtsWon": 20, "returnGamesWon": brk,
            "breakPtsWon": brk, "breakPtsTotal": brk + 2,
        }
        if df_side is not None:
            stats["doubleFaults"] = df_side
        return stats
    return {
        "score_stats": {
            "serve": {"home": serve(aces[0], df[0], breaks[0]), "away": serve(aces[1], df[1], breaks[1])},
            "homeAces": aces[0], "awayAces": aces[1],
            "sets": [{"p1": a, "p2": b} for a, b in sets],
            "points": [{"set": i + 1, "p1": a, "p2": b} for i, (a, b) in enumerate(points)],
        },
        "best_of": best_of,
    }


def test_counts_of_the_events_that_happened():
    row = tr.match_row(extra(), tournament="ATP Viena", names={"player1": "Uno", "player2": "Dos"})
    c = tr.counts(row)
    assert c["aces"] == 12 and c["doubleFaults"] == 3 and c["breaks"] == 4
    assert c["tiebreaks"] == 1 and c["totalGames"] == 23 and c["totalPoints"] == 153


def test_missing_double_faults_are_not_invented():
    row = tr.match_row(extra(df=(None, None)))
    c = tr.counts(row)
    assert c["doubleFaults"] is None
    rep = tr.match_report(row, {"aces": {"avg": 10.0}, "breaks": {"avg": 4.0}})
    assert "doubleFaults" not in {h["key"] for h in rep["hits"]}          # it is not a hit anyway
    assert rep["mostFrequent"]["key"] == "aces"


def test_most_frequent_and_standout_against_the_atp_average():
    row = tr.match_row(extra(), tournament="ATP Viena", names={"player1": "Uno", "player2": "Dos"})
    rep = tr.match_report(row, {"aces": {"avg": 8.0}, "doubleFaults": {"avg": 4.0}, "breaks": {"avg": 4.0}})
    assert rep["mostFrequent"] == {"key": "aces", "label": "Aces", "value": 12}
    assert rep["standout"]["key"] == "aces" and rep["standout"]["ratio"] == 1.5
    assert rep["score"] == "2-0" and rep["bestOf"] == 3


def test_nothing_stands_out_when_everything_is_normal():
    row = tr.match_row(extra(), tournament="ATP Viena")
    rep = tr.match_report(row, {"aces": {"avg": 11.0}, "doubleFaults": {"avg": 4.0}, "breaks": {"avg": 4.0}})
    assert rep["standout"] is None


def test_hits_tiebreak_straight_sets_and_long_match():
    row = tr.match_row(extra(sets=((6, 4), (7, 6))), tournament="ATP Viena")
    hits = {h["key"]: h["value"] for h in tr.match_report(row, {})["hits"]}
    assert hits["tiebreak"] is True and hits["straightSets"] is True
    assert hits["decidingSet"] is False and hits["comeback"] is False
    assert hits["over225Games"] is True          # 23 games


def test_comeback_and_deciding_set():
    row = tr.match_row(extra(sets=((4, 6), (6, 4), (7, 5))), tournament="ATP Viena")
    rep = tr.match_report(row, {})
    hits = {h["key"]: h["value"] for h in rep["hits"]}
    assert hits["comeback"] is True and hits["decidingSet"] is True and hits["straightSets"] is False
    assert rep["score"] == "2-1"


def test_player_serving_numbers_are_counts_over_denominators():
    row = tr.match_row(extra(), names={"player1": "Uno", "player2": "Dos"})
    p1 = tr.match_report(row, {})["players"][0]
    assert p1["name"] == "Uno" and p1["aces"] == 7 and p1["doubleFaults"] == 2
    assert p1["firstServePct"] == 0.667 and p1["firstServeWonPct"] == 0.75
    assert p1["secondServeWonPct"] == 0.5 and p1["servePtsWonPct"] == 0.667
    assert p1["holds"] == 0.8 and p1["breaks"] == 3
    assert p1["breakPointsWon"] == 3 and p1["breakPointsTotal"] == 5
    assert p1["pointsWon"] == 80                     # 40 + 40


def test_blank_sets_are_ignored_and_best_of_5_is_read_from_the_tournament():
    row = tr.match_row(extra(sets=((0, 0), (6, 3), (6, 4)), best_of=None), tournament="Wimbledon")
    assert row["bestOf"] == 5 and len(row["sets"]) == 2
    assert row["setsWon"] == {"p1": 2, "p2": 0}


def test_atp_averages_only_count_matches_with_the_stat():
    rows = [tr.match_row(extra()), tr.match_row(extra(aces=(3, 3), df=(None, None)))]
    avg = tr.atp_averages(rows)
    assert avg["aces"]["n"] == 2 and avg["aces"]["avg"] == 9.0        # (12 + 6) / 2
    assert avg["doubleFaults"]["n"] == 1 and avg["doubleFaults"]["avg"] == 3.0
