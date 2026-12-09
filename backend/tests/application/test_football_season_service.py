from src.application import football_season_service as fs


def test_standings_rows_are_flattened_and_named_like_us():
    response = [{
        "league": {
            "standings": [[
                {"rank": 1, "team": {"name": "Barcelona"}, "points": 45, "form": "WWWWW",
                 "description": "Champions League", "all": {"played": 16, "win": 15, "draw": 0, "lose": 1,
                                                            "goals": {"for": 62, "against": 18}}},
                {"rank": 2, "team": {"name": "Atletico Madrid"}, "points": 38, "form": "WWD",
                 "all": {"played": 16, "win": 11, "draw": 5, "lose": 0, "goals": {"for": 30, "against": 9}}},
            ]]
        }
    }]
    rows = fs.parse_standings(response)
    assert [r["team"] for r in rows] == ["Barcelona", "Ath Madrid"]
    assert rows[0]["points"] == 45 and rows[0]["goalsFor"] == 62 and rows[0]["form"] == "WWWWW"
    assert rows[1]["description"] is None


def test_standings_empty_is_empty():
    assert fs.parse_standings(None) == [] and fs.parse_standings([]) == []


def test_injuries_keep_the_latest_record_and_drop_old_ones():
    response = [
        {"player": {"name": "P1", "reason": "Knee Injury", "type": "Missing Fixture"},
         "team": {"name": "Atletico Madrid"}, "fixture": {"date": "2026-11-25T20:00:00+00:00"}},
        {"player": {"name": "P1", "reason": "Knee Injury", "type": "Missing Fixture"},
         "team": {"name": "Atletico Madrid"}, "fixture": {"date": "2026-12-01T20:00:00+00:00"}},
        {"player": {"name": "P2", "reason": "Suspended", "type": "Missing Fixture"},
         "team": {"name": "Alaves"}, "fixture": {"date": "2026-10-01T20:00:00+00:00"}},
        {"player": {"name": "P3", "reason": "Illness", "type": "Missing Fixture"},
         "team": {"name": "Alaves"}, "fixture": {"date": "2026-12-05T20:00:00+00:00"}},
    ]
    out = fs.parse_injuries(response, today="2026-12-09")
    assert [r["player"] for r in out["Ath Madrid"]] == ["P1"]
    assert out["Ath Madrid"][0]["date"] == "2026-12-01"
    assert out["Ath Madrid"][0]["reason"] == "lesión de rodilla"
    assert [r["player"] for r in out["Alaves"]] == ["P3"]       # P2 is from October: not current
    assert out["Alaves"][0]["reason"] == "enfermedad"


def test_reason_translation_keeps_unknown_text():
    assert fs.translate_reason("Suspended") == "sancionado"
    assert fs.translate_reason("Hamstring Injury") == "lesión de isquiotibiales"
    assert fs.translate_reason("Rare Thing") == "Rare Thing"
    assert fs.translate_reason(None) is None


def test_historical_archive_keeps_the_latest_record_of_every_player():
    response = [
        {"player": {"name": "P1", "reason": "Knee Injury", "type": "Missing Fixture"},
         "team": {"name": "Alaves"}, "fixture": {"date": "2026-10-01T20:00:00+00:00"}},
        {"player": {"name": "P2", "reason": "Suspended", "type": "Missing Fixture"},
         "team": {"name": "Alaves"}, "fixture": {"date": "2026-11-15T20:00:00+00:00"}},
    ]
    out = fs.parse_injuries(response, days=None)       # historical season: no recency cutoff
    assert [r["player"] for r in out["Alaves"]] == ["P2", "P1"]
