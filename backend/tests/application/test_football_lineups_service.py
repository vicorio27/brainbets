from src.application.football_lineups_service import (missing_starters, parse_lineups,
                                                      rotation_changes)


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


def test_rotation_counts_previous_starters_who_are_not_starting_now():
    previous = ["Uno", "Dos", "Tres", "Cuatro", "Cinco", "Seis", "Siete", "Ocho", "Nueve", "Diez", "Once"]
    current = ["Uno", "Dos", "Tres", "Cuatro", "Cinco", "Seis", "Siete", "Ocho", "Nuevo A", "Nuevo B", "Nuevo C"]
    assert rotation_changes(current, previous) == 3
    assert rotation_changes(previous, previous) == 0
    assert rotation_changes(current, None) is None and rotation_changes(None, previous) is None


def test_missing_starters_cross_the_previous_xi_with_the_absence_list():
    previous = ["V. Milinkovic-Savic", "G. Di Lorenzo", "S. Lobotka"]
    injured = [{"player": "S. Lobotka", "reason": "lesión de tobillo"},
               {"player": "R. Marin", "reason": "tarjeta roja"}]
    missing = missing_starters(previous, injured)
    assert [p["player"] for p in missing] == ["S. Lobotka"]
    assert missing_starters(None, injured) == []


def test_names_compare_without_accents_or_case():
    assert rotation_changes(["Á. Vergara"], ["A. Vergara"]) == 0
