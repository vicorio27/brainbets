"""CLV of the user's own bets: the price they took against the closing line.

Closing Line Value is the earliest honest signal of edge: every leg adds a real number (our price
vs the closing price), not a win/lose coin flip. Tennis and football close their prices in
`matches.extra_data` (`odds_markets_closing` and `odds_lines_closing`), and the user's legs store
`kind` + `selector`, so the exact selection can be re-priced.

Read-only. A positive average CLV means the user usually beat the close; it is not the same as
profit, and combos only count when every leg has a closing price.
"""
from statistics import median
from typing import Any, Dict, List, Optional

from sqlalchemy.orm import Session, joinedload

from src.application.user_bets_service import sport_of_kind
from src.domain.models import Match, MatchCompetitor, UserBet, UserBetLeg
from src.timezone import to_bogota

SLAMS = ("australian open", "roland garros", "french open", "wimbledon", "us open")
KIND_LABELS = {
    "partido": "Ganador del partido", "set1": "Ganador del 1er set", "unSet": "Al menos un set",
    "sinCeder": "Gana sin ceder set", "sets": "Número de sets", "gamesSet": "Games de un set",
    "gamesMatch": "Games del partido", "tiebreak": "Tiebreak", "manual": "Manual",
    "fResult": "Resultado (1X2 / doble oportunidad)", "fBtts": "Ambos anotan", "fGoals": "Goles",
    "fHalf": "Goles por tiempo", "fCorners": "Córners", "fScores": "Marca un equipo",
}


def _line_key(value: Any) -> str:
    try:
        return f"{float(value):g}"
    except (TypeError, ValueError):
        return str(value)


def _combine(*odds: Optional[float]) -> Optional[float]:
    inv = sum(1.0 / float(o) for o in odds if o and float(o) > 1.0)
    return round(1.0 / inv, 3) if inv > 0 else None


def _best_of(match: Match) -> int:
    extra = match.extra_data or {}
    try:
        if extra.get("best_of"):
            return int(extra["best_of"])
    except (TypeError, ValueError):
        pass
    league = (match.league.name if match.league else "") or ""
    return 5 if any(s in league.lower() for s in SLAMS) else 3


def _line(lines: Optional[Dict[str, Any]], market: str, line: Any, pick: Any) -> Optional[float]:
    prices = (((lines or {}).get(market) or {}).get("lines") or {}).get(_line_key(line)) or {}
    side = "over" if str(pick).lower() in ("mas", "más", "over") else "under"
    return prices.get(side)


def closing_odds_for_leg(kind: str, selector: Optional[Dict[str, Any]],
                         markets: Optional[Dict[str, Any]], lines: Optional[Dict[str, Any]],
                         extras: Optional[Dict[str, Any]] = None, best_of: int = 3) -> Optional[float]:
    """The leg's exact selection in the closing snapshot. None when the market wasn't captured."""
    sel = selector or {}
    mk = markets or {}
    ex = extras or {}
    sets_to_win = 3 if best_of >= 5 else 2

    if kind in ("partido", "set1"):
        side = sel.get("side")
        market = "matchWinner" if kind == "partido" else "set1Winner"
        return ((mk.get(market) or {}).get(side)) if side else None
    if kind == "unSet":
        side = sel.get("side")
        return (((mk.get("oneSet") or {}).get(side) or {}).get("yes")) if side else None
    if kind == "sinCeder":
        side = sel.get("side")
        key = f"{sets_to_win}:0" if side == "p1" else f"0:{sets_to_win}" if side == "p2" else None
        return (mk.get("setBetting") or {}).get(key) if key else None
    if kind == "sets":
        ns = mk.get("numberOfSets") or {}
        if sel.get("sets") == "corridos":
            return ns.get(str(sets_to_win))
        if sel.get("sets") == "largo":
            if best_of >= 5:
                return _combine(ns.get("4"), ns.get("5"))
            return ns.get("3")
        return None
    if kind == "gamesSet":
        if str(sel.get("set")) not in ("1", "1.0"):
            return None
        return _line(lines, "set1TotalGames", sel.get("line"), sel.get("pick"))
    if kind == "gamesMatch":
        return _line(lines, "totalGames", sel.get("line"), sel.get("pick"))
    if kind == "tiebreak":
        return None

    if kind == "fResult":
        pick = str(sel.get("pick") or "").upper()
        if pick in ("1", "X", "2"):
            return ((mk.get("matchWinner") or {}).get({"1": "home", "X": "draw", "2": "away"}[pick]))
        return ((ex.get("doubleChance") or {}).get(pick)) if pick in ("1X", "X2", "12") else None
    if kind == "fBtts":
        pick = str(sel.get("pick") or "").lower()
        return ((mk.get("btts") or {}).get("yes" if pick == "si" else "no")) if pick in ("si", "no") else None
    if kind == "fGoals":
        line = _line_key(sel.get("line"))
        prices = ((ex.get("goals") or {}).get(line)) or ((mk.get("overUnder") or {}).get(line)) or {}
        side = "over" if str(sel.get("pick")).lower() in ("mas", "más", "over") else "under"
        return prices.get(side) if prices else None
    if kind == "fHalf":
        key = "firstHalf" if str(sel.get("half")) in ("1", "1.0") else "secondHalf"
        prices = (ex.get(key) or {}).get(_line_key(sel.get("line"))) or {}
        side = "over" if str(sel.get("pick")).lower() in ("mas", "más", "over") else "under"
        return prices.get(side) if prices else None
    if kind == "fCorners":
        prices = (ex.get("corners") or {}).get(_line_key(sel.get("line"))) or {}
        side = "over" if str(sel.get("pick")).lower() in ("mas", "más", "over") else "under"
        return prices.get(side) if prices else None
    return None


def compute_clv(our: Optional[float], closing: Optional[float]) -> Optional[float]:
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


def summarize(items: List[Dict[str, Any]], bets: List[Dict[str, Any]]) -> Dict[str, Any]:
    rows = [r for r in items if r.get("clv") is not None]
    out = _stats(rows)
    by_kind: Dict[str, List[Dict[str, Any]]] = {}
    for r in rows:
        by_kind.setdefault(r["kind"], []).append(r)
    out["byKind"] = [{"kind": k, "label": KIND_LABELS.get(k, k), **{kk: vv for kk, vv in _stats(v).items() if kk != "n"}, "n": len(v)}
                     for k, v in sorted(by_kind.items(), key=lambda kv: -len(kv[1]))]
    out["bets"] = sorted(bets, key=lambda b: b["date"], reverse=True)
    out["items"] = sorted(rows, key=lambda r: r["date"], reverse=True)
    return out


def report(db: Session, sport: Optional[str] = None) -> Dict[str, Any]:
    bets = (db.query(UserBet)
            .options(joinedload(UserBet.legs).joinedload(UserBetLeg.match)
                     .joinedload(Match.competitors).joinedload(MatchCompetitor.competitor))
            .order_by(UserBet.created_at.desc()).all())
    items: List[Dict[str, Any]] = []
    combo_rows: List[Dict[str, Any]] = []
    for bet in bets:
        if not bet.legs:
            continue
        bet_sport = sport_of_kind(bet.legs[0].kind)
        if sport in ("tennis", "football") and bet_sport != sport:
            continue
        legs_closing: List[float] = []
        complete = True
        for leg in bet.legs:
            m = leg.match
            if m is None:
                complete = False
                continue
            extra = m.extra_data or {}
            markets = extra.get("odds_markets_closing") or {}
            lines = extra.get("odds_lines_closing") or {}
            extras = extra.get("odds_extra_closing") or {}
            if not markets and not lines and not extras:
                complete = False
                continue
            close = closing_odds_for_leg(leg.kind, leg.selector, markets, lines, extras, _best_of(m))
            if close is None:
                complete = False
                continue
            legs_closing.append(close)
            items.append({
                "betId": str(bet.id), "kind": leg.kind, "label": KIND_LABELS.get(leg.kind, leg.kind),
                "pick": leg.label, "sport": sport_of_kind(leg.kind),
                "matchId": m.external_id,
                "match": " vs ".join(mc.competitor.name for mc in sorted(
                    m.competitors, key=lambda c: 0 if c.side in ("home", "player1") else 1) if mc.competitor),
                "date": to_bogota(m.match_date).strftime("%Y-%m-%d"),
                "ourOdds": float(leg.odds), "closingOdds": close,
                "clv": compute_clv(float(leg.odds), close),
            })
        if complete and len(legs_closing) == len(bet.legs):
            closing_product = 1.0
            for o in legs_closing:
                closing_product *= float(o)
            combo_rows.append({
                "id": str(bet.id), "date": bet.created_at.strftime("%Y-%m-%d") if bet.created_at else "",
                "type": "sola" if len(bet.legs) == 1 else "combinada",
                "sport": bet_sport, "status": bet.status,
                "ourOdds": float(bet.odds), "closingOdds": round(closing_product, 3),
                "clv": compute_clv(float(bet.odds), closing_product),
            })
    out = summarize(items, combo_rows)
    out["note"] = ("CLV = cuota que tomaste / cuota de cierre − 1, por selección. Positivo = mejor precio que el cierre. "
                   "Es la señal de ventaja más temprana, no lo mismo que ganar. Las combinadas solo entran cuando todas "
                   "sus patas tienen cuota de cierre; las apuestas manuales y los mercados sin cierre no se inventan.")
    return out
