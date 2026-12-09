from src.application.tennis_serve_backfill_service import parse_serve_extras


def stat(player, name, period="match", value=None, won=None, total=None):
    return {"player_key": player, "stat_name": name, "stat_period": period,
            "stat_value": value, "stat_won": won, "stat_total": total}


def test_double_faults_and_break_points_split_by_player_side():
    ev = {"first_player_key": 10, "statistics": [
        stat(10, "Double Faults", value="3"),
        stat(20, "Double Faults", value="2"),
        stat(10, "Break Points Converted", won=4, total=7),
        stat(20, "Break Points Converted", won=2, total=3),
        stat(10, "Aces", value="9"),                      # not part of this backfill
    ]}
    out = parse_serve_extras(ev)
    assert out["home"] == {"doubleFaults": 3, "breakPtsWon": 4, "breakPtsTotal": 7}
    assert out["away"] == {"doubleFaults": 2, "breakPtsWon": 2, "breakPtsTotal": 3}
    assert "aces" not in out["home"]


def test_other_periods_and_missing_values_are_ignored():
    ev = {"first_player_key": 10, "statistics": [
        stat(10, "Double Faults", period="set1", value="2"),
        stat(10, "Double Faults", value=None),
        stat(10, "Break Points Converted", won=None, total=None),
    ]}
    assert parse_serve_extras(ev) == {}
    assert parse_serve_extras({"first_player_key": 10, "statistics": []}) == {}
