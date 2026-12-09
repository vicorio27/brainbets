"""Football tables and current absences, one call per league and season.

The Pro plan (until 2026-12-23) serves `standings` and `injuries` by league and season:
- standings: one row per team (rank, points, W-D-L, goals, form, what the position means);
- injuries: every player listed as missing for a fixture in the season. Only the latest record per
  player from the last few weeks is kept as a "current absence" (the full season list is history).

They are stored under `leagues.config` (JSONB, no migration) as `standings` / `injuries`, and read
back for a match. Descriptive only: a missing player is context, not a measured betting signal, and
the price may already know it.
"""
import logging
import os
from datetime import datetime, timedelta
from typing import Any, Dict, List, Optional

from sqlalchemy.orm import Session, joinedload

from src.application.football_collect_service import LEAGUES, Provider, season_code, team_name
from src.domain.models import League, Match, MatchCompetitor
from src.timezone import BOGOTA_TZ, now_bogota, to_bogota

DEFAULT_SEASON = 2026          # 2026-27
INJURY_DAYS = 21               # a latest record older than this is not a "current" absence
REASONS = {
    "suspended": "sancionado", "injury": "lesión", "illness": "enfermedad", "knock": "golpe",
    "knee injury": "lesión de rodilla", "hamstring injury": "lesión de isquiotibiales",
    "muscle injury": "lesión muscular", "ankle injury": "lesión de tobillo", "thigh injury": "lesión de muslo",
    "calf injury": "lesión de gemelo", "groin injury": "lesión de ingle", "foot injury": "lesión de pie",
    "hip injury": "lesión de cadera", "back injury": "lesión de espalda", "concussion": "conmoción",
    "personal reasons": "motivos personales", "rest": "descanso", "fitness": "puesta a punto",
    "lack of fitness": "falta de forma", "off the roster": "fuera de la lista", "red card": "tarjeta roja",
    "coach's decision": "decisión técnica", "surgery": "cirugía", "ill": "enfermo", "virus": "virus",
    "bereavement": "duelo", "food poisoning": "intoxicación alimentaria",
    "head injury": "lesión de cabeza", "leg injury": "lesión de pierna", "shoulder injury": "lesión de hombro",
    "inactive": "inactivo", "loan agreement": "acuerdo de cesión", "yellow cards": "acumulación de amarillas",
    "broken nose": "nariz rota", "health problems": "problemas de salud",
    "achilles tendon injury": "lesión del tendón de Aquiles",
}


def translate_reason(reason: Optional[str]) -> Optional[str]:
    if not reason:
        return None
    key = reason.strip().lower()
    return REASONS.get(key, reason)


def parse_standings(response: Optional[List[Dict[str, Any]]]) -> List[Dict[str, Any]]:
    """`standings` response -> one row per team, sorted by rank. Groups are flattened."""
    rows: List[Dict[str, Any]] = []
    for item in response or []:
        groups = ((item.get("league") or {}).get("standings") or [])
        for group in groups if isinstance(groups, list) else []:
            for r in group or []:
                team = (r.get("team") or {}).get("name")
                if not team:
                    continue
                all_ = r.get("all") or {}
                goals = all_.get("goals") or {}
                rows.append({
                    "team": team_name(team), "rank": r.get("rank"), "points": r.get("points"),
                    "played": all_.get("played"), "win": all_.get("win"), "draw": all_.get("draw"),
                    "lose": all_.get("lose"), "goalsFor": goals.get("for"), "goalsAgainst": goals.get("against"),
                    "form": r.get("form"), "description": r.get("description"),
                })
    rows.sort(key=lambda x: (x.get("rank") or 999, x["team"]))
    return rows


def parse_injuries(response: Optional[List[Dict[str, Any]]], today: Optional[str] = None,
                   days: Optional[int] = INJURY_DAYS) -> Dict[str, List[Dict[str, Any]]]:
    """Season injury list -> {team: [absences]}. Keeps the latest record per player; with `days`
    set, drops records older than that (current absences). With `days=None` it keeps the latest
    record of every player of the season (historical archive)."""
    today_date = datetime.strptime(today, "%Y-%m-%d").date() if today else now_bogota().date()
    since = (today_date - timedelta(days=days)).isoformat() if days is not None else None
    latest: Dict[tuple, Dict[str, Any]] = {}
    for item in response or []:
        team = team_name((item.get("team") or {}).get("name") or "")
        player = (item.get("player") or {}).get("name")
        fixture = item.get("fixture") or {}
        day = str(fixture.get("date") or "")[:10]
        if not team or not player or not day:
            continue
        key = (team, player)
        prev = latest.get(key)
        if prev is None or day > prev["date"]:
            latest[key] = {"team": team, "player": player, "date": day,
                           "reason": translate_reason((item.get("player") or {}).get("reason")),
                           "detail": (item.get("player") or {}).get("type")}
    out: Dict[str, List[Dict[str, Any]]] = {}
    for rec in latest.values():
        if since is None or rec["date"] >= since:
            out.setdefault(rec["team"], []).append({k: v for k, v in rec.items() if k != "team"})
    for rows in out.values():
        rows.sort(key=lambda x: (x.get("date") or "", x.get("player") or ""), reverse=True)
    return out


def _league(db: Session, api_id: int, name: str) -> Optional[League]:
    found = db.query(League).filter(League.name == name).first()
    return found


def backfill(db: Session, storage: str, season: int = DEFAULT_SEASON, league_ids: Optional[List[int]] = None) -> Dict[str, Any]:
    """Fetch standings + injuries for the given leagues and store them on `leagues.config`."""
    key = os.environ.get("API_FOOTBALL_KEY", "")
    if not key:
        return {"error": "no API_FOOTBALL_KEY"}
    prov = Provider(key, storage)
    out: Dict[str, Any] = {"season": season, "code": season_code(season), "leagues": {}}
    for api_id in (league_ids or list(LEAGUES)):
        name = LEAGUES[api_id]
        lg = _league(db, api_id, name)
        if lg is None:
            out["leagues"][name] = {"status": "league_not_found"}
            continue
        std = prov.get("standings", {"league": api_id, "season": season})
        inj = prov.get("injuries", {"league": api_id, "season": season})
        current = season == DEFAULT_SEASON
        rows = parse_standings((std or {}).get("response") or [])
        teams = parse_injuries((inj or {}).get("response") or [], days=INJURY_DAYS if current else None)
        code = season_code(season)
        cfg = dict(lg.config or {})
        fetched = datetime.now(BOGOTA_TZ).isoformat()
        standings_entry = {"season": season, "code": code, "fetchedAt": fetched, "rows": rows}
        injuries_entry = {"season": season, "code": code, "fetchedAt": fetched,
                          "scope": "recent" if current else "season",
                          "teams": teams, "records": len((inj or {}).get("response") or [])}
        by_standings = dict(cfg.get("standings_by_season") or {})
        by_injuries = dict(cfg.get("injuries_by_season") or {})
        if rows:
            by_standings[code] = standings_entry
        if inj is not None:
            by_injuries[code] = injuries_entry
        cfg["standings_by_season"] = by_standings
        cfg["injuries_by_season"] = by_injuries
        if current:                       # keep the top-level keys the panel reads for this season
            if rows:
                cfg["standings"] = standings_entry
            if inj is not None:
                cfg["injuries"] = injuries_entry
        lg.config = cfg                      # new dict (gotcha #43)
        db.commit()
        out["leagues"][name] = {"standings": len(rows), "injuries": len(teams),
                                "players": sum(len(v) for v in teams.values())}
    out["calls"] = prov.used
    logging.warning("[FOOTBALL-SEASON] %s", out)
    return out


def _find(rows: List[Dict[str, Any]], team: Optional[str]) -> Optional[Dict[str, Any]]:
    if not team:
        return None
    key = team_name(team)
    return next((r for r in rows if r.get("team") == key), None)


def context_for_match(db: Session, external_id: str) -> Optional[Dict[str, Any]]:
    """The table row and the current absences of both teams of a football match."""
    m = db.query(Match).filter(Match.external_id == external_id).first()
    if m is None or m.sport is None or m.sport.code != "football" or m.league is None:
        return None
    links = (db.query(MatchCompetitor).options(joinedload(MatchCompetitor.competitor))
             .filter(MatchCompetitor.match_id == m.id).all())
    names = {mc.side: (mc.competitor.name if mc.competitor else None) for mc in links}
    cfg = m.league.config or {}
    code = m.season or ""
    by_standings = cfg.get("standings_by_season") or {}
    by_injuries = cfg.get("injuries_by_season") or {}
    current_code = season_code(DEFAULT_SEASON)
    st_entry = by_standings.get(code) or (cfg.get("standings") if code in ("", current_code) else None) or {}
    inj_entry = by_injuries.get(code) or (cfg.get("injuries") if code in ("", current_code) else None) or {}
    standings = st_entry.get("rows") or []
    injuries = inj_entry.get("teams") or {}
    home, away = names.get("home"), names.get("away")
    season_number = st_entry.get("season")
    label = f"{season_number}-{str(season_number + 1)[-2:]}" if season_number else None
    st = {
        "season": season_number, "label": label,
        "fetchedAt": st_entry.get("fetchedAt"),
        "home": _find(standings, home), "away": _find(standings, away),
    }
    inj = {
        "season": inj_entry.get("season"), "label": label,
        "fetchedAt": inj_entry.get("fetchedAt"),
        "scope": inj_entry.get("scope") or "recent",
        "home": injuries.get(team_name(home) if home else "", []),
        "away": injuries.get(team_name(away) if away else "", []),
    }
    note = ("Clasificación y ausencias de la temporada actual según API-Football. La lista de lesiones/sanciones "
            "se queda con el último registro de cada jugador de las últimas 3 semanas. Es contexto descriptivo: "
            "no está medido contra la cuota y no es una señal de apuesta.")
    if inj["scope"] == "season":
        note = (f"Clasificación y ausencias registradas de la temporada {label or ''} según API-Football. "
                "Las ausencias son el último registro de cada jugador en esa temporada, no las del día del partido. "
                "Es contexto descriptivo: no está medido contra la cuota y no es una señal de apuesta.")
    return {
        "matchId": m.external_id, "league": m.league.name, "home": home, "away": away,
        "date": to_bogota(m.match_date).strftime("%Y-%m-%d"),
        "standings": st, "injuries": inj,
        "note": note,
    }
