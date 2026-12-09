"""Football line-ups, one call per match (`fixtures/lineups`).

Stored in `matches.extra_data['lineups'] = {home, away}`, each side with the formation, the coach,
the starting XI (name, number, position and grid) and the substitutes. The API publishes them close
to kick-off, so the collect asks for them when a match is within two hours and keeps retrying until
they appear; a manual backfill can also fill recent finished matches.

Descriptive only: it does not feed the model. Rotations and absences are context, and the price
usually knows them already.
"""
import logging
import os
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List, Optional

from sqlalchemy.orm import Session, joinedload

from src.application.football_collect_service import Provider, team_name
from src.application.football_events_service import fixture_id
from src.domain.models import Match, MatchCompetitor, Sport
from src.timezone import BOGOTA_TZ, to_bogota

LINEUP_MINUTES = 120          # collect line-ups when a match starts within this window
BACKFILL_DAYS = 14            # finished matches looked up by the manual backfill
UPCOMING_DAYS = 2             # scheduled matches looked up by the manual backfill


def parse_lineups(response: Optional[List[Dict[str, Any]]], home_name: Optional[str],
                  away_name: Optional[str]) -> Optional[Dict[str, Any]]:
    """`fixtures/lineups` response -> {home: {...}, away: {...}}. None when either side is missing.
    Sides come from the team names (aliases applied), because the DB does not keep the API team id."""
    out: Dict[str, Any] = {}
    home_key, away_key = team_name(home_name or ""), team_name(away_name or "")
    for item in response or []:
        name = team_name((item.get("team") or {}).get("name") or "")
        side = "home" if name and name == home_key else "away" if name and name == away_key else None
        if side is None:
            continue

        def players(key: str) -> List[Dict[str, Any]]:
            rows = []
            for entry in item.get(key) or []:
                p = entry.get("player") or {}
                if not p.get("name"):
                    continue
                rows.append({"name": p.get("name"), "number": p.get("number"),
                             "pos": p.get("pos"), "grid": p.get("grid")})
            return rows

        out[side] = {
            "team": (item.get("team") or {}).get("name"),
            "formation": item.get("formation"),
            "coach": (item.get("coach") or {}).get("name"),
            "startXI": players("startXI"),
            "subs": players("substitutes"),
        }
    return out if "home" in out and "away" in out else None


def run(db: Session, storage: str, max_calls: int = 300, days: int = BACKFILL_DAYS,
        upcoming_days: int = UPCOMING_DAYS) -> Dict[str, Any]:
    """Fill the line-ups of recent finished matches and of the next few days, one call each."""
    key = os.environ.get("API_FOOTBALL_KEY", "")
    if not key:
        return {"error": "no API_FOOTBALL_KEY"}
    prov = Provider(key, storage)
    sport = db.query(Sport).filter(Sport.code == "football").first()
    if sport is None:
        return {"error": "no football"}
    now = datetime.now(timezone.utc)
    since, until = now - timedelta(days=days), now + timedelta(days=upcoming_days)
    matches = (db.query(Match).filter(
        Match.sport_id == sport.id, Match.status.in_(["FINISHED", "SCHEDULED", "LIVE"]),
        Match.match_date >= since, Match.match_date <= until)
        .order_by(Match.match_date).all())
    done = skipped = empty = unmatched = 0
    for m in matches:
        extra = m.extra_data or {}
        if extra.get("lineups") or extra.get("lineups_empty"):
            skipped += 1
            continue
        fid = fixture_id(m)
        if not fid:
            unmatched += 1
            continue
        if prov.used >= max_calls:
            break
        d = prov.get("fixtures/lineups", {"fixture": fid})
        if d is None:
            break
        links = (db.query(MatchCompetitor).options(joinedload(MatchCompetitor.competitor))
                 .filter(MatchCompetitor.match_id == m.id).all())
        names = {mc.side: (mc.competitor.name if mc.competitor else None) for mc in links}
        parsed = parse_lineups((d.get("response") or []), names.get("home"), names.get("away"))
        if parsed:
            m.extra_data = {**extra, "lineups": parsed,
                            "lineups_at": datetime.now(timezone.utc).isoformat()}
            done += 1
        else:
            empty += 1
            if m.status == "FINISHED":
                m.extra_data = {**extra, "lineups_empty": True}      # looked up, nothing there
        db.commit()
        if done and done % 50 == 0:
            logging.warning("[FOOTBALL-LINEUPS] %d stored", done)
    return {"stored": done, "alreadyHad": skipped, "empty": empty, "unmatched": unmatched, "calls": prov.used}


def lineups_for_match(db: Session, external_id: str) -> Optional[Dict[str, Any]]:
    m = db.query(Match).filter(Match.external_id == external_id).first()
    if m is None or m.sport is None or m.sport.code != "football":
        return None
    links = (db.query(MatchCompetitor).options(joinedload(MatchCompetitor.competitor))
             .filter(MatchCompetitor.match_id == m.id).all())
    names = {mc.side: (mc.competitor.name if mc.competitor else None) for mc in links}
    extra = m.extra_data or {}
    return {
        "matchId": m.external_id, "status": m.status,
        "date": to_bogota(m.match_date).strftime("%Y-%m-%d"),
        "home": names.get("home"), "away": names.get("away"),
        "lineups": extra.get("lineups"), "at": extra.get("lineups_at"),
        "note": ("Alineaciones de API-Football. Se publican cerca del inicio; si todavía no están, "
                 "el panel lo dice y se reintenta. Contexto descriptivo, no es una señal de apuesta."),
    }
