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
import unicodedata
from typing import Any, Dict, List, Optional

from sqlalchemy.orm import Session, joinedload

from src.application.football_collect_service import Provider, team_name
from src.application.football_events_service import fixture_id
from src.domain.models import Match, MatchCompetitor, Sport
from src.timezone import BOGOTA_TZ, to_bogota

LINEUP_MINUTES = 120          # collect line-ups when a match starts within this window
BACKFILL_DAYS = 14            # finished matches looked up by the manual backfill
UPCOMING_DAYS = 2             # scheduled matches looked up by the manual backfill


def _player_key(name: Optional[str]) -> str:
    if not name:
        return ""
    text = unicodedata.normalize("NFKD", str(name)).encode("ascii", "ignore").decode("ascii")
    return " ".join(text.lower().replace(".", " ").split())


def rotation_changes(current: Optional[List[str]], previous: Optional[List[str]]) -> Optional[int]:
    """How many of the previous XI are not starting now (0 = same eleven)."""
    if not current or not previous:
        return None
    current_keys = {_player_key(n) for n in current if n}
    previous_keys = {_player_key(n) for n in previous if n}
    return max(0, len(previous_keys) - len(current_keys & previous_keys))


def missing_starters(previous: Optional[List[str]], injured: Optional[List[Dict[str, Any]]]) -> List[Dict[str, Any]]:
    """Players of the previous XI that appear in the current absence list."""
    previous_keys = {_player_key(n) for n in (previous or []) if n}
    return [p for p in (injured or []) if _player_key(p.get("player")) in previous_keys]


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
    lineups = extra.get("lineups")
    injured_teams = (((m.league.config if m.league else None) or {}).get("injuries") or {}).get("teams") or {}
    context: Dict[str, Any] = {}
    for mc in links:
        side = mc.side
        if side not in ("home", "away"):
            continue
        team = names.get(side)
        current_xi = None
        if lineups:
            current_xi = [p.get("name") for p in (lineups.get(side) or {}).get("startXI") or []]
        prev = (db.query(Match).join(MatchCompetitor, MatchCompetitor.match_id == Match.id)
                .filter(MatchCompetitor.competitor_id == mc.competitor_id, Match.status == "FINISHED",
                        Match.match_date < m.match_date, Match.extra_data["lineups"].isnot(None))
                .order_by(Match.match_date.desc()).first())
        prev_xi, prev_date, prev_opponent = None, None, None
        if prev is not None:
            prev_links = (db.query(MatchCompetitor).options(joinedload(MatchCompetitor.competitor))
                          .filter(MatchCompetitor.match_id == prev.id).all())
            prev_mc = next((x for x in prev_links if x.competitor_id == mc.competitor_id), None)
            if prev_mc is not None:
                prev_side = prev_mc.side
                prev_xi = [p.get("name") for p in ((prev.extra_data or {}).get("lineups") or {})
                           .get(prev_side, {}).get("startXI") or []]
                prev_date = to_bogota(prev.match_date).strftime("%Y-%m-%d")
                prev_opponent = next((x.competitor.name for x in prev_links
                                      if x.side != prev_side and x.competitor), None)
        context[side] = {
            "changes": rotation_changes(current_xi, prev_xi),
            "previousDate": prev_date, "previousOpponent": prev_opponent,
            "missing": missing_starters(prev_xi, injured_teams.get(team_name(team or "")) or []),
        }
    return {
        "matchId": m.external_id, "status": m.status,
        "date": to_bogota(m.match_date).strftime("%Y-%m-%d"),
        "home": names.get("home"), "away": names.get("away"),
        "lineups": lineups, "at": extra.get("lineups_at"),
        "context": context,
        "note": ("Alineaciones de API-Football. Se publican cerca del inicio; si todavía no están, "
                 "el panel lo dice y se reintenta. «Cambios» compara con el último once guardado del equipo "
                 "y «bajas del último once» cruza esa alineación con la lista de ausencias actual. "
                 "Contexto descriptivo, no es una señal de apuesta."),
    }
