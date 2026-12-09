from src.application import football_team_metrics_service as tm


def mk(side="home", my=1, rival=0, goals=None, stats=None, halftime=None, reds=None,
       cards=None, subs=None, referee=None,
       day="2026-01-01", home="Equipo", away="Rival"):
    """One team-relative row as the service builds them (side = the team we follow)."""
    if side == "home":
        hs, as_ = my, rival
        h, a = home, away
    else:
        hs, as_ = rival, my
        h, a = home, away
    return {"matchId": f"M{day}-{side}-{my}-{rival}", "date": day, "home": h, "away": a,
            "homeScore": hs, "awayScore": as_, "side": side,
            "goals": goals, "reds": reds, "halftime": halftime, "team_stats": stats,
            "cards": cards, "subs": subs, "referee": referee}


def test_segment_of_borders():
    cases = [((15, 0), 0), ((16, 0), 1), ((30, 0), 1), ((31, 0), 2), ((45, 0), 2),
             ((45, 3), 2), ((46, 0), 3), ((60, 0), 3), ((61, 0), 4), ((75, 0), 4),
             ((76, 0), 5), ((90, 0), 5), ((90, 1), 6), ((90, 16), 6), ((93, 0), 6)]
    for (minute, extra), expected in cases:
        assert tm.segment_of({"m": minute, "x": extra}) == expected, (minute, extra)


def test_segments_by_side_only_counts_that_side_and_any_goal_kind():
    goals = [{"m": 10, "s": "home", "k": "g"}, {"m": 92, "s": "home", "k": "p"},
             {"m": 40, "s": "away", "k": "o"}]
    assert tm.segments_by_side(goals, "home") == {0, 6}      # penalty in 90+ still belongs to 90+
    assert tm.segments_by_side(goals, "away") == {2}
    assert tm.segments_by_side([], "home") == set()


def test_profile_percentages_coverage_and_best_match():
    rows = []
    for i in range(10):
        rows.append(mk(my=1, rival=1, day=f"2026-01-{i + 1:02d}",
                       goals=[{"m": 10, "s": "home"}, {"m": 80, "s": "home"},
                              {"m": 40, "s": "away"}]))
    p = tm.team_segment_profile(rows)
    assert p["n"] == 10 and p["insufficient"] is False
    assert p["scoredPct"][0] == 1.0 and p["scoredPct"][5] == 1.0 and p["scoredPct"][2] == 0.0
    assert p["concededPct"][2] == 1.0 and p["concededPct"][0] == 0.0
    assert p["scoredCount"][0] == 10 and p["scoredGoals"][0] == 10 and p["scoredGoals"][5] == 10
    assert p["concededCount"][2] == 10 and p["concededGoals"][2] == 10
    assert p["coveredLast30"] == 2 and p["coveredAll30"] is False
    assert p["coveredLast10"] == 2 and p["coveredAll10"] is False
    assert p["bestMatch"]["count"] == 2 and p["bestMatch"]["segments"] == ["0-15", "76-90"]


def test_covering_the_seven_segments_over_many_matches():
    rows = [mk(day=f"2026-03-{i + 1:02d}", goals=[{"m": 10, "s": "home"}]) for i in range(13)]
    rows += [mk(day=f"2026-02-{i + 1:02d}", goals=[{"m": m, "s": "home"}])
             for i, m in enumerate([10, 20, 40, 50, 70, 85, 93])]
    p = tm.team_segment_profile(rows)
    assert p["n"] == 20
    assert p["coveredLast30"] == 7 and p["coveredAll30"] is True
    assert p["coveredLast10"] == 1                       # the seven segments were earlier than the last ten


def test_denominator_only_counts_matches_with_the_data():
    with_goals = [mk(day=f"2026-01-{i + 1:02d}", goals=[{"m": 10, "s": "home"}]) for i in range(10)]
    without = [mk(day=f"2025-12-{i + 1:02d}", goals=None) for i in range(5)]
    p = tm.team_segment_profile(without + with_goals)
    assert p["n"] == 10 and p["scoredPct"][0] == 1.0


def test_a_scoreless_match_with_events_counts_as_a_valid_match():
    rows = [mk(day=f"2026-01-{i + 1:02d}", my=0, rival=0, goals=[]) for i in range(10)]
    p = tm.team_segment_profile(rows)
    assert p["n"] == 10
    assert p["coveredLast30"] == 0                        # valid matches that covered no segment


def test_small_sample_says_insufficient_and_hides_numbers():
    p = tm.team_segment_profile([mk(day=f"2026-01-{i + 1:02d}", goals=[]) for i in range(9)])
    assert p["insufficient"] is True and p["n"] == 9
    assert p["scoredPct"][0] is None and p["coveredLast30"] is None


def test_metric_denominators_follow_each_stat():
    rows = []
    for i in range(10):
        stats = None if i >= 4 else {"home": {"corner_kicks": 5, "yellow_cards": 2, "red_cards": 0,
                                               "fouls": 12, "total_shots": 14, "shots_on_goal": 5,
                                               "expected_goals": 1.5, "ball_possession": 55, "offsides": 2},
                                     "away": {"corner_kicks": 5, "yellow_cards": 1, "red_cards": 0,
                                              "fouls": 13, "total_shots": 9, "shots_on_goal": 3,
                                              "expected_goals": 0.8, "ball_possession": 45, "offsides": 1}}
        rows.append(mk(day=f"2026-01-{i + 1:02d}", goals=[], stats=stats))
    metrics = {row["key"]: row for g in tm.team_metric_rows(rows)["groups"] for row in g["rows"]}
    assert metrics["cornersForAvg"]["n"] == 4 and metrics["cornersForAvg"]["value"] == 5.0
    assert metrics["cornersForAvg"]["total"] == 20.0
    assert metrics["cardsTotalAvg"]["n"] == 4 and metrics["cardsTotalAvg"]["value"] == 3.0
    assert metrics["foulsAvg"]["n"] == 4 and metrics["foulsAvg"]["value"] == 25.0
    assert metrics["winPct"]["n"] == 10 and metrics["winPct"]["count"] == 10   # result needs only the score
    assert metrics["over25"]["count"] == 0


def test_match_report_picks_the_most_frequent_and_the_standout():
    row = mk(my=2, rival=1, day="2026-01-01", halftime={"home": 0, "away": 1},
             goals=[{"m": 55, "s": "home", "k": "g"}, {"m": 70, "s": "home", "k": "p"},
                    {"m": 30, "s": "away", "k": "g"}],
             reds=[{"m": 70, "s": "away"}],
             stats={"home": {"corner_kicks": 9, "yellow_cards": 2, "red_cards": 0, "fouls": 13,
                             "total_shots": 12, "offsides": 2},
                    "away": {"corner_kicks": 5, "yellow_cards": 1, "red_cards": 1, "fouls": 13,
                             "total_shots": 8, "offsides": 1}})
    avg = {"goals": {"avg": 2.7}, "corners": {"avg": 9.9}, "cards": {"avg": 4.0},
           "fouls": {"avg": 24.0}, "shots": {"avg": 22.0}, "offsides": {"avg": 3.0}}
    rep = tm.match_report(row, avg)
    assert rep["counts"]["goals"] == 3 and rep["counts"]["corners"] == 14 and rep["counts"]["cards"] == 4
    assert rep["mostFrequent"]["key"] == "fouls"
    assert rep["standout"]["key"] == "corners" and rep["standout"]["ratio"] >= 1.3
    hits = {h["key"]: h["value"] for h in rep["hits"]}
    assert hits["over25"] and hits["btts"] and hits["red"] and hits["penalty"] and hits["comeback"]
    assert rep["maxSegmentsBySide"]["count"] == 2


def test_match_report_says_within_normal_when_nothing_stands_out():
    row = mk(my=1, rival=1, stats={"home": {"corner_kicks": 5, "yellow_cards": 2, "red_cards": 0,
                                             "fouls": 12, "total_shots": 11, "offsides": 1},
                                    "away": {"corner_kicks": 5, "yellow_cards": 2, "red_cards": 0,
                                             "fouls": 12, "total_shots": 11, "offsides": 1}})
    avg = {"goals": {"avg": 2.7}, "corners": {"avg": 9.9}, "cards": {"avg": 4.0},
           "fouls": {"avg": 24.0}, "shots": {"avg": 22.0}, "offsides": {"avg": 2.5}}
    rep = tm.match_report(row, avg)
    assert rep["standout"] is None


def test_dominant_summary_counts_which_stat_led():
    r1 = {"standout": {"key": "corners"}, "counts": {"corners": 14, "fouls": 20}, "hits": [{"key": "over25", "label": "Más de 2.5 goles", "value": True}]}
    r2 = {"standout": {"key": "corners"}, "counts": {"corners": 12, "fouls": 22}, "hits": [{"key": "over25", "label": "Más de 2.5 goles", "value": False}]}
    r3 = {"standout": {"key": "fouls"}, "counts": {"corners": 6, "fouls": 30}, "hits": []}
    s = tm.dominant_summary([r1, r2, r3])
    assert s["n"] == 3 and s["mostLed"]["key"] == "corners" and s["mostLed"]["count"] == 2
    assert s["countsAvg"]["corners"] == 10.67 and s["hitsPct"]["over25"]["pct"] == 0.333


def test_league_averages_only_use_matches_with_the_stat():
    rows = [mk(my=2, rival=1), mk(my=0, rival=0),
            mk(my=1, rival=1, stats={"home": {"corner_kicks": 8, "yellow_cards": 1, "red_cards": 0, "fouls": 10, "total_shots": 10, "offsides": 2},
                                     "away": {"corner_kicks": 4, "yellow_cards": 2, "red_cards": 1, "fouls": 12, "total_shots": 8, "offsides": 1}})]
    avg = tm.league_averages(rows)
    assert avg["goals"]["n"] == 3 and avg["goals"]["avg"] == 1.67
    assert avg["corners"]["n"] == 1 and avg["corners"]["avg"] == 12.0
    assert avg["cards"]["n"] == 1 and avg["cards"]["avg"] == 4.0


def test_when_a_teams_cards_arrive_and_how_early_it_subs():
    rows = [mk(day=f"2026-01-{i + 1:02d}", cards=[], subs=[]) for i in range(10)]
    rows[0] = mk(day="2026-01-01", cards=[{"m": 10, "x": 0, "s": "home", "t": "yellow"},
                                          {"m": 70, "x": 0, "s": "away", "t": "yellow"}],
                 subs=[{"m": 50, "x": 0, "s": "home", "in": "A", "out": "B"}])
    rows[1] = mk(day="2026-01-02", cards=[{"m": 50, "x": 0, "s": "home", "t": "yellow"}],
                 subs=[{"m": 80, "x": 0, "s": "home", "in": "C", "out": "D"}])
    rows[2] = mk(day="2026-01-03", cards=[{"m": 88, "x": 0, "s": "home", "t": "yellow"}], subs=[])
    p = tm.team_card_profile(rows)
    assert p["n"] == 10 and p["nSubs"] == 10
    assert p["cardsFirstHalfCount"] == 1 and p["cardsFirstHalfPct"] == 0.1
    assert p["cardsLast15Count"] == 1 and p["cardsLast15Pct"] == 0.1
    assert p["avgFirstCardMinute"] == 49          # (10 + 50 + 88) / 3
    assert p["subsBefore60Count"] == 1 and p["subsBefore60Pct"] == 0.1
    assert p["avgFirstSubMinute"] == 65           # (50 + 80) / 2
    assert p["nFirstCards"] == 3 and p["nFirstSubs"] == 2


def test_card_timing_rows_are_in_the_metrics_group():
    rows = [mk(day=f"2026-01-{i + 1:02d}", cards=[], subs=[]) for i in range(10)]
    rows[0] = mk(day="2026-01-01", cards=[{"m": 10, "x": 0, "s": "home", "t": "yellow"}],
                 subs=[{"m": 55, "x": 0, "s": "home", "in": "A", "out": "B"}])
    groups = {g["key"]: {r["key"]: r for r in g["rows"]} for g in tm.team_metric_rows(rows)["groups"]}
    timing = groups["cardsTiming"]
    assert timing["cardsFirstHalfPct"]["count"] == 1 and timing["cardsFirstHalfPct"]["n"] == 10
    assert timing["avgFirstCardMinute"]["value"] == 10 and timing["avgFirstSubMinute"]["value"] == 55


def test_goalkeeper_and_passing_rows_from_already_stored_stats():
    stats = {"home": {"goalkeeper_saves": 4, "goals_prevented": 0.5, "passes_accurate": 40, "total_passes": 50,
                      "shots_insidebox": 8, "shots_outsidebox": 5, "blocked_shots": 2, "free_kicks": 3},
             "away": {"goalkeeper_saves": 2, "goals_prevented": -0.2, "passes_accurate": 30, "total_passes": 50,
                      "shots_insidebox": 4, "shots_outsidebox": 3, "blocked_shots": 1, "free_kicks": 2}}
    rows = [mk(day=f"2026-01-{i + 1:02d}", stats=stats) for i in range(10)]
    groups = {g["key"]: {r["key"]: r for r in g["rows"]} for g in tm.team_metric_rows(rows)["groups"]}
    deeper = groups["deeper"]
    assert deeper["savesAvg"]["value"] == 4.0 and deeper["savesAvg"]["n"] == 10
    assert deeper["goalsPreventedAvg"]["value"] == 0.5
    assert deeper["passAccuracyPct"]["value"] == 0.8 and deeper["passAccuracyPct"]["n"] == 10
    assert deeper["shotsInsideBoxAvg"]["value"] == 8.0
    assert deeper["shotsOutsideBoxAvg"]["value"] == 5.0
    assert deeper["blockedShotsAvg"]["value"] == 2.0


def test_referee_averages_use_only_his_matches():
    stats = {"home": {"fouls": 10}, "away": {"fouls": 12}}
    rows = [mk(day=f"2026-01-{i + 1:02d}", referee="Árbitro Uno",
               cards=[{"m": 30, "x": 0, "s": "home", "t": "yellow"},
                      {"m": 60, "x": 0, "s": "away", "t": "yellow"}], stats=stats) for i in range(6)]
    rows.append(mk(day="2026-02-01", referee="Otro", cards=[{"m": 20, "x": 0, "s": "home", "t": "red"}], stats=stats))
    rows[0]["referee"] = "Árbitro Uno, Spain"          # the API sometimes appends the country
    rows[1]["referee"] = "A. Uno"                      # the historical files abbreviate the first name
    prof = tm.referee_profile(rows, "Árbitro Uno")
    assert prof["n"] == 6 and prof["matches"] == 6
    assert prof["name"] == "Árbitro Uno"
    assert prof["cardsAvg"] == 2.0 and prof["yellowAvg"] == 2.0
    assert prof["redPct"] == 0.0 and prof["foulsAvg"] == 22.0
    assert prof["insufficient"] is False
    assert tm.referee_profile(rows, "No existe") is None and tm.referee_profile(rows, None) is None
