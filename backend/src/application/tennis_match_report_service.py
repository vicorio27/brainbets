"""What the match gave, in tennis, once it is over: which counter repeated the most.

From the serve/return statistics each finished match already carries (`score_stats`), this counts
the event-like things that happened — aces, double faults, breaks, tiebreaks — names the one that
repeated the most in that match, and the one that most stood out against the ATP average per match.
It also shows both players' serving numbers (first serve in, points won, holds, break points).

Descriptive only: it reads PostgreSQL, calls no API and changes no prediction. It is not a betting
signal; nothing here has been measured against the price. Double faults exist only for matches whose
source stored them (the historical backfill does; the live score workflow since late 2026 does not),
so the report shows them when present and says "sin dato" when not.
"""
import time
from datetime import datetime
from typing import Any, Dict, List, Optional, Tuple

from sqlalchemy.orm import Session, joinedload

from src.domain.models import Match, MatchCompetitor, Sport
from src.timezone import BOGOTA_TZ, to_bogota

SLAMS = ("australian open", "roland garros", "french open", "wimbledon", "us open")
AVG_START = datetime(2024, 1, 1, tzinfo=BOGOTA_TZ)   # serve stats start around here
CACHE_SECONDS = 600
STANDOUT_RATIO = 1.3
EVENT_KEYS = [("aces", "Aces"), ("doubleFaults", "Dobles faltas"), ("breaks", "Breaks"),
              ("tiebreaks", "Tiebreaks")]
_average_cache: Dict[str, Any] = {}


def _num(value: Any) -> Optional[float]:
    try:
        return float(str(value).replace("%", "").strip())
    except (TypeError, ValueError):
        return None


def _int(value: Any) -> Optional[int]:
    n = _num(value)
    return None if n is None else int(round(n))


def _pct(part: Any, total: Any) -> Optional[float]:
    p, t = _num(part), _num(total)
    return round(p / t, 3) if p is not None and t not in (None, 0) else None


def _serve(extra: Dict[str, Any], side: str) -> Dict[str, Any]:
    return ((extra.get("score_stats") or {}).get("serve") or {}).get(side) or {}


def _clean_sets(extra: Dict[str, Any]) -> List[Tuple[int, int]]:
    out = []
    for s in (extra.get("score_stats") or {}).get("sets") or []:
        a, b = _int(s.get("p1")), _int(s.get("p2"))
        if a is None or b is None:
            continue
        if a == 0 and b == 0:                 # placeholder rows seen in the historical files
            continue
        out.append((a, b))
    return out


def _total_points(extra: Dict[str, Any]) -> Optional[Tuple[int, int]]:
    points = (extra.get("score_stats") or {}).get("points") or []
    p1 = p2 = 0
    seen = False
    for row in points:
        a, b = _int(row.get("p1")), _int(row.get("p2"))
        if a is None or b is None:
            continue
        p1, p2, seen = p1 + a, p2 + b, True
    return (p1, p2) if seen else None


def match_row(extra: Dict[str, Any], tournament: str = "", names: Optional[Dict[str, str]] = None,
              match_id: Optional[str] = None, date: Optional[str] = None) -> Dict[str, Any]:
    """The stored stats of one match -> the numbers the report needs. Pure."""
    names = names or {}
    sets = _clean_sets(extra)
    p1_sets = sum(1 for a, b in sets if a > b)
    p2_sets = sum(1 for a, b in sets if b > a)
    tiebreaks = sum(1 for a, b in sets if {a, b} == {6, 7})
    games = sum(a + b for a, b in sets)
    best_of = _int(extra.get("best_of")) or (5 if any(s in (tournament or "").lower() for s in SLAMS) else 3)
    return {
        "matchId": match_id,
        "date": date,
        "tournament": tournament,
        "player1": names.get("player1"),
        "player2": names.get("player2"),
        "sets": [{"p1": a, "p2": b} for a, b in sets],
        "setsWon": {"p1": p1_sets, "p2": p2_sets},
        "bestOf": best_of,
        "tiebreaks": tiebreaks,
        "games": games,
        "points": _total_points(extra),
        "serve": {"p1": _serve(extra, "home"), "p2": _serve(extra, "away")},
        "aces": {"p1": _int((extra.get("score_stats") or {}).get("homeAces")),
                 "p2": _int((extra.get("score_stats") or {}).get("awayAces"))},
    }


def _sum_pair(pair: Dict[str, Any]) -> Optional[int]:
    a, b = pair.get("p1"), pair.get("p2")
    return None if a is None or b is None else a + b


def counts(row: Dict[str, Any]) -> Dict[str, Any]:
    """The match-level counters. `None` when the source did not carry that number."""
    serve1, serve2 = row.get("serve", {}).get("p1", {}), row.get("serve", {}).get("p2", {})
    breaks = None
    if serve1.get("returnGamesWon") is not None and serve2.get("returnGamesWon") is not None:
        breaks = int(serve1["returnGamesWon"]) + int(serve2["returnGamesWon"])
    elif serve1.get("breakPtsWon") is not None and serve2.get("breakPtsWon") is not None:
        breaks = int(serve1["breakPtsWon"]) + int(serve2["breakPtsWon"])
    double_faults = None
    if serve1.get("doubleFaults") is not None and serve2.get("doubleFaults") is not None:
        double_faults = int(serve1["doubleFaults"]) + int(serve2["doubleFaults"])
    aces = _sum_pair(row.get("aces") or {})
    points = row.get("points")
    return {
        "aces": aces,
        "doubleFaults": double_faults,
        "breaks": breaks,
        "tiebreaks": row.get("tiebreaks"),
        "totalGames": row.get("games") if row.get("sets") else None,
        "totalPoints": None if not points else points[0] + points[1],
    }


def atp_averages(rows: List[Dict[str, Any]]) -> Dict[str, Dict[str, Any]]:
    """Average per match of each counter over the matches that carry it."""
    buckets: Dict[str, List[int]] = {k: [] for k, _ in EVENT_KEYS}
    buckets["totalGames"] = []
    for row in rows:
        c = counts(row)
        for key in buckets:
            if c.get(key) is not None:
                buckets[key].append(c[key])
    return {k: {"avg": round(sum(v) / len(v), 2) if v else None, "n": len(v)} for k, v in buckets.items()}


def _player_view(name: Optional[str], side: str, row: Dict[str, Any]) -> Dict[str, Any]:
    serve = row.get("serve", {}).get(side, {})
    points = row.get("points")
    points_won = None if not points else points[0] if side == "p1" else points[1]
    first_in = None
    if serve.get("servePtsTotal") is not None and serve.get("secondServeTotal") is not None:
        first_in = _num(serve["servePtsTotal"]) - _num(serve["secondServeTotal"])
    return {
        "name": name or side,
        "side": side,
        "aces": (row.get("aces") or {}).get(side),
        "doubleFaults": _int(serve.get("doubleFaults")),
        "firstServePct": _pct(first_in, serve.get("servePtsTotal")),
        "firstServeWonPct": _pct(serve.get("firstServeWon"), serve.get("firstServeTotal")),
        "secondServeWonPct": _pct(serve.get("secondServeWon"), serve.get("secondServeTotal")),
        "servePtsWonPct": _pct(serve.get("servePtsWon"), serve.get("servePtsTotal")),
        "holds": _pct(serve.get("serveGamesWon"), serve.get("serveGamesTotal")),
        "firstServeWon": _int(serve.get("firstServeWon")),
        "firstServeTotal": _int(serve.get("firstServeTotal")),
        "secondServeWon": _int(serve.get("secondServeWon")),
        "secondServeTotal": _int(serve.get("secondServeTotal")),
        "servePtsWon": _int(serve.get("servePtsWon")),
        "servePtsTotal": _int(serve.get("servePtsTotal")),
        "breaks": _int(serve.get("returnGamesWon")),
        "breaksPct": _pct(serve.get("returnGamesWon"), serve.get("returnGamesTotal")),
        "breakPointsWon": _int(serve.get("breakPtsWon")),
        "breakPointsTotal": _int(serve.get("breakPtsTotal")),
        "serveGamesWon": _int(serve.get("serveGamesWon")),
        "serveGamesTotal": _int(serve.get("serveGamesTotal")),
        "returnGamesWon": _int(serve.get("returnGamesWon")),
        "returnGamesTotal": _int(serve.get("returnGamesTotal")),
        "pointsWon": points_won,
    }


def match_report(row: Dict[str, Any], avg: Dict[str, Dict[str, Any]]) -> Dict[str, Any]:
    """The report of one finished match: counts, what repeated most, what stood out, what hit, and
    each player's serving numbers."""
    c = counts(row)
    present = [(k, label, c[k]) for k, label in EVENT_KEYS if c.get(k) is not None]
    most = max(present, key=lambda t: t[2]) if present else None

    standout = None
    for key, label in EVENT_KEYS[:3]:                 # aces, double faults, breaks: continuous counters
        value = c.get(key)
        base = (avg.get(key) or {}).get("avg")
        if value is None or not base:
            continue
        ratio = value / base
        if standout is None or ratio > standout["ratio"]:
            standout = {"key": key, "label": label, "value": value,
                        "atpAvg": round(base, 2), "ratio": round(ratio, 2)}
    if standout is not None and standout["ratio"] < STANDOUT_RATIO:
        standout = None

    won = row.get("setsWon") or {}
    played = won.get("p1", 0) + won.get("p2", 0)
    best_of = row.get("bestOf") or 3
    winner_side = "p1" if (won.get("p1") or 0) > (won.get("p2") or 0) else "p2"
    winner_sets = won.get(winner_side) or 0
    loser_sets = won.get("p2" if winner_side == "p1" else "p1") or 0
    first_set = (row.get("sets") or [{}])[0] if row.get("sets") else {}
    lost_first = (first_set.get("p1") is not None and first_set.get("p2") is not None and
                  ((winner_side == "p1" and first_set["p1"] < first_set["p2"]) or
                   (winner_side == "p2" and first_set["p2"] < first_set["p1"])))

    hits = [
        {"key": "tiebreak", "label": "Hubo tiebreak", "value": (row.get("tiebreaks") or 0) > 0},
        {"key": "decidingSet", "label": "Set decisivo", "value": played == best_of},
        {"key": "straightSets", "label": "Sets corridos", "value": winner_sets == (3 if best_of >= 5 else 2) and loser_sets == 0},
        {"key": "comeback", "label": "Remontada", "value": bool(lost_first)},
    ]
    if best_of < 5 and c.get("totalGames") is not None:
        hits.append({"key": "over225Games", "label": "Más de 22.5 games", "value": c["totalGames"] >= 23})

    return {
        "matchId": row.get("matchId"), "date": row.get("date"), "tournament": row.get("tournament"),
        "player1": row.get("player1"), "player2": row.get("player2"),
        "score": f"{won.get('p1', 0)}-{won.get('p2', 0)}", "bestOf": best_of,
        "sets": row.get("sets"),
        "counts": c,
        "mostFrequent": None if most is None else {"key": most[0], "label": most[1], "value": most[2]},
        "standout": standout,
        "hits": hits,
        "players": [_player_view(row.get("player1"), "p1", row), _player_view(row.get("player2"), "p2", row)],
        "note": ("Cuenta lo que el partido dio a partir de las estadísticas guardadas. La más repetida suele "
                 "ser los aces o los breaks; lo que discrimina es la que se salió de lo normal para el ATP. "
                 "Información descriptiva, no medida contra la cuota: no es una señal de apuesta."),
    }


# --------------------------------------------------------------------------- DB

def _scan_rows(db: Session) -> List[Dict[str, Any]]:
    """Every finished tennis match since 2024 with stored stats, for the ATP averages. Cached."""
    now = time.time()
    hit = _average_cache.get("scan")
    if hit and now - hit["at"] < CACHE_SECONDS:
        return hit["data"]
    sport = db.query(Sport).filter(Sport.code == "tennis").first()
    if sport is None:
        return []
    matches = (db.query(Match).filter(
        Match.sport_id == sport.id, Match.status == "FINISHED",
        Match.match_date >= AVG_START,
        Match.extra_data["score_stats"].isnot(None))
        .order_by(Match.match_date.desc()).all())
    rows = [match_row(m.extra_data or {}) for m in matches]
    _average_cache["scan"] = {"at": now, "data": rows}
    return rows


def _row_for_match(db: Session, m: Match) -> Dict[str, Any]:
    links = (db.query(MatchCompetitor).options(joinedload(MatchCompetitor.competitor))
             .filter(MatchCompetitor.match_id == m.id).all())
    names = {mc.side: (mc.competitor.name if mc.competitor else None) for mc in links}
    return match_row(m.extra_data or {}, tournament=m.league.name if m.league else "",
                     names=names, match_id=m.external_id,
                     date=to_bogota(m.match_date).strftime("%Y-%m-%d"))


def report_for_match(db: Session, external_id: str) -> Optional[Dict[str, Any]]:
    """The report of one tennis match; `report` is None until it is finished."""
    m = db.query(Match).filter(Match.external_id == external_id).first()
    if m is None or m.sport is None or m.sport.code != "tennis":
        return None
    row = _row_for_match(db, m)
    body = {
        "matchId": m.external_id, "status": m.status,
        "player1": row.get("player1"), "player2": row.get("player2"),
        "tournament": row.get("tournament"),
        "report": None,
        "note": "El resumen se calcula cuando el partido termina.",
    }
    if m.status == "FINISHED":
        avg = atp_averages(_scan_rows(db))
        body["report"] = match_report(row, avg)
        body["note"] = body["report"]["note"]
    return body
