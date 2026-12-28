# BrainBets — Sports Betting Intelligence Platform

BrainBets collects tennis and football data automatically, stores it in PostgreSQL, generates
predictions inside n8n, validates them against real results, and shows everything in a Vue
dashboard. It also records the user's own bets and measures them against the closing line.

> **Honest status:** BrainBets is a measurement and decision-support system, not a proven
> profitable betting system. As of 2026-12-28 **no market has a demonstrated edge against the
> bookmaker**. Validation accuracy so far is 57.17% overall (3,551 validated predictions:
> **57.89% tennis, 54.41% football**) — and hit rate is not profitability: the Caja shows every
> active market losing on flat stakes to date. The model weight in the displayed edge is `0`
> until a frozen lab proves it beats the closing line out of sample.
> See [Evidence discipline](#evidence-discipline-what-is-and-is-not-proven).

---

## Screenshots

Real pages of the running app (captured 2026-12-28; regenerate any time with
`cd frontend && node audit/shot-readme.mjs`):

<p>
  <img src="docs/screenshots/futbol.png" alt="Football front page: pick of the day, safe bets and shadow-lab status" width="720">
</p>

Football front door (`/futbol`): today's pick of the day, the safest bets with a real
bookmaker price, and the two football labs still gathering sample.

<table>
  <tr>
    <td><img src="docs/screenshots/prediccion-detalle.png" alt="Tennis prediction detail with plain-language explanation and anchored edge" width="480"></td>
    <td><img src="docs/screenshots/caja.png" alt="Bankroll simulator: per-market backtest with verdicts" width="480"></td>
  </tr>
  <tr>
    <td>Prediction detail: explanation, confidence and the market-anchored edge (model weight 0 until proven).</td>
    <td><b>Caja</b>: honest backtest over real results — per-market yield, Monte Carlo and a single verdict per market.</td>
  </tr>
  <tr>
    <td><img src="docs/screenshots/futbol-detalle.png" alt="Football match detail: most likely outcomes and card odds" width="480"></td>
    <td><img src="docs/screenshots/mis-apuestas.png" alt="Registered bets settled automatically with summary by sport" width="480"></td>
  </tr>
  <tr>
    <td>Match detail: most probable outcomes (bookmaker vs model), card odds, news, simulation and team metrics.</td>
    <td><b>Mis apuestas</b>: your own bets, settled automatically from the final score, with a CLV panel against the closing line.</td>
  </tr>
  <tr>
    <td><img src="docs/screenshots/analytics.png" alt="Analytics: accuracy KPIs and accuracy by day" width="480"></td>
    <td><img src="docs/screenshots/dashboard-fiabilidad.png" alt="Dashboard reliability tab by player and surface" width="480"></td>
  </tr>
  <tr>
    <td><b>Analytics</b>: accuracy by day and market, plus the sample-status panel (what we will know, and when).</td>
    <td><b>Dashboard → Fiabilidad</b>: which market hits most/least for each player on each surface, always with its `n`.</td>
  </tr>
</table>

---

## How it works, step by step

BrainBets runs unattended every day; the dashboard is just the window onto a pipeline that
never stops measuring itself.

1. **Collect (n8n, several times a day).** Workflows fetch fixtures, results and odds from
   **api-tennis** (ATP singles main draw) and **API-Football** (La Liga, Premier League,
   Champions League), plus Google News headlines. Everything lands in PostgreSQL through the
   internal endpoints — pre-match prices are preserved and never overwritten by a re-collect.
   In the last ~100 minutes before kick-off a second snapshot captures the **closing odds**.
2. **Enrich and build features.** For each match the backend adds head-to-head, recent form,
   rest/load, surface, serve/return rates, football team stats/events, line-ups, injuries,
   standings and referee history — only from data available *before* the match.
3. **Train (daily, 03:15 Bogotá).** Elo (tennis also per surface, Glicko-2), football Poisson
   attack/defence, the tennis XGBoost model, confidence calibration, ensemble weights, the
   market anchor and the frozen shadow labs all retrain. Only predictions created **before**
   kick-off are ever used for training.
4. **Predict (Python engine inside n8n).** An ensemble produces probabilities per market
   (tennis: Match Winner, Set 1 Winner, Total Sets, Exact Set Score, Total Aces; football:
   1X2, Over/Under 2.5, Both Teams To Score). The displayed edge is **anchored to the
   bookmaker**: `p = w·p_model + (1−w)·p_market`, and `w` stays `0` until a frozen lab proves
   the model beats the closing line out of sample — so today every edge is just minus the
   bookmaker margin, on purpose. GPT-4o-mini only enriches the explanation text, never the numbers.
5. **Read it in the dashboard.** Today's matches with "most likely" picks (bookmaker price when
   there is one), conservative/risky/both-sides bet modes, the combo calculator, live
   point-by-point for tennis, and per-match context (form, fatigue proxies, news, H2H, load).
6. **Register your bets.** The `+` button on a pick adds it to *Mis apuestas* (one leg per
   match, before kick-off, tennis and football never mixed). Bets settle automatically when
   the final score arrives — including mid-match settlement for tennis sets.
7. **Validate (hourly).** Results are compared against pending predictions; accuracy, live
   progress and your settled bets update. Predictions that can never be judged (cancelled
   matches, created after kick-off, no result after 3 days) are closed as cancelled, never
   counted as failures.
8. **Measure honestly.** The **Caja** backtests strategies over real validated bets with
   stored odds (daily rounds, 50% exposure cap, Monte Carlo with honest percentiles, and a
   significance test per market). **CLV** compares the price taken with the closing line —
   the earliest signal there is. The **shadow labs** run each candidate model walk-forward
   against the bookmaker with a frozen specification; a verdict needs 300 post-freeze matches
   *and* an improvement interval that excludes zero. Until then, the app says so.

Optional layer: **Observer Vision** (`brainbets-vision`, CPU) watches a match video from the
browser, reads the TV scorebug by OCR and confirms points against the real scoring — a
measurement lab for effort/fatigue proxies, not an input to predictions. See
[`services/observer_vision/README.md`](services/observer_vision/README.md).

---

## Table of contents

- [Screenshots](#screenshots)
- [How it works, step by step](#how-it-works-step-by-step)
- [Current scope](#current-scope)
- [Architecture](#architecture)
- [Services](#services)
- [Data providers](#data-providers)
- [Daily pipelines (America/Bogota)](#daily-pipelines-americabogota)
- [Prediction engines](#prediction-engines)
- [Evidence discipline: what is and is not proven](#evidence-discipline-what-is-and-is-not-proven)
- [Shadow labs](#shadow-labs)
- [Bankroll, bets and CLV](#bankroll-bets-and-clv)
- [Frontend](#frontend)
- [REST APIs](#rest-apis)
- [Project structure](#project-structure)
- [Setup](#setup)
- [Environment variables](#environment-variables)
- [Development](#development)
- [Testing](#testing)
- [Important gotchas](#important-gotchas)
- [Roadmap](#roadmap)

---

## Current scope

| Sport | Competitions in the live pipeline | Main market measured |
|---|---|---|
| Tennis | ATP singles main draw only (no WTA, Challenger, ITF, doubles or qualifying) | Match Winner, Set 1 Winner, Total Sets, Exact Set Score (paused for betting) |
| Football | La Liga, Premier League, Champions League | Over/Under 2.5 goals; corners lab; cards odds collected, lab not mounted yet |

Data windows matter and the panels always show the denominator (`n`):

- **Tennis history:** ATP results from 2010 onwards. Serve/return point statistics exist only from
  roughly 2024. Predictions only exist from late June 2026.
- **Football events/statistics:** 2022-23 onwards (goal minutes, cards, substitutions, referee,
  half-time score, team stats). Earlier seasons only have final scores.
- **Football odds:** stored pre-match prices exist from 2026-11-23 (extra markets from
  2026-11-24); card odds from 2026-12-09. There is no bookmaker history before that.
- **Closing odds (CLV):** tennis since 2026-10-02; football since late November 2026.

### External blockers to check at startup

- **api-tennis:** on 2026-12-09 the provider answered `cod 1006 "Please make the payment for your
  account!"`. Until the account is paid, live tennis collection, score updates and the historical
  serve backfill fail. The code is ready; run the backfill once the account is active again.
- **API-Football Pro:** paid until **2026-12-23**. While it lasts, `.env` sets
  `API_FOOTBALL_DAILY_CAP=6000` and `API_FOOTBALL_MIN_GAP=0.3`. **Remove those two lines when the
  plan expires** so the free-plan defaults (`90` / `6.5`) apply again. Everything already stored
  (events, stats, tables, injuries, line-ups) remains available after expiry.

---

## Architecture

```text
api-tennis ─┐
API-Football ┼─► n8n workflows ─► Prediction Engine (Python inside n8n)
Google News ┘        │                     │
                     ▼                     ▼
              FastAPI (internal) ───► PostgreSQL  ◄── migration_worker (legacy JSON files)
                     │
        ┌────────────┼───────────────────┐
        ▼            ▼                   ▼
   Vue frontend  Telegram bot     Workflow executor
      (nginx)      (commands)      (triggers n8n webhooks)
```

### Principles

1. **PostgreSQL is the source of truth.** JSON files in `storage/` are only a legacy bridge that
   `migration_worker` CDC-migrates into PostgreSQL.
2. **n8n orchestrates.** Collection, normalization, prediction and validation are workflows. The
   prediction scripts live in `n8n/prediction_engine/` and run inside the n8n container.
3. **FastAPI is read-only for the public** — with one exception: `POST`/`DELETE /api/v1/my-bets`
   write the user's own bets (the app runs on the user's machine, so they are not authenticated).
   All other writes go through `/api/v1/internal/*` guarded by `X-Internal-Api-Key`.
4. **Frozen evaluation.** Models that claim an edge are first run in shadow labs with a frozen
   specification and a freeze date. Only post-freeze matches count toward the verdict, and
   promotion requires enough samples **and** a confidence interval that excludes zero.
5. **Descriptive is not a signal.** Context panels (form, fatigue, injuries, referee, line-ups,
   news) are information. Several were measured against closing odds and found already priced in;
   the UI says so.

---

## Services

| Service | Container | Port | Notes |
|---|---|---|---|
| PostgreSQL 16 | `brainbets-postgres` | 5432 | Source of truth |
| Backend (FastAPI) | `brainbets-backend` | 8000 | Runs `alembic upgrade head` on start, then uvicorn |
| Frontend (Vue 3 + nginx) | `brainbets-frontend` | 80 | nginx proxies `/api` to `backend:8000` (Docker DNS resolver, variable-based `proxy_pass`) |
| n8n 1.44 | `brainbets-n8n` | 5678 | Workflows + prediction engine. User management disabled; runs as `node` |
| Workflow executor | `brainbets-workflow-executor` | 5001 | Thin HTTP proxy that fires n8n webhooks (also `/execute/pipeline`) |
| Telegram bot | `brainbets-telegram-bot` | — | Commands that call the workflow executor |
| Migration worker | `brainbets-migration-worker` | — | CDC: `storage/*.json` → PostgreSQL, then deletes old files |
| File writer | `brainbets-file-writer` | 5000 | **Deprecated**, kept for compatibility only |
| Observer Vision | `brainbets-vision` | 127.0.0.1:8765 | CPU tennis observation service (OCR scoreboard, confirmed points, effort/pose/ball proxies). Not used by the prediction engine; see `services/observer_vision/README.md` |

Backend code runs from the Docker image (it is not a bind mount): after changing anything under
`backend/src/`, rebuild the backend. Frontend changes need a frontend rebuild. The prediction
engine *is* a read-only bind mount, so engine changes take effect without a rebuild.

---

## Data providers

| Provider | Used for | Notes |
|---|---|---|
| **api-tennis.com** | Tennis fixtures, results, odds, standings, live scores, point-by-point | ATP singles main draw via `event_type_key=265`. **Never** pass `event_type_key` to `get_odds` (it filters the odds feed: 17 keys vs 90). No surface field — guessed from tournament name |
| **API-Football (api-sports.io)** | Football fixtures, results, odds (incl. extra/card markets), statistics, events, standings, injuries, line-ups | La Liga (140), Premier League (39), Champions League (2). The current pipeline, not the frozen one below |
| football-data.org / RapidAPI | Legacy football fixtures proxy | Frozen with `FOOTBALL_ENABLED=false` in `docker-compose.yml` (answers `{source: 'frozen'}` without calling anyone). The old `data_collection_db` football branch is inert; the active football path is the API-Football collect |
| Google News RSS | Player/team news headlines | No key. Filtered and classified without free-form LLM output in the questions panel |
| OpenAI GPT-4o-mini | Prediction reasoning enrichment + player-news classification | If it fails (e.g. no credits), local reasoning and raw headlines are kept |

---

## Daily pipelines (America/Bogota)

n8n runs with `GENERIC_TIMEZONE=America/Bogota`.

| Time | Workflow | What it does |
|---|---|---|
| 03:00 | `data_collection_db` | Collect today's and tomorrow's tennis (+ frozen football branch) |
| 03:15 | `train_models` | Elo/Poisson, tennis ML, calibration, ensemble weights, market anchor, labs, exact-score prior |
| 03:45 | `prediction_pipeline_db` | Features → predict today's matches |
| 08:00 | `morning_pipeline` | Collect + predict today (early matches, e.g. Davis Cup) |
| 10:00 | `football_pipeline` | Football collect (wait) → predict football today/tomorrow |
| 12:00 | `midday_pipeline` | Collect + predict **today only** |
| 20:00 | `evening_pipeline` | Collect + predict tomorrow (matches starting before 03:45) |
| hourly | `validation_db` | Update scores → capture closing odds → refresh player news → collect football → validate |
| every 10 min | `news_prematch` | One last news read 20–30 min before kick-off |
| ~12 h | `update_tennis_scores` / `update_scores` | Backfill finished scores and serve statistics |
| on demand | `historical_ingestion`, `prediction_pipeline_db_all` | Historical loads / full re-prediction |

`error_notifier` (Telegram error workflow) must stay **inactive on purpose**: n8n 1.44 cannot
activate an Error Trigger workflow, but it still runs it when another workflow fails.

---

## Prediction engines

Both engines live in `n8n/prediction_engine/` (`tennis.py`, `football.py`, shared `common.py`,
entry point `predict.py`). They receive normalized JSON from the workflows — never raw HTML.

### Tennis

Ensemble of surface Elo, general Elo (Glicko-2), two heuristic models, an XGBoost ML model and
no-margin bookmaker odds. Ensemble weights are fitted from validated outcomes with shrinkage
toward the historical constants (`PRIOR_STRENGTH=100`, chosen by walk-forward; revisit as the
sample grows). Markets emitted: **Match Winner, Set 1 Winner, Total Sets, Exact Set Score,
Total Aces**. Best-of-5 only in Grand Slams (detected by tournament name).

Exact Set Score was redesigned from a pure i.i.d. binomial to a blend with an empirical
Bayesian prior (`exact_score_prior_service.py`) after showing a statistically significant loss.
It is **paused as a betting market** (`PAUSED_BETTING_MARKETS`) but still predicted and validated.
Total Aces still has no collected odds, so it cannot be bet from the app.

### Football

Ensemble of Elo, Poisson attack/defence parameters (shrunk toward the league mean), form/H2H
heuristics and odds. Markets emitted: **Match Winner (1X2), Over/Under 2.5 Goals (exact Poisson
total), Both Teams To Score**. The Over/Under and BTTS markets carry `expectedValue`/Kelly from
the collected odds.

### Calibration and market anchor

- Confidence is calibrated against real outcomes (`calibration_service`), by sport/market with
  fallbacks. Only predictions created **before** kick-off are used for training.
- The displayed edge is anchored to the bookmaker: `p = w·p_model + (1−w)·p_market`, where
  `p_market` is the no-margin price and `w` is only used if its log-loss improvement over
  "market only" has a 95% CI above zero. **Today `w = 0`**, so every edge is just minus the
  bookmaker margin — deliberately, until a lab demonstrates otherwise.
- `POST /internal/train/models` retrains everything above daily (calibration, weights, anchor
  included), so n8n needs no extra training nodes.

---

## Evidence discipline: what is and is not proven

Measured and **not** demonstrated (do not re-try as signals without new evidence):

- Tennis point model (serve/return) vs closing odds: no improvement on 2,272 matches.
- Tennis ML vs closing odds: no significant improvement; the old 99.9% accuracy was a leakage
  artefact (historical winner always stored as player 1) and was fixed with mirroring.
- Football xG/shots on top of the shrunk Poisson: ~+0.003–0.005 on Over/Under 2.5 at best,
  nothing on 1X2. Corners add only a tiny amount over the league mean.
- A team's own goal-minute pattern forecasts *when* goals fall **worse** than the league shape.
- Tournament streaks, rest/load, surface, travel and layoff adjustments: already in the price
  or too small to measure. They are shown as context, not wired as edges (two small tennis
  adjustments do exist: travel disruption on Set 1 only, and layoff at match level).
- "Value in the soft book vs Pinnacle": large apparent edges in this feed were stale prices.

Measured and **kept**:

- **Bankroll significance test**: flat-stake yield per market with a two-tailed z-test; a market
  is only flagged as real edge/loss when `n ≥ 30` and the 95% CI excludes zero.
- **CLV (Closing Line Value)**: our price vs the closing price — the earliest honest signal.
  - Football model predictions (2026-12-28): 250 bets over 86 matches, mean CLV **−0.34%**,
    18.4% beat the close (Match Winner −0.5%, Both Teams To Score +0.1%, Over/Under 2.5 −0.6%).
  - **User's own bets:** 29 legs / 21 complete bets, mean CLV **+1.1%**, 55.2% beat the close.
    "Win at least one set": +2.1% (n=14). Small samples — read as early signal, not proof.
  - Tennis model CLV is captured the same way (since 2026-10-02) and shown in the Caja.

---

## Shadow labs

Frozen-specification, walk-forward labs. A verdict needs `MIN_POST_FREEZE` new matches **and** an
improvement interval excluding zero. Changing a spec means moving its freeze date.

| Lab | Sport | Market | Frozen | Needed |
|---|---|---|---|---|
| `set1` | Tennis | Set 1 Winner | 2026-10-10 | 300 |
| `matchWinner` | Tennis | Match Winner | 2026-10-13 | 300 |
| `totalSets` | Tennis | Deciding set | 2026-10-13 | 300 |
| `pointsSet1` / `pointsMatch` / `pointsTotalSets` / `pointsTotalGames` | Tennis | Point model vs price | 2026-10-13 / 2026-10-16 | 300 |
| Football Over/Under 2.5 | Football | Poisson vs price | 2026-11-23 | 300 |
| Football corners | Football | Total corners vs price | 2026-11-24 | 300 |
| Cards | Football | Total cards vs price | — | lab **not mounted** (odds collected from 2026-12-09; 13 matches with price at first load) |

Snapshot on 2026-12-28 (see Analytics → **Estado de la muestra** for the live numbers):
Set 1 276/300, Match Winner 257/300, Points 257/257/227, Total Sets 0, football Over/Under 2.5
20/300, Corners 40/300, cards odds collected on 56 matches (42 with a closing price) —
all still gathering sample.

---

## Bankroll, bets and CLV

- **Caja** (`/caja`): backtest over validated predictions *with stored odds*, settled by daily
  rounds with a 50% daily exposure cap. Strategies: percent, flat, fractional Kelly. Monte Carlo
  percentiles are honest (scenarios that never reach the target count as "never"). A single
  verdict (`sin_datos` / `pierde` / `edge_real` / `ya_alcanza` / `no_concluyente`) reconciles
  projection, Monte Carlo and yield significance. Per-market breakouts, CLV and temporal
  stability included.
- **Mis apuestas** (`/mis-apuestas`): register bets from the combo calculator (one leg per match,
  max 10, only before kick-off), with automatic settlement from the final score (including live
  mid-match settlement for tennis sets). Tennis and football never mix
  in one combo. A folded **CLV panel** compares the price taken with the closing line per leg.
- **Modes**: conservative (most probable with a real bookmaker price), risky (underdog only with
  clear historical arguments — never the model alone), and "both sides" of a match.
- **Combo calculator** (`localStorage` only, separate for tennis/football): probability that all
  legs hit, combined odds, payout for an amount, "10 in a row" probability.

---

## Frontend

Vue 3 + Pinia + Tailwind, served by nginx on port 80. Tennis and football have separate
front doors; general pages (Predictions, Matches, Analytics, Caja, Mis apuestas) are
filterable by sport.

| Route | Page |
|---|---|
| `/` | Dashboard (tennis): today, betting tab (value mode / safest mode), reliability search |
| `/futbol` · `/futbol/:id` | Football list by league + match detail (likely picks, news, simulation, team metrics, cards odds, standings & absences, line-ups with rotation/missing starters) |
| `/predictions` · `/predictions/:id` | Predictions with filters; detail with explanation, progress, surface/load/serve stats, tennis simulation and the finished-match report (aces, double faults, breaks, tiebreaks) |
| `/matches` | Match history by date range |
| `/analytics` | Accuracy KPIs, accuracy by day + best market, and the **sample-status** panel |
| `/caja` | Bankroll simulator (by market, today, simulation, audit details) |
| `/mis-apuestas` | Registered bets, summary by sport, own CLV panel |
| `/en-vivo` | Live tennis: point-by-point feed, "what happened", live-vs-model win probability and an animated court |

Frontend captures for design checks live in `frontend/audit/` (`npm run audit`, plus one-off
`shot-*.mjs` scripts such as `shot-football.mjs`, `shot-live.mjs`, `shot-team-metrics.mjs`).

---

## REST APIs

Base URL: `http://localhost:8000/api/v1` (browser: `/api/v1`).

### Public (read) — plus My Bets writes

```http
GET  /matches/latest
GET  /matches/by-date?from=YYYY-MM-DD&to=YYYY-MM-DD&sport=tennis|football
GET  /matches/best-bets?days=0
GET  /matches/bet-modes
GET  /matches/odds-movement
GET  /matches/player-surface-career?player=
GET  /matches/player-set-stats?date=
GET  /matches/player-points-per-set?player=
GET  /matches/player-recent-by-surface?player=&limit=3
GET  /matches/prediction-reliability?player=&surface=
GET  /matches/{external_id}/surface-stats | tournament-load | surface-load | serve-stats
GET  /matches/{external_id}/football-simulation
GET  /matches/{external_id}/football-team-metrics
GET  /matches/{external_id}/football-season-context
GET  /matches/{external_id}/football-lineups
GET  /matches/{external_id}/tennis-simulation
GET  /matches/{external_id}/tennis-match-report

GET  /predictions/latest
GET  /predictions/history?matchId=&sport=&market=&q=&from=&to=&limit=&days=
GET  /predictions/{id}/result
GET  /predictions/{id}/progress

GET  /analytics/accuracy
GET  /analytics/accuracy-by-day?days=30
GET  /analytics/dashboard
GET  /analytics/bankroll?initial=100&strategy=percent&stakePct=2&target=2&days=180&sport=&market=
GET  /analytics/lab
GET  /analytics/football-lab
GET  /analytics/football-corners-lab
GET  /analytics/football-team-metrics?league=<name|id>&window=30
GET  /analytics/football-clv?days=120
GET  /analytics/sample-status

GET  /results/latest
GET  /live/matches

GET  /my-bets?sport=tennis|football
GET  /my-bets/clv?sport=tennis|football
POST /my-bets            (write — see the exception note above)
DELETE /my-bets/{id}     (write — pending bets only)
```

> There is no `GET /matches/history`: use `/matches/by-date` (paginated, server-side).

### Internal (`X-Internal-Api-Key` required)

```http
POST /internal/matches/bulk                 (matches + odds; preserves pre-match prices)
POST /internal/matches/scores/bulk          (scores + score stats; always assigns a NEW dict)
POST /internal/predictions/bulk             (discards predictions for started matches)
POST /internal/predictions/progress
POST /internal/validate/predictions         (also settles user bets; isolated in try/except)
POST /internal/features/build?from=&to=&sport=
POST /internal/matches/tennis/enrich
POST /internal/matches/football/enrich
POST /internal/matches/tennis/closing-odds/capture?window_hours=6
POST /internal/matches/tennis/news/refresh?prematch=true
POST /internal/matches/football/news/refresh
POST /internal/matches/football/collect?wait=true
POST /internal/matches/football/stats-backfill
POST /internal/matches/football/events-backfill
POST /internal/matches/football/season-backfill?season=2026
POST /internal/matches/football/lineups-backfill?days=21&max_calls=300&wait=true
POST /internal/matches/tennis/serve-stats-backfill?days=150&wait=true
POST /internal/proxy | GET|POST /internal/cache | GET /internal/proxy/football/fixtures
POST /internal/ingest/historical
POST /internal/train/models                  (everything, defaults on)
POST /internal/train/calibration | ensemble-weights | market-anchor | set1-lab
POST /internal/train/football-lab | football-corners-lab | exact-score-prior
GET  /internal/predict/tennis-ml[/batch] | tennis-ensemble-weights | tennis-exact-score-prior
GET  /internal/validate/tennis-ensemble-walkforward?cutoff_frac=0.7   (diagnostics only)
```

Sync endpoints that run SQLAlchemy are plain `def`, not `async def` (gotcha #47: a slow query in
an `async def` freezes the whole backend because there is no threadpool).

---

## Project structure

```text
brainbets/
├── docker-compose.yml
├── AGENTS.md                 # hard-earned context and gotchas for agents (read it)
├── .env.example              # copy to .env; never commit real secrets
├── backend/
│   ├── main.py               # FastAPI app (NOT in src/)
│   ├── alembic/              # migrations (init.sql = extensions)
│   ├── requirements.txt
│   ├── src/
│   │   ├── timezone.py       # America/Bogota helpers (BOGOTA_TZ)
│   │   ├── domain/models.py  # SQLAlchemy models
│   │   ├── infrastructure/   # database.py, migration_worker.py
│   │   ├── application/      # services: elo, poisson, feature, calibration,
│   │   │                     #   ensemble weights, market anchor, labs, clv,
│   │   │                     #   bankroll, user bets, football_*, tennis_*, live_*, ...
│   │   └── presentation/     # routers (matches, predictions, results, analytics,
│   │                         #   my_bets, live, internal) + schemas
│   └── tests/application/    # pure-service tests (no DB)
├── frontend/
│   ├── src/views/            # Dashboard, Football(+Detail), Predictions(+Detail),
│   │                         #   MatchesHistory, Analytics, Caja, MyBets, Live
│   ├── src/components/       # MatchCard, Football*, Tennis*, Combo*, MyBetsClv, SampleStatus...
│   ├── src/stores/           # api.js (axios + GET cache) + pinia stores
│   ├── nginx.conf            # /api → backend:8000 via Docker DNS resolver
│   └── audit/                # Playwright audits + one-off shot-*.mjs captures
├── n8n/
│   ├── Dockerfile            # n8n 1.44 + Python
│   ├── prediction_engine/    # predict.py, tennis.py, football.py, common.py
│   └── workflows/            # sanitized JSON exports (placeholders, no secrets)
├── services/
│   ├── workflow_executor/    # webhook proxy + /execute/* endpoints
│   ├── telegram_bot/         # @coriousreybey_bot
│   └── file_writer/          # DEPRECATED (kept for compatibility)
├── scripts/                  # admin utilities (historical downloads, repairs)
├── schemas/                  # legacy JSON schemas
├── docs/                     # design/task docs (e.g. deepseek_metricas_por_equipo_futbol.md)
└── storage/                  # shared volume: models/, call counters, historical_raw/
```

---

## Setup

### Requirements

- Docker Desktop (or Docker Engine + Compose)
- Git
- ~4 GB free RAM
- Accounts/keys: Telegram bot, api-tennis, API-Football, OpenAI (optional but recommended)

### 1. Configure `.env`

```bash
cp .env.example .env   # then fill in every value
```

Secrets live only in `.env` (gitignored). Workflow JSONs in the repo contain placeholders
(`__INTERNAL_API_KEY__`, `__TENNIS_API_KEY__`, `__TELEGRAM_TOKEN__`, …) — **never commit real
values**, and re-inject them from `.env` before importing a workflow (see below).

### 2. Start everything

```bash
docker compose up -d --build
docker compose ps
```

The backend runs `alembic upgrade head` before uvicorn. Frontend: <http://localhost>.
Backend health: `curl http://localhost:8000/health`. n8n: <http://localhost:5678>
(`admin` / `brainbets123` by default).

### 3. Import workflows (repo copies are sanitized)

The live workflows already inside n8n keep their real secrets; the repo copies do not. To import
or re-import one, substitute the placeholders from `.env` in a **copy** first (never commit the
result). The CLI expects a JSON **array** (`[{...}]`), not a single object — wrap it before
importing. On Windows/PowerShell:

```powershell
$raw = Get-Content n8n/workflows/validation_db.json -Raw
$raw = $raw -replace '__INTERNAL_API_KEY__', $env:INTERNAL_API_KEY `
            -replace '__TENNIS_API_KEY__', $env:TENNIS_API_KEY `
            -replace '__TELEGRAM_TOKEN__', $env:TELEGRAM_TOKEN `
            -replace '__TELEGRAM_CHAT_ID__', $env:TELEGRAM_CHAT_ID
$wf = $raw | ConvertFrom-Json
$tmp = Join-Path $env:TEMP 'wf_arr.json'
Set-Content $tmp (ConvertTo-Json -InputObject @($wf) -Depth 100)
docker cp $tmp brainbets-n8n:/tmp/wf_arr.json
docker exec brainbets-n8n n8n import:workflow --input=/tmp/wf_arr.json
docker exec brainbets-n8n n8n update:workflow --id=validation_db --active=true
docker restart brainbets-n8n
```

> Safer for small changes: patch the live workflow directly in
> `/home/node/.n8n/database.sqlite` from inside the n8n container (Python is preinstalled) and
> `docker restart brainbets-n8n`, instead of CLI-importing (which re-exposes the placeholder bug).
> Never copy a Telegram token from one workflow to another — that step is for a human.

### 4. Activate the DB-first workflows

Activate **only** these (do **not** use `--all`: `error_notifier` must stay inactive):

```bash
for id in data_collection_db prediction_pipeline_db prediction_pipeline_db_all validation_db \
  update_scores update_scores_football update_scores_tennis update_tennis_scores telegram_bot \
  historical_ingestion train_models evening_pipeline midday_pipeline morning_pipeline \
  football_pipeline news_prematch; do
  docker exec brainbets-n8n n8n update:workflow --id=$id --active=true
done
docker restart brainbets-n8n
```

Webhooks only register after activation **and** a restart. If a daily "days at fixed hour"
schedule trigger stops firing after a restart (known n8n 1.44 bug), toggle it
`--active=false` then `--active=true` and restart n8n again.

### 5. Run the pipeline

```bash
curl -X POST http://localhost:5001/execute/pipeline        # collect → predict → validate
curl -X POST http://localhost:5001/execute/collect/tennis  # per-sport variants exist
# …or send /pipeline to @coriousreybey_bot in Telegram
```

---

## Environment variables

| Variable | Required | Notes |
|---|---|---|
| `DATABASE_URL` | yes (compose sets it) | `postgresql://brainbets:brainbets123@postgres:5432/brainbets` |
| `INTERNAL_API_KEY` | yes | Guards `/api/v1/internal/*`; no default in code |
| `TENNIS_API_KEY` | tennis | api-tennis key (query param `APIkey`). Also needed by the **backend** for closing-odds capture and serve backfill |
| `API_FOOTBALL_KEY` | football | api-sports.io key. Pro plan until 2026-12-23 |
| `API_FOOTBALL_DAILY_CAP` | no | Default `90` (free). Pro: `6000` — **remove after 2026-12-23** |
| `API_FOOTBALL_MIN_GAP` | no | Default `6.5` s (free). Pro: `0.3` — **remove after 2026-12-23** |
| `OPENAI_API_KEY` | recommended | GPT-4o-mini reasoning/news. Failures degrade gracefully |
| `TELEGRAM_TOKEN` / `TELEGRAM_CHAT_ID` | notifications | Bot + workflow notifications |
| `FOOTBALL_DATA_ORG_TOKEN` | legacy only | Only the frozen proxy path |
| `RAPIDAPI_KEY` | legacy only | Only the frozen proxy fallback |
| `FOOTBALL_ENABLED` | no | Default `false` in compose: freezes the **legacy** football fixtures path. The API-Football collect is separate and active |
| `WORKER_POLL_INTERVAL` / `WORKER_DELETE_AFTER_MIGRATE` / `WORKER_MIN_FILE_AGE_SECONDS` | no | migration_worker CDC tuning (`10` / `true` / `300`) |
| `N8N_BASIC_AUTH_USER` / `N8N_BASIC_AUTH_PASSWORD` | no | Defaults `admin` / `brainbets123` |

---

## Development

```bash
# Backend without Docker
cd backend
DATABASE_URL=postgresql://brainbets:brainbets123@localhost:5432/brainbets \
STORAGE_PATH=../storage PYTHONPATH=. uvicorn main:app --reload

# Frontend without Docker (vite proxies /api → localhost:8000)
cd frontend && npm run dev

# Migrations
docker exec brainbets-backend alembic upgrade head
cd backend && alembic revision --autogenerate -m "description"

# Rebuild a single service
docker compose build backend && docker compose up -d --no-deps backend
```

Conventions that matter:

- Backend imports are absolute with the `src.` prefix (`from src.application...`); `main.py`
  lives in `backend/`, not in `src/`.
- All user-facing dates are **America/Bogota**. Never write a naive datetime into a `timestamptz`
  column, and never format `match_date` without `to_bogota()`.
- JSONB columns: **never mutate in place** — always assign a new dict
  (`obj.extra_data = {**(obj.extra_data or {}), ...}`), or SQLAlchemy will not emit the UPDATE.
- New endpoint logic goes in `backend/src/application/` (pure functions + tests), routers stay thin.
- UI text is in Spanish; code comments/docs in this repo mix Spanish and English — follow the
  surrounding file.

---

## Testing

```bash
# Full backend suite (pure services, no DB) — Git Bash on Windows:
MSYS_NO_PATHCONV=1 docker run --rm --network none \
  -v "$(pwd -W)/backend/tests:/app/tests:ro" \
  -v "$(pwd -W)/backend/src:/app/src:ro" \
  -e DATABASE_URL=postgresql://x:x@localhost/x -e INTERNAL_API_KEY=x \
  brainbets-backend python -m pytest tests/application -q
```

Current suite: **364 tests**. Frontend audits (`frontend/audit/run-audit.mjs`) cover overflow,
axe-core violations and errors per route/viewport; one-off captures are `shot-*.mjs` scripts.

---

## Important gotchas

Full list in [`AGENTS.md`](AGENTS.md). The ones that bite most:

- **`async def` + sync SQLAlchemy freezes the backend** (no threadpool). Use plain `def`.
- **JSONB in-place mutation is silently lost.** Always reassign a new dict.
- **Re-importing a workflow without re-injecting secrets** leaves literal `__INTERNAL_API_KEY__`
  placeholders that fail silently (403s for months). Prefer patching the live sqlite.
- **n8n 1.44**: `options.continueOnFail` is ignored (use node-level `onError`); the `If` node
  uses `combinator` inside `conditions` and `empty`/`notEmpty` operators; a node returning 0
  items quietly kills the serial chain (use sentinel items); `Execute Command` runs once with an
  argv limit (~128 KB — keep prediction payloads small, strip display-only fields before the engine).
- **Prediction IDs** are `PRED-{match-date}-{hash(matchId|market)}`. If the date prefix changes,
  you get duplicates instead of updates.
- **Names**: never resolve players by surname after stripping initials (it merged brothers).
  Always check initials are compatible.
- **api-tennis `get_odds`**: never pass `event_type_key` — it filters the odds feed.
- **`event_status: '1'`** (number) means *not started*; real live detection is `event_live === '1'`
  or `Set N`.
- **Dates**: `match_date` was once stored 5 hours early (Bogota wall-clock read as UTC); the
  migration that fixed it is in alembic history. Localize on write, convert on read.

---

## Roadmap

### Done

- PostgreSQL source of truth + DB-first n8n workflows; legacy file pipeline retired.
- Real providers: api-tennis (tennis) and API-Football (football).
- Calibration, market anchor, ensemble walk-forward, frozen shadow labs, CLV capture.
- Bankroll simulator (Caja), registered bets with auto-settlement, combo calculator, bet modes.
- Live tennis page (point-by-point), tennis/football match simulations.
- Football depth: events/stats backfills, referee + card timing, team metrics, standings,
  injuries, line-ups with rotation/missing starters, card odds collection.
- Sample-status panel across all signals.

### In progress / next

- Accumulate card-odds samples (~300 matches) → mount the cards lab (same method as corners).
- Pay/renew api-tennis and API-Football (Pro expires 2026-12-23) or fall back to free-plan caps.
- Re-run the ensemble walk-forward when validated tennis samples grow (shrinkage should decrease).
- Re-measure Exact Set Score after its empirical-prior redesign; keep it paused until it earns it.

### Planned (not built)

- MCP server exposing the prediction engine to agents (`predict_football()`, `predict_tennis()`,
  `get_best_picks()`, `get_player_analysis()`).
- Multi-sport expansion (NBA, MLB, eSports) and live in-play pricing — only with collected
  closing/live odds to measure against.

---

*See [`AGENTS.md`](AGENTS.md) for the full history of decisions, measurements and gotchas.*
