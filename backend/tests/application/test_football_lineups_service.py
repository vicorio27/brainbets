from src.application.football_lineups_service import parse_lineups


def item(team, formation="4-3-3", coach="Entrenador", xi=("Jugador Uno", "Jugador Dos"), subs=("Suplente Uno",)):
    return {"team": {"id": 1, "name": team}, "formation": formation, "coach": {"id": 9, "name": coach},
            "startXI": [{"player": {"name": n, "number": i + 1, "pos": "M", "grid": f"3:{i + 1}"}}
                        for i, n in enumerate(xi)],
            "substitutes": [{"player": {"name": n, "number": 20 + i, "pos": "F", "grid": None}}
                            for i, n in enumerate(subs)]}


def test_lineups_map_sides_by_team_name_and_keep_everything():
    response = [item("Manchester City"), item("Real Betis", formation="4-2-3-1", coach="Otro")]
    out = parse_lineups(response, "Man City", "Betis")
    assert out["home"]["team"] == "Manchester City" and out["home"]["formation"] == "4-3-3"
    assert out["home"]["coach"] == "Entrenador"
    assert out["home"]["startXI"][0] == {"name": "Jugador Uno", "number": 1, "pos": "M", "grid": "3:1"}
    assert out["home"]["subs"][0]["name"] == "Suplente Uno"
    assert out["away"]["formation"] == "4-2-3-1" and out["away"]["coach"] == "Otro"


def test_a_response_without_both_sides_is_not_a_lineup():
    assert parse_lineups([item("Manchester City")], "Man City", "Betis") is None
    assert parse_lineups([], "A", "B") is None
    assert parse_lineups(None, "A", "B") is None
