"""Fill the serve extras (double faults, break points) of finished tennis matches.

The live score workflow now stores `doubleFaults` and `breakPtsWon`/`breakPtsTotal`, but matches
played before that change only have the older serve counters. api-tennis `get_fixtures` serves the
same `statistics` for past dates, so this reads them by week and adds only the missing keys to
`score_stats.serve` (never overwrites anything else).

Read-only for the model; it only completes the descriptive panel ("what the match gave").
"""
import logging
import os
from datetime import date, datetime, timedelta, timezone
from typing import Any, Dict, List, Optional

import requests
from sqlalchemy.orm import Session

from src.domain.models import Match

FEED_URL = "https://api.api-tennis.com/tennis/"
STATUS_DONE = {"finished", "ended"}

logger = logging.getLogger(__name__)


def _int(value: Any) -> Optional[int]:
    try:
        return int(float(str(value).replace("%", "").strip()))
    except (TypeError, ValueError):
        return None


def parse_serve_extras(ev: Dict[str, Any]) -> Dict[str, Dict[str, int]]:
    """One `get_fixtures` item -> {home: {doubleFaults, breakPtsWon, breakPtsTotal}, away: {...}}.
    Only keys the source actually carries are returned."""
    stats = ev.get("statistics") or []
    if not stats:
        return {}
    p1 = str(ev.get("first_player_key") or "")
    out: Dict[str, Dict[str, int]] = {}
    for s in stats:
        if str(s.get("stat_period") or "").lower() != "match":
            continue
        side = "home" if str(s.get("player_key")) == p1 else "away"
        name = s.get("stat_name")
        if name == "Double Faults":
            v = _int(s.get("stat_value"))
            if v is not None:
                out.setdefault(side, {})["doubleFaults"] = v
        elif name == "Break Points Converted":
            won, total = _int(s.get("stat_won")), _int(s.get("stat_total"))
            if won is not None:
                out.setdefault(side, {})["breakPtsWon"] = won
            if total is not None:
                out.setdefault(side, {})["breakPtsTotal"] = total
    return out


def apply_events(db: Session, fixtures: List[Dict[str, Any]]) -> Dict[str, int]:
    done = stored = unmatched = nodata = 0
    for ev in fixtures:
        if str(ev.get("event_status") or "").lower() not in STATUS_DONE:
            continue
        done += 1
        extras = parse_serve_extras(ev)
        if not extras:
            nodata += 1
            continue
        ext = f"TENNIS-{ev.get('event_key')}"
        m = db.query(Match).filter(Match.external_id == ext).first()
        if m is None:
            unmatched += 1
            continue
        extra = m.extra_data or {}
        score_stats = dict(extra.get("score_stats") or {})
        serve = dict(score_stats.get("serve") or {})
        for side, values in extras.items():
            current = dict(serve.get(side) or {})
            current.update(values)
            serve[side] = current
        score_stats["serve"] = serve
        m.extra_data = {**extra, "score_stats": score_stats}
        stored += 1
        if stored % 100 == 0:
            db.commit()
            logging.warning("[TENNIS-SERVE] %d stored", stored)
    db.commit()
    return {"finished": done, "stored": stored, "unmatched": unmatched, "nodata": nodata}


def fetch(start: date, stop: date) -> List[Dict[str, Any]]:
    key = os.environ.get("TENNIS_API_KEY", "")
    if not key:
        logger.warning("[TENNIS-SERVE] TENNIS_API_KEY not configured")
        return []
    try:
        r = requests.get(FEED_URL, params={"APIkey": key, "method": "get_fixtures", "date_start": str(start),
                                           "date_stop": str(stop), "event_type_key": 265,
                                           "timezone": "America/Bogota"}, timeout=60)
        if r.status_code != 200:
            logger.warning("[TENNIS-SERVE] get_fixtures %s", r.status_code)
            return []
        return r.json().get("result") or []
    except Exception as e:
        logger.warning("[TENNIS-SERVE] get_fixtures failed: %s", type(e).__name__)
        return []


def backfill(db: Session, days: int = 120) -> Dict[str, int]:
    """Read the last `days` days by week (one API call per week) and fill the missing keys."""
    today = datetime.now(timezone(timedelta(hours=-5))).date()
    start = today - timedelta(days=days)
    total = {"calls": 0, "finished": 0, "stored": 0, "unmatched": 0, "nodata": 0}
    d = start
    while d <= today:
        e = min(d + timedelta(days=6), today)
        res = apply_events(db, fetch(d, e))
        total["calls"] += 1
        for k in ("finished", "stored", "unmatched", "nodata"):
            total[k] += res[k]
        d = e + timedelta(days=1)
    return total
