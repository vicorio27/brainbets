"""What each football team does, by part of the match and by stat (descriptive only).

Two questions, both answered from what is already stored (2022-23 onwards: goals minutes and
`team_stats`):

1. In which 15-minute segments does a team score/concede? (`team_segment_profile`)
2. What did the match give: goals, corners, cards, fouls, shots... and which of those was the most
   frequent in the match, and which one stood out against the league's average? (`match_report`)

Everything here only reads PostgreSQL and only describes numbers. It is NOT a betting signal: the
price already knows these numbers, and the football `_minutes` test found that a team's own minute
pattern forecast WHEN goals fall worse than the league's (see `football_simulation_service.py` and
AGENTS.md 2026-11-23). The UI must say that.

The segment grid (7 segments, `90+` split off) is a NEW definition on purpose: the 6 bands in
`football_simulation_service.BANDS` are a frozen, measured spec and are not touched.

    goals:     [{m: minute, x: stoppage, s: home|away (the side that SCORED), k: g|p|o}]
    reds:      [{m, s}]
    halftime:  {home, away}
    team_stats:{home: {...}, away: {...}}   snake_case numeric values (corner_kicks, fouls, xg...)
"""
import re
import time
import unicodedata
from datetime import datetime
from typing import Any, Dict, Iterable, List, Optional, Tuple
from uuid import UUID

from sqlalchemy import or_
from sqlalchemy.orm import Session, joinedload

from src.domain.models import League, Match, MatchCompetitor, MatchScore
from src.timezone import BOGOTA_TZ, to_bogota

# The 7 segments. `(lo, hi)`; None = from lo on. Read them with `segment_of`, never by hand.
SEGMENTS: List[Tuple[int, Optional[int]]] = [(0, 15), (16, 30), (31, 45), (46, 60), (61, 75), (76, 90), (90, None)]
SEGMENT_LABELS = ["0-15", "16-30", "31-45", "46-60", "61-75", "76-90", "90+"]
WINDOW = 30              # matches per team, newest first
MIN_N = 10               # fewer than this: "muestra insuficiente"
STANDOUT_RATIO = 1.3     # a stat must be 30% above its league's average to be named
COVER_MIN_N = 20         # to claim "covered all 7" on the last 30, need this many matches
DEFAULT_LEAGUES = ["La Liga", "Premier League", "Champions League"]
WINDOW_START = datetime(2022, 7, 1, tzinfo=BOGOTA_TZ)   # 2022-23, the first season with events
CACHE_SECONDS = 600

# Counts shown in the per-match report, in tie-break priority order.
COUNT_KEYS = [("fouls", "Faltas"), ("shots", "Tiros"), ("corners", "Córners"),
              ("cards", "Tarjetas"), ("offsides", "Fueras de juego"), ("goals", "Goles")]

_segment_cache: Dict[str, Any] = {}


# --------------------------------------------------------------------------- pure: segments and profile

def segment_of(goal: Dict[str, Any]) -> int:
    """Which of the 7 segments a goal falls in. The first half's stoppage time belongs to 31-45."""
    minute = int(goal.get("m") or 0)
    extra = int(goal.get("x") or 0)
    if minute <= 15:
        return 0
    if minute <= 30:
        return 1
    if minute <= 45:
        return 2
    if minute <= 60:
        return 3
    if minute <= 75:
        return 4
    if minute < 90:
        return 5
    if minute == 90 and extra == 0:
        return 5
    return 6                                   # 90 with stoppage, or 91+


def segments_by_side(goals: Optional[List[Dict[str, Any]]], side: str) -> set:
    """Set of segments in which `side` (home|away) scored at least once. Penalties and own goals count
    for the side the source credits them to, exactly as stored (no inversion)."""
    return {segment_of(g) for g in (goals or []) if g.get("s") == side}


def _other(side: str) -> str:
    return "away" if side == "home" else "home"


def _pct(count: int, n: int) -> Optional[float]:
    return round(count / n, 3) if n else None


def _team_scores(row: Dict[str, Any]) -> Optional[Tuple[int, int]]:
    side = row.get("side")
    h, a = row.get("homeScore"), row.get("awayScore")
    if side is None or h is None or a is None:
        return None
    return (int(h), int(a)) if side == "home" else (int(a), int(h))


def team_segment_profile(rows: List[Dict[str, Any]]) -> Dict[str, Any]:
    """Per-team goal pattern by segment. `rows` are the team's matches, newest first, each with its
    `side`; only rows that actually carry `goals` (present, even empty) enter the denominator."""
    valid = [r for r in rows if r.get("goals") is not None and r.get("side")]
    n = len(valid)
    out: Dict[str, Any] = {"n": n, "labels": SEGMENT_LABELS, "insufficient": n < MIN_N,
                           "scoredPct": [None] * 7, "concededPct": [None] * 7,
                           "scoredCount": [None] * 7, "concededCount": [None] * 7,
                           "scoredGoals": [None] * 7, "concededGoals": [None] * 7,
                           "scoredInLast10": [False] * 7,
                           "coveredLast30": None, "coveredAll30": False,
                           "coveredLast10": None, "coveredAll10": False,
                           "bestMatch": None,
                           "scoredBothHalvesPct": None, "over05FirstHalfPct": None,
                           "over05SecondHalfPct": None,
                           "scoredBothHalvesCount": None, "over05FirstHalfCount": None,
                           "over05SecondHalfCount": None}
    if not valid:
        return out

    mine = [segments_by_side(r["goals"], r["side"]) for r in valid]
    rival = [segments_by_side(r["goals"], _other(r["side"])) for r in valid]

    scored_hits = [0] * 7
    conceded_hits = [0] * 7
    scored_goals = [0] * 7
    conceded_goals = [0] * 7
    for r in valid:
        for g in r["goals"]:
            i = segment_of(g)
            if g.get("s") == r["side"]:
                scored_goals[i] += 1
            else:
                conceded_goals[i] += 1
    for segs in mine:
        for i in segs:
            scored_hits[i] += 1
    for segs in rival:
        for i in segs:
            conceded_hits[i] += 1

    union_all = set().union(*mine) if mine else set()
    last10 = mine[:10]
    union10 = set().union(*last10) if last10 else set()

    both_halves = sum(1 for s in mine if s & {0, 1, 2} and s & {3, 4, 5, 6})
    first_goal = sum(1 for s, rv in zip(mine, rival) if (s | rv) & {0, 1, 2})
    second_goal = sum(1 for s, rv in zip(mine, rival) if (s | rv) & {3, 4, 5, 6})

    best = None
    best_row = None
    for row, segs in zip(valid, mine):
        if best is None or len(segs) > best:
            best, best_row = len(segs), (row, segs)
    if best_row:
        row, segs = best_row
        score = _team_scores(row)
        opp = row.get("away") if row.get("side") == "home" else row.get("home")
        best = {"date": row.get("date"), "opponent": opp,
                "score": f"{score[0]}-{score[1]}" if score else None,
                "count": len(segs), "segments": [SEGMENT_LABELS[i] for i in sorted(segs)]}

    out.update({
        "scoredPct": [_pct(c, n) for c in scored_hits],
        "concededPct": [_pct(c, n) for c in conceded_hits],
        "scoredCount": scored_hits,
        "concededCount": conceded_hits,
        "scoredGoals": scored_goals,
        "concededGoals": conceded_goals,
        "scoredInLast10": [i in union10 for i in range(7)],
        "coveredLast30": len(union_all),
        "coveredAll30": len(union_all) == 7 and n >= COVER_MIN_N,
        "coveredLast10": len(union10),
        "coveredAll10": len(union10) == 7 and len(last10) >= 8,
        "bestMatch": best,
        "scoredBothHalvesPct": _pct(both_halves, n),
        "over05FirstHalfPct": _pct(first_goal, n),
        "over05SecondHalfPct": _pct(second_goal, n),
        "scoredBothHalvesCount": both_halves,
        "over05FirstHalfCount": first_goal,
        "over05SecondHalfCount": second_goal,
    })
    if n < MIN_N:
        # Not enough to say anything about this team: show the sample, never the numbers.
        out["scoredPct"] = [None] * 7
        out["concededPct"] = [None] * 7
        for k in ("scoredCount", "concededCount", "scoredGoals", "concededGoals"):
            out[k] = [None] * 7
        for k in ("scoredBothHalvesPct", "over05FirstHalfPct", "over05SecondHalfPct",
                  "coveredLast30", "coveredLast10",
                  "scoredBothHalvesCount", "over05FirstHalfCount", "over05SecondHalfCount"):
            out[k] = None
        out["bestMatch"] = None
    return out


# --------------------------------------------------------------------------- pure: per-team metrics

def _pair(row: Dict[str, Any], key: str) -> Optional[Tuple[float, float]]:
    """(mine, rival) of a `team_stats` value, or None when either side is missing."""
    ts = row.get("team_stats") or {}
    h = (ts.get("home") or {}).get(key)
    a = (ts.get("away") or {}).get(key)
    if h is None or a is None:
        return None
    h, a = float(h), float(a)
    return (h, a) if row.get("side") == "home" else (a, h)


def _total(row: Dict[str, Any], key: str) -> Optional[float]:
    ts = row.get("team_stats") or {}
    h = (ts.get("home") or {}).get(key)
    a = (ts.get("away") or {}).get(key)
    return None if h is None or a is None else float(h) + float(a)


def _reds(row: Dict[str, Any]) -> Optional[bool]:
    """Was there a red card? None when the match has no card data either way."""
    reds = row.get("reds")
    if reds is not None:
        return len(reds) > 0
    total = _total(row, "red_cards")
    return None if total is None else total > 0


def _row(key: str, label: str, value: Any, n: int, unit: str,
         count: Optional[int] = None, total: Optional[float] = None) -> Dict[str, Any]:
    """One metric row. `count` is the raw number behind a percentage (x of n); `total` is the sum
    behind an average, so the UI can show the quantity and not only the ratio."""
    return {"key": key, "label": label, "value": value, "n": n, "unit": unit,
            "count": count, "total": total}


def _pct_row(key: str, label: str, count: Optional[int], n: int) -> Dict[str, Any]:
    if count is None:
        return _row(key, label, None, n, "pct", count=None)
    return _row(key, label, _pct(count, n), n, "pct", count=count)


def _avg_row(key: str, label: str, values: List[float], digits: int = 2,
             total: bool = True) -> Dict[str, Any]:
    return _row(key, label, _avg(values, digits), len(values), "avg",
                total=round(sum(values), 2) if total and values else None)


def _avg(values: List[float], digits: int = 2) -> Optional[float]:
    return round(sum(values) / len(values), digits) if values else None


def _pairs(rows: List[Dict[str, Any]], key: str) -> List[Tuple[float, float]]:
    out = []
    for row in rows:
        pair = _pair(row, key)
        if pair is not None:
            out.append(pair)
    return out


def team_card_profile(rows: List[Dict[str, Any]]) -> Dict[str, Any]:
    """When a team's own cards arrive (7 segments) and how early it makes its first change.
    Only matches that carry `cards` / `subs` (present, even empty) enter each denominator."""
    card_rows = [r for r in rows if r.get("cards") is not None and r.get("side")]
    n = len(card_rows)
    own_seg = [0] * 7
    any_seg = [0] * 7
    first_minutes: List[int] = []
    for r in card_rows:
        own = [c for c in r["cards"] if c.get("s") == r.get("side")]
        for i in {segment_of(c) for c in own}:
            own_seg[i] += 1
        for i in {segment_of(c) for c in r["cards"]}:
            any_seg[i] += 1
        if own:
            first_minutes.append(min(int(c.get("m") or 0) for c in own))
    sub_rows = [r for r in rows if r.get("subs") is not None and r.get("side")]
    first_subs: List[int] = []
    for r in sub_rows:
        own = [s for s in r["subs"] if s.get("s") == r.get("side")]
        if own:
            first_subs.append(min(int(s.get("m") or 0) for s in own))
    first_half = sum(1 for r in card_rows
                     if any(c.get("s") == r.get("side") and segment_of(c) <= 2 for c in r["cards"]))
    last_15 = sum(1 for r in card_rows
                  if any(c.get("s") == r.get("side") and segment_of(c) >= 5 for c in r["cards"]))
    subs_before_60 = sum(1 for m in first_subs if m < 60)
    return {
        "n": n,
        "cardsSegmentsPct": [_pct(c, n) for c in own_seg],
        "anyCardsSegmentsPct": [_pct(c, n) for c in any_seg],
        "cardsFirstHalfPct": _pct(first_half, n),
        "cardsFirstHalfCount": first_half,
        "cardsLast15Pct": _pct(last_15, n),
        "cardsLast15Count": last_15,
        "avgFirstCardMinute": _avg([float(m) for m in first_minutes], 0),
        "nFirstCards": len(first_minutes),
        "nSubs": len(sub_rows),
        "avgFirstSubMinute": _avg([float(m) for m in first_subs], 0),
        "nFirstSubs": len(first_subs),
        "subsBefore60Pct": _pct(subs_before_60, len(sub_rows)),
        "subsBefore60Count": subs_before_60,
    }


def _match_card_counts(row: Dict[str, Any]) -> Optional[Tuple[int, int, int]]:
    """(cards, yellows, reds) of one match, from the event list or from `team_stats`."""
    cards = row.get("cards")
    if cards is not None:
        yellows = sum(1 for c in cards if c.get("t") == "yellow")
        reds = sum(1 for c in cards if c.get("t") in ("red", "secondYellow"))
        return len(cards), yellows, reds
    y, r = _total(row, "yellow_cards"), _total(row, "red_cards")
    if y is None or r is None:
        return None
    return int(round(y + r)), int(round(y)), int(round(r))


def _ref_display(name: Optional[str]) -> Optional[str]:
    return str(name).split(",")[0].strip() if name else None


def _ref_key(name: Optional[str]) -> str:
    """Same referee written 'Clement Turpin' or 'Clement Turpin, France' has to land in one bucket."""
    if not name:
        return ""
    base = unicodedata.normalize("NFKD", str(name).split(",")[0]).encode("ascii", "ignore").decode("ascii")
    return " ".join(re.findall(r"[a-z]+", base.lower()))


def _ref_parts(name: Optional[str]) -> tuple:
    tokens = _ref_key(name).split()
    return (tokens[-1], tokens[0][0]) if tokens else ("", "")


def _same_referee(a: Optional[str], b: Optional[str]) -> bool:
    """Same surname and first initial, so 'F. Zwayer' and 'Felix Zwayer' count together
    (the historical files abbreviate the first name; the API spells it out)."""
    last_a, initial_a = _ref_parts(a)
    last_b, initial_b = _ref_parts(b)
    return bool(last_a) and last_a == last_b and initial_a == initial_b


def referee_profile(rows: List[Dict[str, Any]], name: Optional[str]) -> Optional[Dict[str, Any]]:
    """What that referee's matches usually carry (cards, fouls, reds), from the same league scan."""
    if not _ref_key(name):
        return None
    same = [r for r in rows if _same_referee(r.get("referee"), name)]
    if not same:
        return None
    cards, yellows, reds, fouls = [], [], [], []
    for r in same:
        c = _match_card_counts(r)
        if c is not None:
            cards.append(c[0])
            yellows.append(c[1])
            reds.append(c[2])
        f = _total(r, "fouls")
        if f is not None:
            fouls.append(f)
    n = len(cards)
    return {
        "name": _ref_display(name),
        "n": n,
        "matches": len(same),
        "cardsAvg": _avg(cards, 1),
        "yellowAvg": _avg(yellows, 1),
        "redPct": _pct(sum(1 for x in reds if x > 0), n),
        "foulsAvg": _avg(fouls, 1),
        "insufficient": n < 5,
    }


def team_metric_rows(rows: List[Dict[str, Any]]) -> Dict[str, Any]:
    """§4 grouped metrics of one team: results, goals, segments, corners, cards/fouls, shots/xG.
    Each row carries its own `n`, which only counts matches that have the data it needs."""
    profile = team_segment_profile(rows)
    scored = [(s, r) for s, r in (_team_scores(x) for x in rows) if s is not None]
    n_score = len(scored)

    wins = sum(1 for s, r in scored if s > r)
    draws = sum(1 for s, r in scored if s == r)
    losses = sum(1 for s, r in scored if s < r)
    home_scored = []
    away_scored = []
    for x in rows:
        pair = _team_scores(x)
        if pair is None:
            continue
        (home_scored if x.get("side") == "home" else away_scored).append(pair)

    ht_rows = []
    for x in rows:
        sc = _team_scores(x)
        ht = x.get("halftime") or {}
        hh, ha = ht.get("home"), ht.get("away")
        if sc is None or hh is None or ha is None:
            continue
        my_ht, rv_ht = (int(hh), int(ha)) if x.get("side") == "home" else (int(ha), int(hh))
        ht_rows.append((my_ht, rv_ht, sc[0], sc[1]))

    n_goals = sum(1 for x in rows if x.get("goals") is not None)
    pens = sum(1 for x in rows for g in (x.get("goals") or []) if g.get("k") == "p" and g.get("s") == x.get("side"))
    owns = sum(1 for x in rows for g in (x.get("goals") or []) if g.get("k") == "o" and g.get("s") == x.get("side"))

    corners = _pairs(rows, "corner_kicks")
    cards_total = _pairs(rows, "yellow_cards")
    cards_pair = []
    for x in rows:
        y = _pair(x, "yellow_cards")
        r = _pair(x, "red_cards")
        if y is not None and r is not None:
            cards_pair.append((y[0] + r[0], y[1] + r[1]))
    reds_known = [v for v in (_reds(x) for x in rows) if v is not None]
    fouls_total = [v for v in (_total(x, "fouls") for x in rows) if v is not None]
    shots = _pairs(rows, "total_shots")
    on_target = _pairs(rows, "shots_on_goal")
    xg = _pairs(rows, "expected_goals")
    possession = _pairs(rows, "ball_possession")
    offsides = _pairs(rows, "offsides")
    saved_pairs = _pairs(rows, "goalkeeper_saves")
    prevented = _pairs(rows, "goals_prevented")
    inside = _pairs(rows, "shots_insidebox")
    outside = _pairs(rows, "shots_outsidebox")
    blocked = _pairs(rows, "blocked_shots")
    pass_acc = []
    for x in rows:
        acc, total = _pair(x, "passes_accurate"), _pair(x, "total_passes")
        if acc is not None and total is not None and total[0]:
            pass_acc.append((acc[0], total[0]))
    card_profile = team_card_profile(rows)

    home_wins = sum(1 for s, r in home_scored if s > r)
    away_wins = sum(1 for s, r in away_scored if s > r)
    ht_lead_wins = sum(1 for a, b, s, r in ht_rows if a > b and s > r)
    ht_comebacks = sum(1 for a, b, s, r in ht_rows if a < b and s > r)
    over05 = sum(1 for s, r in scored if s + r >= 1)
    over15 = sum(1 for s, r in scored if s + r >= 2)
    over25 = sum(1 for s, r in scored if s + r >= 3)
    btts = sum(1 for s, r in scored if s > 0 and r > 0)
    clean = sum(1 for _, r in scored if r == 0)
    no_goal = sum(1 for s, _ in scored if s == 0)
    over75 = sum(1 for a, b in corners if a + b >= 8)
    over85 = sum(1 for a, b in corners if a + b >= 9)
    over95 = sum(1 for a, b in corners if a + b >= 10)
    over105 = sum(1 for a, b in corners if a + b >= 11)
    over115 = sum(1 for a, b in corners if a + b >= 12)
    over35c = sum(1 for a, b in cards_pair if a + b >= 4)
    over45c = sum(1 for a, b in cards_pair if a + b >= 5)
    reds_n = sum(1 for v in reds_known if v)
    pass_pct = _pct(sum(a for a, _ in pass_acc), sum(b for _, b in pass_acc)) if pass_acc else None

    groups = [
        {"key": "result", "label": "Resultado", "rows": [
            _pct_row("winPct", "Ganados", wins, n_score),
            _pct_row("drawPct", "Empates", draws, n_score),
            _pct_row("lossPct", "Perdidos", losses, n_score),
            _pct_row("homeWinPct", "Ganados de local", home_wins, len(home_scored)),
            _pct_row("awayWinPct", "Ganados de visitante", away_wins, len(away_scored)),
            _pct_row("halftimeLeadWinPct", "Ganaba al descanso y ganó", ht_lead_wins, len(ht_rows)),
            _pct_row("comebackPct", "Perdía al descanso y ganó", ht_comebacks, len(ht_rows)),
        ]},
        {"key": "goals", "label": "Goles", "rows": [
            _avg_row("goalsForAvg", "Goles a favor por partido", [s for s, _ in scored]),
            _avg_row("goalsAgainstAvg", "Goles en contra por partido", [r for _, r in scored]),
            _pct_row("over05", "Más de 0.5 goles en el partido", over05, n_score),
            _pct_row("over15", "Más de 1.5 goles en el partido", over15, n_score),
            _pct_row("over25", "Más de 2.5 goles en el partido", over25, n_score),
            _pct_row("btts", "Marcan los dos", btts, n_score),
            _pct_row("cleanSheetPct", "Valla invicta", clean, n_score),
            _pct_row("failedToScorePct", "Se quedó sin marcar", no_goal, n_score),
            _row("penaltiesFor", "Penales a favor (marcados)", pens, n_goals, "count"),
            _row("ownGoalsFor", "Autogoles a favor", owns, n_goals, "count"),
        ]},
        {"key": "segments", "label": "Tramos de gol", "rows": [
            _pct_row("scoredBothHalvesPct", "Marcó en los dos tiempos",
                     profile["scoredBothHalvesCount"], profile["n"]),
            _pct_row("over05FirstHalfPct", "Hubo gol en el 1T (cualquiera)",
                     profile["over05FirstHalfCount"], profile["n"]),
            _pct_row("over05SecondHalfPct", "Hubo gol en el 2T (cualquiera)",
                     profile["over05SecondHalfCount"], profile["n"]),
            _row("coveredLast30", "Tramos cubiertos en los últimos 30", profile["coveredLast30"], profile["n"], "count"),
            _row("coveredLast10", "Tramos cubiertos en los últimos 10", profile["coveredLast10"], min(profile["n"], 10), "count"),
        ]},
        {"key": "corners", "label": "Córners", "rows": [
            _avg_row("cornersForAvg", "Córners a favor por partido", [a for a, _ in corners]),
            _avg_row("cornersAgainstAvg", "Córners en contra por partido", [b for _, b in corners]),
            _pct_row("over75Corners", "Más de 7.5 córners en el partido", over75, len(corners)),
            _pct_row("over85Corners", "Más de 8.5 córners en el partido", over85, len(corners)),
            _pct_row("over95Corners", "Más de 9.5 córners en el partido", over95, len(corners)),
            _pct_row("over105Corners", "Más de 10.5 córners en el partido", over105, len(corners)),
            _pct_row("over115Corners", "Más de 11.5 córners en el partido", over115, len(corners)),
        ]},
        {"key": "cards", "label": "Tarjetas y faltas", "rows": [
            _avg_row("yellowAvg", "Amarillas propias por partido", [a for a, _ in cards_total]),
            _avg_row("cardsTotalAvg", "Tarjetas del partido (ambos)", [a + b for a, b in cards_pair]),
            _pct_row("over35Cards", "Más de 3.5 tarjetas en el partido", over35c, len(cards_pair)),
            _pct_row("over45Cards", "Más de 4.5 tarjetas en el partido", over45c, len(cards_pair)),
            _pct_row("redCardMatchPct", "Hubo expulsión en el partido", reds_n, len(reds_known)),
            _avg_row("foulsAvg", "Faltas del partido (ambos)", fouls_total),
        ]},
        {"key": "cardsTiming", "label": "Cuándo llegan las tarjetas y los cambios", "rows": [
            _pct_row("cardsFirstHalfPct", "Con tarjeta propia antes del descanso",
                     card_profile["cardsFirstHalfCount"], card_profile["n"]),
            _pct_row("cardsLast15Pct", "Con tarjeta propia en los últimos 15 minutos",
                     card_profile["cardsLast15Count"], card_profile["n"]),
            _row("avgFirstCardMinute", "Minuto medio de su primera tarjeta",
                 card_profile["avgFirstCardMinute"], card_profile["nFirstCards"], "avg"),
            _pct_row("subsBefore60Pct", "Hace un cambio antes del minuto 60",
                     card_profile["subsBefore60Count"], card_profile["nSubs"]),
            _row("avgFirstSubMinute", "Minuto medio de su primer cambio",
                 card_profile["avgFirstSubMinute"], card_profile["nFirstSubs"], "avg"),
        ]},
        {"key": "shots", "label": "Tiros y xG", "rows": [
            _avg_row("shotsAvg", "Tiros por partido", [a for a, _ in shots]),
            _avg_row("shotsOnGoalAvg", "Tiros a puerta por partido", [a for a, _ in on_target]),
            _avg_row("xgForAvg", "xG a favor por partido", [a for a, _ in xg]),
            _avg_row("xgAgainstAvg", "xG en contra por partido", [b for _, b in xg]),
            _avg_row("possessionAvg", "Posesión (%)", [a for a, _ in possession], 1, total=False),
            _avg_row("offsidesAvg", "Fueras de juego por partido", [a for a, _ in offsides]),
        ]},
        {"key": "deeper", "label": "Portería y uso del balón", "rows": [
            _avg_row("savesAvg", "Paradas del portero por partido", [a for a, _ in saved_pairs]),
            _avg_row("goalsPreventedAvg", "Goles evitados por el portero", [a for a, _ in prevented]),
            _row("passAccuracyPct", "Precisión de pase", pass_pct, len(pass_acc), "pct"),
            _avg_row("shotsInsideBoxAvg", "Tiros dentro del área por partido", [a for a, _ in inside]),
            _avg_row("shotsOutsideBoxAvg", "Tiros fuera del área por partido", [a for a, _ in outside]),
            _avg_row("blockedShotsAvg", "Tiros bloqueados por partido", [a for a, _ in blocked]),
        ]},
    ]
    return {"groups": groups}


# --------------------------------------------------------------------------- pure: per-match report

def _match_goals(row: Dict[str, Any]) -> Optional[int]:
    h, a = row.get("homeScore"), row.get("awayScore")
    if h is not None and a is not None:
        return int(h) + int(a)
    goals = row.get("goals")
    return len(goals) if goals is not None else None


def league_averages(rows: Iterable[Dict[str, Any]]) -> Dict[str, Dict[str, Any]]:
    """Average per match of each count in a league, over the matches that have the stat."""
    goals, corners, cards, fouls, shots, offsides = [], [], [], [], [], []
    for row in rows:
        g = _match_goals(row)
        if g is not None:
            goals.append(g)
        c = _total(row, "corner_kicks")
        if c is not None:
            corners.append(c)
        y, r = _total(row, "yellow_cards"), _total(row, "red_cards")
        if y is not None and r is not None:
            cards.append(y + r)
        f = _total(row, "fouls")
        if f is not None:
            fouls.append(f)
        sh = _total(row, "total_shots")
        if sh is not None:
            shots.append(sh)
        off = _total(row, "offsides")
        if off is not None:
            offsides.append(off)
    return {k: {"avg": _avg(v), "n": len(v)} for k, v in (
        ("goals", goals), ("corners", corners), ("cards", cards),
        ("fouls", fouls), ("shots", shots), ("offsides", offsides))}


def _max_segments(row: Dict[str, Any]) -> Optional[Dict[str, Any]]:
    goals = row.get("goals")
    if goals is None:
        return None
    best = None
    for side, name in (("home", row.get("home")), ("away", row.get("away"))):
        segs = segments_by_side(goals, side)
        if best is None or len(segs) > best["count"]:
            best = {"side": side, "team": name, "count": len(segs),
                    "segments": [SEGMENT_LABELS[i] for i in sorted(segs)]}
    return best


def match_report(row: Dict[str, Any], avg: Dict[str, Dict[str, Any]]) -> Dict[str, Any]:
    """What happened in one finished match: the counts, the most frequent one, the one that stands
    out against its league's average (ratio >= STANDOUT_RATIO) and what "hit" (over 2.5, btts...)."""
    goals = _match_goals(row)
    corners = _total(row, "corner_kicks")
    y, r = _total(row, "yellow_cards"), _total(row, "red_cards")
    cards = (y or 0) + (r or 0) if y is not None and r is not None else None
    counts = {
        "goals": goals,
        "corners": None if corners is None else int(corners),
        "cards": None if cards is None else int(cards),
        "fouls": _int_or_none(_total(row, "fouls")),
        "shots": _int_or_none(_total(row, "total_shots")),
        "offsides": _int_or_none(_total(row, "offsides")),
    }

    present = [(k, lab, counts[k]) for k, lab in COUNT_KEYS if counts.get(k) is not None]
    most = max(present, key=lambda t: t[2]) if present else None

    standout = None
    for key, label in COUNT_KEYS:
        value = counts.get(key)
        base = (avg.get(key) or {}).get("avg")
        if value is None or not base:
            continue
        ratio = value / base
        if standout is None or ratio > standout["ratio"]:
            standout = {"key": key, "label": label, "value": value, "leagueAvg": round(base, 2),
                        "ratio": round(ratio, 2)}
    if standout is not None and standout["ratio"] < STANDOUT_RATIO:
        standout = None

    h, a = row.get("homeScore"), row.get("awayScore")
    hits = []
    if h is not None and a is not None:
        hits.append({"key": "over25", "label": "Más de 2.5 goles", "value": h + a >= 3})
        hits.append({"key": "btts", "label": "Marcan los dos", "value": h > 0 and a > 0})
        ht = row.get("halftime") or {}
        hh, ha = ht.get("home"), ht.get("away")
        if hh is not None and ha is not None:
            comeback = (hh > ha and a > h) or (ha > hh and h > a)
            hits.append({"key": "comeback", "label": "Remontada", "value": comeback})
    red = _reds(row)
    if red is not None:
        hits.append({"key": "red", "label": "Expulsión", "value": red})
    gs = row.get("goals") or []
    if row.get("goals") is not None:
        hits.append({"key": "penalty", "label": "Penal marcado", "value": any(g.get("k") == "p" for g in gs)})
        hits.append({"key": "ownGoal", "label": "Autogol", "value": any(g.get("k") == "o" for g in gs)})

    return {
        "matchId": row.get("matchId"), "date": row.get("date"),
        "home": row.get("home"), "away": row.get("away"),
        "score": f"{h}-{a}" if h is not None and a is not None else None,
        "counts": counts,
        "referee": _ref_display(row.get("referee")),
        "mostFrequent": None if most is None else {"key": most[0], "label": most[1], "value": most[2]},
        "standout": standout,
        "hits": hits,
        "maxSegmentsBySide": _max_segments(row),
        "note": ("La más frecuente suele ser las faltas: es la respuesta literal a «qué se dio más». "
                 "Lo que discrimina es la que se dio más de lo normal para la liga."),
    }


def _int_or_none(v: Optional[float]) -> Optional[int]:
    return None if v is None else int(round(v))


def dominant_summary(reports: List[Dict[str, Any]]) -> Dict[str, Any]:
    """Aggregate of a team's match reports: which stat led most often, averages, and hit rates."""
    n = len(reports)
    if not n:
        return {"n": 0, "standoutPct": {}, "mostLed": None, "countsAvg": {}, "hitsPct": {}}

    standouts: Dict[str, int] = {}
    count_totals: Dict[str, List[float]] = {}
    hit_totals: Dict[str, Tuple[str, int]] = {}
    for rep in reports:
        st = rep.get("standout")
        if st:
            standouts[st["key"]] = standouts.get(st["key"], 0) + 1
        for k, v in (rep.get("counts") or {}).items():
            if v is not None:
                count_totals.setdefault(k, []).append(v)
        for hit in rep.get("hits") or []:
            label, count = hit_totals.get(hit["key"], (hit["label"], 0))
            hit_totals[hit["key"]] = (label, count + (1 if hit["value"] else 0))

    most_led = None
    if standouts:
        key = max(standouts, key=lambda k: standouts[k])
        label = dict(COUNT_KEYS).get(key, key)
        most_led = {"key": key, "label": label, "count": standouts[key],
                    "pct": _pct(standouts[key], n)}

    return {
        "n": n,
        "standoutPct": {k: _pct(v, n) for k, v in standouts.items()},
        "mostLed": most_led,
        "countsAvg": {k: _avg(v) for k, v in count_totals.items()},
        "hitsPct": {k: {"label": lab, "pct": _pct(c, n), "n": n} for k, (lab, c) in hit_totals.items()},
    }


# --------------------------------------------------------------------------- DB: rows

def _row_from_match(m: Match, side: Optional[str], score: Optional[MatchScore],
                    meta: Dict[str, Any]) -> Dict[str, Any]:
    extra = m.extra_data or {}
    return {
        "matchId": m.external_id or str(m.id),
        "date": to_bogota(m.match_date).strftime("%Y-%m-%d"),
        "home": meta.get("home"), "away": meta.get("away"),
        "homeId": meta.get("homeId"), "awayId": meta.get("awayId"),
        "homeScore": None if score is None else score.home_score,
        "awayScore": None if score is None else score.away_score,
        "side": side,
        "goals": extra.get("goals"),
        "reds": extra.get("reds"),
        "cards": extra.get("cards"),
        "subs": extra.get("subs"),
        "referee": extra.get("referee"),
        "halftime": extra.get("halftime"),
        "team_stats": extra.get("team_stats"),
    }


def _full_time(scores: Iterable[MatchScore]) -> Optional[MatchScore]:
    return next((s for s in scores if s.period == "FULL_TIME"), None)


def _team_rows(db: Session, competitor_id, league_id, before: datetime, limit: int) -> List[Dict[str, Any]]:
    """The team's last `limit` finished matches in this league before `before`, newest first."""
    rows = (db.query(Match, MatchCompetitor.side, MatchScore.home_score, MatchScore.away_score)
            .join(MatchCompetitor, MatchCompetitor.match_id == Match.id)
            .join(MatchScore, (MatchScore.match_id == Match.id) & (MatchScore.period == "FULL_TIME"))
            .filter(MatchCompetitor.competitor_id == competitor_id,
                    Match.league_id == league_id, Match.status == "FINISHED",
                    Match.match_date < before)
            .order_by(Match.match_date.desc()).limit(limit).all())
    ids = [m.id for m, _, _, _ in rows]
    meta = _meta_for(ids, db)
    out = []
    for m, side, hs, as_ in rows:
        sc = MatchScore(home_score=hs, away_score=as_)     # light carrier, only the two numbers are read
        out.append(_row_from_match(m, side, sc, meta.get(m.id, {})))
    return out


def _meta_for(match_ids: List, db: Session) -> Dict[Any, Dict[str, Any]]:
    if not match_ids:
        return {}
    links = (db.query(MatchCompetitor).options(joinedload(MatchCompetitor.competitor))
             .filter(MatchCompetitor.match_id.in_(match_ids)).all())
    out: Dict[Any, Dict[str, Any]] = {}
    for mc in links:
        entry = out.setdefault(mc.match_id, {})
        entry[mc.side] = mc.competitor.name if mc.competitor else None
        entry[f"{mc.side}Id"] = str(mc.competitor_id)
    return out


def _scan_rows(db: Session, league_id) -> List[Dict[str, Any]]:
    """Every finished match of the league since 2022-23 that has goals or team stats, newest first.
    Cached in-process: both the league table and the per-match averages read it."""
    key = f"scan:{league_id}"
    now = time.time()
    hit = _segment_cache.get(key)
    if hit and now - hit["at"] < CACHE_SECONDS:
        return hit["data"]
    matches = (db.query(Match).filter(
        Match.league_id == league_id, Match.status == "FINISHED",
        Match.match_date >= WINDOW_START,
        or_(Match.extra_data["goals"].isnot(None), Match.extra_data["team_stats"].isnot(None)))
        .order_by(Match.match_date.desc()).all())
    ids = [m.id for m in matches]
    meta = _meta_for(ids, db)
    scores = {}
    if ids:
        for s in (db.query(MatchScore).filter(MatchScore.match_id.in_(ids),
                                              MatchScore.period == "FULL_TIME").all()):
            scores[s.match_id] = s
    out = [_row_from_match(m, None, scores.get(m.id), meta.get(m.id, {})) for m in matches]
    _segment_cache[key] = {"at": now, "data": out}
    return out


def _team_block(name: str, rows: List[Dict[str, Any]], avg: Dict[str, Dict[str, Any]]) -> Dict[str, Any]:
    profile = team_segment_profile(rows)
    reports = [match_report(r, avg) for r in rows if r.get("goals") is not None or r.get("team_stats")]
    return {"team": name, "n": profile["n"], "insufficient": profile["insufficient"],
            "segments": profile, "metrics": team_metric_rows(rows),
            "dominant": dominant_summary(reports)}


def _report_row_for_match(m: Match, db: Session) -> Dict[str, Any]:
    links = db.query(MatchCompetitor).options(joinedload(MatchCompetitor.competitor)) \
        .filter(MatchCompetitor.match_id == m.id).all()
    meta = {}
    for mc in links:
        meta[mc.side] = mc.competitor.name if mc.competitor else None
        meta[f"{mc.side}Id"] = str(mc.competitor_id)
    sc = _full_time(m.scores)
    return _row_from_match(m, None, sc, meta)


def metrics_for_match(db: Session, external_id: str) -> Optional[Dict[str, Any]]:
    """Both teams' profiles and metrics going into this fixture (only earlier matches), plus the
    "what the match gave" report and the referee's history when it is already finished."""
    m = db.query(Match).filter(Match.external_id == external_id).first()
    if m is None or m.sport is None or m.sport.code != "football" or not m.league_id:
        return None
    sides = {mc.side: mc for mc in db.query(MatchCompetitor)
             .options(joinedload(MatchCompetitor.competitor))
             .filter(MatchCompetitor.match_id == m.id).all()}
    if "home" not in sides or "away" not in sides:
        return None
    scan = _scan_rows(db, m.league_id)
    avg = league_averages(scan)
    home_rows = _team_rows(db, sides["home"].competitor_id, m.league_id, m.match_date, WINDOW)
    away_rows = _team_rows(db, sides["away"].competitor_id, m.league_id, m.match_date, WINDOW)

    report = None
    if m.status == "FINISHED":
        row = _report_row_for_match(m, db)
        if row.get("goals") is not None or row.get("team_stats"):
            report = match_report(row, avg)

    return {
        "matchId": m.external_id, "league": m.league.name if m.league else None,
        "home": sides["home"].competitor.name, "away": sides["away"].competitor.name,
        "status": m.status, "window": WINDOW, "minN": MIN_N,
        "referee": referee_profile(scan, (m.extra_data or {}).get("referee")),
        "homeMetrics": _team_block(sides["home"].competitor.name, home_rows, avg),
        "awayMetrics": _team_block(sides["away"].competitor.name, away_rows, avg),
        "report": report,
        "leagueAverages": avg,
        "note": ("Información descriptiva con los partidos anteriores del equipo en esta liga (desde 2022-23). "
                 "No está medida contra la cuota y no es una señal de apuesta."),
    }


def league_metrics_table(db: Session, league_id, window: int = WINDOW) -> Optional[Dict[str, Any]]:
    """One row per team of the league: segment coverage, percentages and its leading stat."""
    league = db.query(League).filter(League.id == league_id).first()
    if league is None:
        return None
    scan = _scan_rows(db, league_id)
    avg = league_averages(scan)
    teams_map: Dict[str, Dict[str, Any]] = {}
    for r in scan:
        for side in ("home", "away"):
            team_id = r.get(f"{side}Id")
            if not team_id:
                continue
            t = teams_map.setdefault(str(team_id), {"id": str(team_id), "name": r.get(side), "rows": []})
            if len(t["rows"]) < window:
                t["rows"].append({**r, "side": side})

    teams = []
    for t in teams_map.values():
        if not t["name"]:
            continue
        block = _team_block(t["name"], t["rows"], avg)
        block["teamId"] = t["id"]
        teams.append(block)
    teams.sort(key=lambda x: (-(x["segments"]["coveredLast30"] or 0), x["insufficient"],
                              -(x["segments"]["n"] or 0), x["team"] or ""))

    best_single = None
    for r in scan:
        if r.get("goals") is None:
            continue
        for side in ("home", "away"):
            segs = segments_by_side(r["goals"], side)
            if best_single is None or len(segs) > best_single["count"]:
                best_single = {"team": r.get(side), "count": len(segs), "date": r.get("date"),
                               "opponent": r.get("away" if side == "home" else "home"),
                               "segments": [SEGMENT_LABELS[i] for i in sorted(segs)]}

    cover30 = [t["team"] for t in teams if t["segments"]["coveredAll30"]]
    cover10 = [t["team"] for t in teams if t["segments"]["coveredAll10"]]
    return {
        "league": {"id": str(league.id), "name": league.name},
        "window": window, "minN": MIN_N,
        "teams": teams,
        "coverAll30": cover30,
        "coverAll10": cover10,
        "bestSingleMatch": best_single,
        "leagueAverages": avg,
        "note": ("En un MISMO partido, cubrir los 7 tramos es prácticamente imposible (haría falta un gol en cada "
                 "tramo): el récord de esta liga está en bestSingleMatch. Lo que sí distingue es la cobertura en los "
                 "últimos 10. Información descriptiva, no una señal de apuesta."),
    }


def _resolve_league(db: Session, raw: Optional[str]) -> Optional[League]:
    if not raw:
        return None
    try:
        lg = db.query(League).filter(League.id == UUID(raw)).first()
        if lg:
            return lg
    except (ValueError, AttributeError):
        pass
    return db.query(League).filter(League.name.ilike(raw)).first()


def league_tables(db: Session, league: Optional[str] = None, window: int = WINDOW) -> Dict[str, Any]:
    """The endpoint body: one table per requested league (all three default leagues when none given)."""
    if league:
        lg = _resolve_league(db, league)
        leagues = [lg] if lg else []
    else:
        leagues = [db.query(League).filter(League.name == name).first() for name in DEFAULT_LEAGUES]
    tables = []
    for lg in leagues:
        if lg is None:
            continue
        t = league_metrics_table(db, lg.id, window=window)
        if t:
            tables.append(t)
    return {"window": window, "minN": MIN_N, "leagues": tables}
