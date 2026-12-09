"""Football CLV: did we get a better price than the closing line?

Closing Line Value is the earliest honest signal of edge: unlike the yield, every bet adds a real
number (our price vs the closing price) instead of a win/lose coin flip. The football collect
already stores the closing snapshot (`extra_data["odds_markets_closing"]`, taken within ~100 minutes
of kick-off) and every prediction stores the price we used (`reasoning_data.oddsDecimal`), but
nothing compared them until now.

Read-only and descriptive: it does not change any prediction. A positive average CLV means we
usually beat the closing line; it is not the same as profit and it is not measured against results.
"""
from statistics import median
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List, Optional, Tuple

from sqlalchemy.orm import Session, joinedload

from src.domain.models import Match, MatchCompetitor, Prediction, Sport
from src.timezone import to_bogota

MARKET_WINNER = "Match Winner"
MARKET_OU = "Over/Under 2.5 Goals"
MARKET_BTTS = "Both Teams To Score"


def _key(name: Optional[str]) -> str:
    import unicodedata
    if not name:
        return ""
    text = unicodedata.normalize("NFKD", str(name)).encode("ascii", "ignore").decode("ascii")
    return " ".join(text.lower().split())


def _side_of(outcome: Optional[str], home: Optional[str], away: Optional[str]) -> Optional[str]:
    """Winner side of the prediction (home|draw|away) from its text and the two team names."""
    key = _key(outcome)
    if not key:
        return None
    if key in ("draw", "empate"):
        return "draw"
    if key == _key(home):
        return "home"
    if key == _key(away):
        return "away"
    return None


def our_odds(reasoning_data: Optional[Dict[str, Any]], market: Optional[str],
             outcome: Optional[str], home: Optional[str], away: Optional[str]) -> Optional[float]:
    """The decimal odd we actually priced the selection at, from the prediction's own snapshot."""
    odds = (reasoning_data or {}).get("oddsDecimal") or {}
    if market == MARKET_WINNER:
        side = _side_of(outcome, home, away)
        return odds.get(side) if side else None
    if market == MARKET_OU:
        text = _key(outcome)
        side = "over" if text.startswith("over") else "under" if text.startswith("under") else None
        return odds.get(side) if side else odds.get("chosen")
    if market == MARKET_BTTS:
        text = _key(outcome)
        side = "yes" if text.startswith("yes") or text == "si" else "no" if text.startswith("no") else None
        return odds.get(side) if side else odds.get("chosen")
    return None


def closing_odds(closing_markets: Optional[Dict[str, Any]], market: Optional[str],
                 outcome: Optional[str], home: Optional[str], away: Optional[str]) -> Optional[float]:
    """The same selection's price in the closing snapshot."""
    markets = closing_markets or {}
    if market == MARKET_WINNER:
        side = _side_of(outcome, home, away)
        return ((markets.get("matchWinner") or {}).get(side)) if side else None
    if market == MARKET_OU:
        text = _key(outcome)
        side = "over" if text.startswith("over") else "under" if text.startswith("under") else None
        line = (markets.get("overUnder") or {}).get("2.5") or {}
        return line.get(side) if side else None
    if market == MARKET_BTTS:
        text = _key(outcome)
        side = "yes" if text.startswith("yes") or text == "si" else "no" if text.startswith("no") else None
        return ((markets.get("btts") or {}).get(side)) if side else None
    return None


def compute_clv(our: Optional[float], closing: Optional[float]) -> Optional[float]:
    """Positive means our price was higher than the closing line (we beat the close)."""
    if not our or not closing or closing <= 1.0:
        return None
    return round(our / closing - 1.0, 4)


def _stats(rows: List[Dict[str, Any]]) -> Dict[str, Any]:
    clvs = [r["clv"] for r in rows if r.get("clv") is not None]
    n = len(clvs)
    if not n:
        return {"n": 0, "avgClv": None, "medianClv": None, "positivePct": None,
                "avgOurOdds": None, "avgClosingOdds": None}
    return {
        "n": n,
        "avgClv": round(sum(clvs) / n, 4),
        "medianClv": round(median(clvs), 4),
        "positivePct": round(sum(1 for x in clvs if x > 0) / n, 3),
        "avgOurOdds": round(sum(r["ourOdds"] for r in rows if r.get("ourOdds")) / n, 2),
        "avgClosingOdds": round(sum(r["closingOdds"] for r in rows if r.get("closingOdds")) / n, 2),
    }


def summarize(items: List[Dict[str, Any]]) -> Dict[str, Any]:
    """Overall and per-market CLV of the rows that have both prices."""
    rows = [r for r in items if r.get("clv") is not None]
    by_market: Dict[str, List[Dict[str, Any]]] = {}
    for r in rows:
        by_market.setdefault(r["market"], []).append(r)
    out = _stats(rows)
    out["matches"] = len({r["matchId"] for r in rows})
    out["byMarket"] = [{"market": k, **{kk: vv for kk, vv in _stats(v).items() if kk != "n"}, "n": len(v)}
                       for k, v in sorted(by_market.items(), key=lambda kv: -len(kv[1]))]
    out["items"] = sorted(rows, key=lambda r: r["date"], reverse=True)
    return out


def report(db: Session, days: int = 120) -> Dict[str, Any]:
    """Every football prediction with a closing price, newest first, and the CLV summary."""
    sport = db.query(Sport).filter(Sport.code == "football").first()
    if sport is None:
        return {"n": 0, "matches": 0, "byMarket": [], "items": [], "note": "Sin fútbol."}
    since = datetime.now(timezone.utc) - timedelta(days=days)
    rows = (db.query(Prediction)
            .join(Match, Prediction.match_id == Match.id)
            .options(joinedload(Prediction.match).joinedload(Match.competitors).joinedload(MatchCompetitor.competitor))
            .filter(Match.sport_id == sport.id, Match.status == "FINISHED",
                    Match.match_date >= since,
                    Match.extra_data["odds_markets_closing"].isnot(None),
                    Prediction.reasoning_data["oddsDecimal"].isnot(None),
                    Prediction.created_at < Match.match_date)
            .order_by(Match.match_date.desc()).all())
    items: List[Dict[str, Any]] = []
    for p in rows:
        m = p.match
        closing = (m.extra_data or {}).get("odds_markets_closing")
        names = {mc.side: (mc.competitor.name if mc.competitor else None) for mc in m.competitors}
        home, away = names.get("home"), names.get("away")
        our = our_odds(p.reasoning_data, p.market, p.predicted_outcome, home, away)
        close = closing_odds(closing, p.market, p.predicted_outcome, home, away)
        clv = compute_clv(our, close)
        if clv is None:
            continue
        items.append({
            "matchId": m.external_id, "date": to_bogota(m.match_date).strftime("%Y-%m-%d"),
            "match": f"{home} vs {away}", "market": p.market, "pick": p.predicted_outcome,
            "ourOdds": our, "closingOdds": close, "clv": clv,
        })
    out = summarize(items)
    out["note"] = ("CLV = cuota nuestra / cuota de cierre − 1. Positivo = conseguimos mejor precio que el cierre. "
                   "Es la señal de ventaja más temprana, pero no es lo mismo que ganar: la muestra empieza cuando "
                   "empezó la captura de cierre y no se ha medido contra el resultado. No es una recomendación.")
    return out
