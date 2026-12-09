from src.application.sample_status_service import _row


def test_lab_row_shows_what_is_missing():
    rep = {"frozenAt": "2026-10-10", "rows": 120,
           "postFreeze": {"matches": 50, "improvement": 0.01, "improvementCiLow": -0.02, "improvementCiHigh": 0.04},
           "verdict": {"level": "juntando_muestra", "matches": 50, "needed": 300}}
    row = _row("tennis", "set1", "Set 1 Winner", rep)
    assert row["evaluated"] == 50 and row["needed"] == 300 and row["remaining"] == 250
    assert row["levelText"] == "juntando muestra" and row["improvement"] == 0.01


def test_a_lab_without_post_freeze_uses_the_verdict_count():
    rep = {"frozenAt": "2026-11-23", "rows": 41, "postFreeze": {}, "verdict": {"level": "no_demostrado", "matches": 12, "needed": 300}}
    row = _row("football", "ou25", "Más/Menos 2.5 goles", rep)
    assert row["evaluated"] == 12 and row["remaining"] == 288
    assert row["levelText"] == "no demostrado"
