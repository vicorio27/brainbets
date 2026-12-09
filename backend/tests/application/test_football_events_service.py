from src.application.football_events_service import parse_events


def test_goals_minutes_sides_and_own_goals():
    fx = {"teams": {"home": {"id": 1}, "away": {"id": 2}},
          "fixture": {"referee": "Mateu Lahoz, Spain"},
          "score": {"halftime": {"home": 1, "away": 0}},
          "events": [
              {"time": {"elapsed": 12, "extra": None}, "team": {"id": 1}, "type": "Goal", "detail": "Normal Goal"},
              {"time": {"elapsed": 45, "extra": 2}, "team": {"id": 2}, "type": "Goal", "detail": "Penalty"},
              {"time": {"elapsed": 60, "extra": None}, "team": {"id": 1}, "type": "Goal", "detail": "Own Goal"},
              {"time": {"elapsed": 70, "extra": None}, "team": {"id": 2}, "type": "Goal", "detail": "Missed Penalty"},
              {"time": {"elapsed": 80, "extra": None}, "team": {"id": 2}, "type": "Card", "detail": "Red Card"},
              {"time": {"elapsed": 81, "extra": None}, "team": {"id": 2}, "type": "Card", "detail": "Yellow Card"},
              {"time": {"elapsed": 65, "extra": None}, "team": {"id": 1}, "type": "subst",
               "player": {"name": "Entra"}, "assist": {"name": "Sale"}},
          ]}
    out = parse_events(fx)
    assert out["goals"] == [{"m": 12, "x": 0, "s": "home", "k": "g"},
                            {"m": 45, "x": 2, "s": "away", "k": "p"},
                            {"m": 60, "x": 0, "s": "home", "k": "o"}]     # the API lists an own goal under the team that benefits
    assert out["reds"] == [{"m": 80, "s": "away"}]
    assert out["cards"] == [{"m": 80, "x": 0, "s": "away", "t": "red"},
                            {"m": 81, "x": 0, "s": "away", "t": "yellow"}]
    assert out["subs"] == [{"m": 65, "x": 0, "s": "home", "in": "Entra", "out": "Sale"}]
    assert out["referee"] == "Mateu Lahoz, Spain"
    assert out["halftime"] == {"home": 1, "away": 0}


def test_a_second_yellow_is_a_card_and_a_red():
    fx = {"teams": {"home": {"id": 1}, "away": {"id": 2}}, "events": [
        {"time": {"elapsed": 30}, "team": {"id": 1}, "type": "Card", "detail": "Yellow Card"},
        {"time": {"elapsed": 70}, "team": {"id": 1}, "type": "Card", "detail": "Second Yellow card"},
    ]}
    out = parse_events(fx)
    assert out["reds"] == [{"m": 70, "s": "home"}]
    assert out["cards"] == [{"m": 30, "x": 0, "s": "home", "t": "yellow"},
                            {"m": 70, "x": 0, "s": "home", "t": "secondYellow"}]


def test_a_match_without_events_is_empty_not_an_error():
    out = parse_events({"teams": {"home": {"id": 1}, "away": {"id": 2}}, "events": [], "score": {}})
    assert out == {"goals": [], "reds": [], "halftime": None, "cards": [], "subs": [], "referee": None}
