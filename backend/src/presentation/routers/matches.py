import logging
from datetime import date, datetime, timedelta, timezone
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from src.presentation.schemas import MatchesResponse
from src.application.services import DataService
from src.presentation.dependencies import get_data_service
from src.timezone import today_bogota

router = APIRouter(prefix="/matches", tags=["matches"])


def get_router() -> APIRouter:
    r = APIRouter(prefix="/matches", tags=["matches"])

    @r.get("/latest", response_model=MatchesResponse)
    def get_latest_matches(service: DataService = Depends(get_data_service)):
        data = service.get_latest_matches()
        if not data:
            raise HTTPException(status_code=404, detail="No matches data available")
        return data

    @r.get("/{match_id}/football-simulation")
    def get_football_simulation(match_id: str, service: DataService = Depends(get_data_service)):
        """How a football match should go: goals, goal minutes, corners and H2H, from earlier matches only."""
        from src.application.football_simulation_service import simulate

        data = simulate(service.db, match_id)
        if not data:
            raise HTTPException(status_code=404, detail="Match not found")
        return data

    @r.get("/{match_id}/football-team-metrics")
    def get_football_team_metrics(match_id: str, service: DataService = Depends(get_data_service)):
        """Each team's goal segments and stats, and what the match gave when it is already finished
        (descriptive only, read from earlier matches: not a betting signal)."""
        from src.application.football_team_metrics_service import metrics_for_match

        data = metrics_for_match(service.db, match_id)
        if not data:
            raise HTTPException(status_code=404, detail="Match not found")
        return data

    @r.get("/{match_id}/tennis-simulation")
    def get_tennis_simulation(match_id: str, service: DataService = Depends(get_data_service)):
        """How a tennis match still to play should unfold set by set (point model; information, not a signal)."""
        from src.application.tennis_simulation_service import simulate

        data = simulate(service.db, match_id)
        if not data:
            raise HTTPException(status_code=404, detail="Match not found")
        return data

    @r.get("/{match_id}/football-lineups")
    def get_football_lineups(match_id: str, service: DataService = Depends(get_data_service)):
        """Starting XI, formation, coach and substitutes of both teams (published near kick-off)."""
        from src.application.football_lineups_service import lineups_for_match

        data = lineups_for_match(service.db, match_id)
        if not data:
            raise HTTPException(status_code=404, detail="Match not found")
        return data

    @r.get("/{match_id}/football-season-context")
    def get_football_season_context(match_id: str, service: DataService = Depends(get_data_service)):
        """The season's table row and current injuries/suspensions of both teams (descriptive)."""
        from src.application.football_season_service import context_for_match

        data = context_for_match(service.db, match_id)
        if not data:
            raise HTTPException(status_code=404, detail="Match not found")
        return data

    @r.get("/{match_id}/tennis-match-report")
    def get_tennis_match_report(match_id: str, service: DataService = Depends(get_data_service)):
        """Which counter repeated most in a finished tennis match (aces, double faults, breaks,
        tiebreaks) and what stood out against the ATP average. Descriptive only."""
        from src.application.tennis_match_report_service import report_for_match

        data = report_for_match(service.db, match_id)
        if not data:
            raise HTTPException(status_code=404, detail="Match not found")
        return data

    @r.get("/{match_id}/surface-stats")
    def get_match_surface_stats(match_id: str, service: DataService = Depends(get_data_service)):
        """Career per-surface stats (hard/clay/grass W-L, win rate, Elo) for both
        competitors of a tennis match, by external match id (e.g. TENNIS-123)."""
        data = service.get_match_surface_stats(match_id)
        if not data:
            raise HTTPException(status_code=404, detail="Match not found")
        return data

    @r.get("/{match_id}/tournament-load")
    def get_match_tournament_load(match_id: str, service: DataService = Depends(get_data_service)):
        """Tournament-to-date physical load (matches played, sets W-L, games W-L)
        for both players of a tennis match, by external match id (e.g. TENNIS-123)."""
        data = service.get_match_tournament_load(match_id)
        if not data:
            raise HTTPException(status_code=404, detail="Match not found")
        return data

    @r.get("/{match_id}/surface-load")
    def get_match_surface_load(match_id: str, service: DataService = Depends(get_data_service)):
        """Recent effort per surface (matches and games played, last 30 days) and
        rest days since the last match, for both players of a tennis match,
        by external match id (e.g. TENNIS-123)."""
        data = service.get_match_surface_load(match_id)
        if not data:
            raise HTTPException(status_code=404, detail="Match not found")
        return data

    @r.get("/player-set-stats")
    def get_player_set_stats(
        date_str: Optional[str] = Query(None, alias="date"),
        service: DataService = Depends(get_data_service),
    ):
        """Average games per set by surface for every tennis player with a match
        on the given date (defaults to today, America/Bogota)."""
        target = _parse_date(date_str) or today_bogota()
        return service.get_player_set_stats(target)

    @r.get("/prediction-reliability")
    def get_prediction_reliability(
        player: Optional[str] = Query(None),
        surface: Optional[str] = Query(None),
        min_sample: int = Query(4, ge=1, le=50, alias="minSample"),
        service: DataService = Depends(get_data_service),
    ):
        """Historical hit rate of each prediction market (Match Winner, Set 1
        Winner, Total Sets, Exact Set Score, Total Aces) broken down by tennis
        player and surface, plus which market is most / least reliable per
        (player, surface). Optional `player` substring and `surface` filters."""
        surf = surface.strip().lower() if surface else None
        if surf and surf not in ("hard", "clay", "grass"):
            surf = None
        return service.get_prediction_reliability(player=player, surface=surf, min_sample=min_sample)

    @r.get("/player-points-per-set")
    def get_player_points_per_set(
        player: Optional[str] = Query(None),
        service: DataService = Depends(get_data_service),
    ):
        """Average points won/lost per set position (1st..5th) for every tennis
        player with per-set point data. Optional `player` substring filter."""
        return service.get_player_points_per_set(player=player)

    # Plain `def`: the point model replays the season on a cold cache.
    @r.get("/best-bets")
    def get_best_bets(service: DataService = Depends(get_data_service)):
        """Both sides of Match Winner and Set 1 Winner for every tennis match
        still to play, ranked by edge at the best bookmaker price."""
        from src.application.best_bets_service import list_best_bets

        return list_best_bets(service.db)

    @r.get("/bet-modes")
    def get_bet_modes(service: DataService = Depends(get_data_service)):
        """Conservative (singles + safest combos) and risky (backed underdog) picks
        for the tennis matches still to play today and the next two days."""
        from src.application.bet_modes_service import build_modes

        from src.timezone import BOGOTA_TZ

        today = today_bogota()
        resp = service.get_matches_by_date(today, today + timedelta(days=2), sport="tennis", limit=200, sort="asc")
        now = datetime.now(BOGOTA_TZ).strftime("%Y-%m-%d %H:%M")

        def not_started(m) -> bool:
            # a match still "SCHEDULED" after its time has started (live status lags) or is a stale placeholder
            if not m.eventDate:
                return False
            if not m.eventTime or m.eventTime == "00:00":
                return m.eventDate >= today.isoformat()
            return f"{m.eventDate} {m.eventTime}" > now

        todo = [m.model_dump() for m in ((resp.tennis if resp else None) or []) if not_started(m)]
        out = build_modes(todo)
        # what each player has at stake and in what conditions (stakes, coach, indoor, top 10)
        try:
            from src.application.context_service import context_for_matches
            from src.domain.models import Match
            ids = [m.get("matchId") for m in todo if m.get("matchId")]
            rows = service.db.query(Match).filter(Match.external_id.in_(ids)).all() if ids else []
            out["context"] = context_for_matches(service.db, rows)
        except Exception:
            logging.getLogger(__name__).exception("bet-modes context failed")
            out["context"] = {}
        return out

    @r.get("/odds-movement")
    def get_odds_movement(service: DataService = Depends(get_data_service)):
        """How the price of each tennis match still to play moved between collects,
        plus the bets where a bookmaker pays above the fair price."""
        from src.application.best_bets_service import list_best_bets
        from src.application.odds_movement_service import BARGAIN_EDGE, movement
        from src.domain.models import Match, Sport

        now = datetime.now(timezone.utc)
        rows = (
            service.db.query(Match).join(Sport, Sport.id == Match.sport_id)
            .filter(Sport.code == "tennis", Match.status == "SCHEDULED", Match.match_date > now)
            .order_by(Match.match_date.asc()).all()
        )
        out = []
        for m in rows:
            names = {("p1" if c.side in ("home", "player1") else "p2"): c.competitor.name for c in m.competitors}
            hist = (m.extra_data or {}).get("odds_history") or []
            out.append({
                "matchId": m.external_id,
                "match": f"{names.get('p1')} vs {names.get('p2')}",
                "snapshots": len(hist),
                "moves": movement(hist, names),
            })
        bargains = [b for b in list_best_bets(service.db).get("bets") or [] if b.get("edge", -1) >= BARGAIN_EDGE]
        return {"matches": out, "bargains": bargains}

    @r.get("/player-surface-career")
    def get_player_surface_career(
        player: str = Query(..., min_length=2, max_length=60),
        limit: int = Query(8, ge=1, le=20),
        service: DataService = Depends(get_data_service),
    ):
        """Career win-loss record and current Elo on hard/clay/grass for any
        tennis player whose name contains every word of `player` — covers the
        whole historical base, not only players with a match loaded."""
        return service.search_player_surface_career(player=player, limit=limit)

    @r.get("/player-recent-by-surface")
    def get_player_recent_by_surface(
        player: Optional[str] = Query(None),
        limit: int = Query(3, ge=1, le=10),
        service: DataService = Depends(get_data_service),
    ):
        """The last `limit` finished matches per surface for tennis players
        (opponent, result, score, tournament, date) — read from the DB, no
        external calls. Optional `player` substring filter."""
        return service.get_player_recent_by_surface(player=player, limit=limit)

    @r.get("/{match_id}/serve-stats")
    def get_match_serve_stats(match_id: str, service: DataService = Depends(get_data_service)):
        """Serve/return profile (hold/break %, first-serve %, tiebreak record)
        for both players of a tennis match, by external match id (e.g. TENNIS-123)."""
        data = service.get_match_serve_stats(match_id)
        if not data:
            raise HTTPException(status_code=404, detail="Match not found")
        return data

    def _parse_date(value: Optional[str]) -> Optional[date]:
        if not value or not value.strip():
            return None
        try:
            return date.fromisoformat(value.strip())
        except ValueError:
            try:
                return datetime.fromisoformat(value.strip()).date()
            except ValueError:
                return None

    @r.get("/by-date", response_model=MatchesResponse)
    def get_matches_by_date(
        from_str: Optional[str] = Query(None, alias="from"),
        to_str: Optional[str] = Query(None, alias="to"),
        sport: Optional[str] = Query(None, description="Filter by sport code (football, tennis)"),
        skip: int = Query(0, ge=0),
        limit: int = Query(100, ge=1, le=500),
        sort: str = Query("desc", regex="^(asc|desc)$"),
        service: DataService = Depends(get_data_service),
    ):
        """Get matches within a date range (inclusive).

        If from is omitted or empty, defaults to today.
        If to is omitted or empty, defaults to from.
        If sport is provided, only returns matches for that sport.
        """
        date_from = _parse_date(from_str)
        date_to = _parse_date(to_str)
        sport = sport.strip() if sport else None
        if not date_from and not date_to:
            date_from = today_bogota()
        if not date_from:
            date_from = date_to
        if not date_to:
            date_to = date_from
        data = service.get_matches_by_date(date_from, date_to, sport=sport, skip=skip, limit=limit, sort=sort)
        # Always return 200 with empty arrays when no matches are found so n8n
        # workflows that consume this endpoint don't treat "no data" as a fatal error.
        if not data:
            return MatchesResponse(
                generatedAt=datetime.now(timezone.utc).isoformat(),
                tennis=[],
                football=[],
                total=0,
                skip=skip,
                limit=limit,
            )
        return data

    return r
