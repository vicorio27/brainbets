"""One place to see how much evidence we have and how much is still missing.

It reads the frozen-lab artifacts (tennis and football), the card-odds coverage and the user's CLV;
it computes nothing new and changes no prediction. The point is to answer "what will I know, and
when" without opening five different panels.
"""
from typing import Any, Dict, List

from sqlalchemy import func
from sqlalchemy.orm import Session

from src.domain.models import Match, Sport

TENNIS_LABELS = {
    "set1": "Set 1 Winner", "matchWinner": "Ganador del partido", "totalSets": "Total de sets",
    "pointsSet1": "Puntos · 1er set", "pointsMatch": "Puntos · ganador",
    "pointsTotalSets": "Puntos · total sets", "pointsTotalGames": "Puntos · total games",
}
LEVELS = {"juntando_muestra": "juntando muestra", "demostrado": "demostrado",
          "no_demostrado": "no demostrado", "descartado": "descartado", "sin_laboratorio": "sin laboratorio"}
CARDS_NEEDED = 300


def _row(sport: str, key: str, market: str, rep: Dict[str, Any]) -> Dict[str, Any]:
    verdict = rep.get("verdict") or {}
    evaluated = int(verdict.get("matches") or (rep.get("postFreeze") or {}).get("matches") or 0)
    needed = int(verdict.get("needed") or 0)
    post = rep.get("postFreeze") or {}
    return {
        "sport": sport, "key": key, "market": market,
        "frozenAt": rep.get("frozenAt"), "rows": rep.get("rows"),
        "evaluated": evaluated, "needed": needed, "remaining": max(0, needed - evaluated),
        "level": verdict.get("level") or "juntando_muestra",
        "levelText": LEVELS.get(verdict.get("level") or "juntando_muestra", verdict.get("level") or ""),
        "improvement": post.get("improvement"), "ciLow": post.get("improvementCiLow"),
        "ciHigh": post.get("improvementCiHigh"),
    }


def report(db: Session) -> Dict[str, Any]:
    labs: List[Dict[str, Any]] = []
    try:
        from src.application.set1_lab_service import get_all_lab_reports
        for key, rep in (get_all_lab_reports() or {}).items():
            if isinstance(rep, dict):
                label = TENNIS_LABELS.get(key) or rep.get("market") or key
                labs.append(_row("tennis", key, label, rep))
    except Exception:
        pass
    try:
        from src.application.football_lab_service import get_report as football_lab
        rep = football_lab()
        if rep:
            labs.append(_row("football", "ou25", rep.get("market") or "Más/Menos 2.5 goles", rep))
    except Exception:
        pass
    try:
        from src.application.football_corners_lab_service import get_report as corners_lab
        rep = corners_lab()
        if rep:
            labs.append(_row("football", "corners", rep.get("market") or "Córners totales", rep))
    except Exception:
        pass
    labs.sort(key=lambda r: (r["sport"] != "tennis", r["remaining"]))

    cards = {"withOdds": 0, "withClosing": 0, "needed": CARDS_NEEDED, "level": "sin_laboratorio",
             "levelText": "laboratorio sin montar"}
    sport = db.query(Sport).filter(Sport.code == "football").first()
    if sport is not None:
        cards["withOdds"] = int(db.query(func.count(Match.id)).filter(
            Match.sport_id == sport.id,
            Match.extra_data["odds_extra"]["cards"].isnot(None)).scalar() or 0)
        cards["withClosing"] = int(db.query(func.count(Match.id)).filter(
            Match.sport_id == sport.id,
            Match.extra_data["odds_extra_closing"]["cards"].isnot(None)).scalar() or 0)

    user_bets = {"n": 0, "bets": 0, "avgClv": None, "positivePct": None}
    try:
        from src.application.user_bet_clv_service import report as clv_report
        clv = clv_report(db)
        user_bets = {"n": clv.get("n") or 0, "bets": len(clv.get("bets") or []),
                     "avgClv": clv.get("avgClv"), "positivePct": clv.get("positivePct")}
    except Exception:
        pass

    return {
        "labs": labs,
        "cards": cards,
        "userBets": user_bets,
        "note": ("Esto no dice si hay ventaja: dice cuánta muestra falta para poder decirlo. "
                 "Un laboratorio se pronuncia cuando llega a los partidos que pide y su intervalo de mejora "
                 "excluye el cero. El CLV de tus apuestas no tiene umbral fijo: cada selección con cuota de "
                 "cierre suma, y es la señal más temprana que tenemos."),
    }
