# Tarea para DeepSeek: Métricas por equipo de fútbol (tramos de gol y "qué se dio más")

> Documento de implementación autocontenido. Léelo entero antes de escribir código.
> Lee también `AGENTS.md` (raíz del repo): tiene las reglas del proyecto y los "gotchas" que ya costaron caro.
> Todo texto que vea el usuario va **en español**.

---

## 0. Restricción dura del usuario (no negociable)

> "No cambies nada de la arquitectura del proyecto ni nada. Solo agrega lo que es necesario y no
> edites nada de lo que ya funciona."

Esto significa:

- **SOLO AGREGAR.** Todos los archivos de este feature son **nuevos**. En archivos existentes solo se
  agregan líneas al final de una sección (un import, un tag de componente, una ruta nueva); **jamás se
  modifica ni se borra una línea existente**.
- **No se toca:** el pipeline (collect/predict/validate), los workflows de n8n, el motor de
  predicción (`n8n/prediction_engine/football.py`), **nada de tenis**, los servicios existentes
  (leerlos está bien, editarlos no), los esquemas/modelos de la base (no hay migración nueva), y
  `docker-compose.yml`.
- Este feature es **100 % descriptivo y de solo lectura** desde PostgreSQL. No cambia ninguna
  predicción, no genera señales de apuesta, no llama a ninguna API externa (cero llamadas a
  API-Football).

---

## 1. Qué hay que construir

Tres cosas, todas sobre los datos de fútbol que YA están guardados (Champions League, La Liga y
Premier League — las únicas ligas con datos de eventos y estadísticas):

1. **Perfil de goles por tramo de cada equipo** — la métrica pedida: "qué equipos cumplen con
   meter un gol por lo menos en cada segmento del partido" con los 7 tramos
   (0-15, 16-30, 31-45, 46-60, 61-75, 76-90, 90+). Ver §3: la versión literal (los 7 tramos en un
   MISMO partido) da **0 casos en 4.137 partidos**, así que la métrica se define en su forma útil:
   % de partidos en los que el equipo marca en cada tramo + qué equipos cubren los 7 tramos en su
   ventana reciente.
2. **"Qué estadística se dio más en cada partido" después de terminado** — por partido terminado:
   recuento de goles, córners, tarjetas, faltas, tiros, offsides…; cuál fue la más frecuente en
   absoluto y cuál se dio más **de lo normal** para esa liga; y qué marcadores "salió" (más de 2.5,
   ambos anotan, roja, penal, remontada…). Agregado por equipo: qué estadística lidera más a menudo
   en sus partidos.
3. **Las demás métricas con el mismo tratamiento** — inventario de §4: ganar (total, de local, de
   visitante), goles a favor/contra, ambos anotan, valla invicta, córners, tarjetas, faltas, tiros,
   xG, posesión, offsides, penales, autogoles, resultado al descanso, remontadas. Cada una como
   tabla por equipo con su muestra (`n`) y en la misma ventana de datos.

Todo se muestra en el frontend como paneles plegados (`<details>`), con `n` visible siempre y la
nota de que **es información descriptiva, no una señal de apuesta** (en este proyecto se midió
varias veces que la cuota ya incluye lo que estos números dicen; ver `AGENTS.md` 2026-10-13 y
2026-11-23: el patrón de minutos propio de cada equipo predijo PEOR que el de la liga).

---

## 2. Realidad de los datos (verificada el 2026-12-09 contra PostgreSQL)

### Ventana útil: temporada 2022-23 → hoy

| Liga | Terminados 22-23→hoy | Con eventos de gol | Con `team_stats` |
|---|---|---|---|
| Champions League | 1.177 | 1.150 | ~1.042 |
| La Liga | 1.671 | 1.611 | 1.633 |
| Premier League | 1.660 | 1.630 | 1.660 |

- Antes de 2022-23 (temporadas 2010-11 → 2021-22 de los archivos históricos) **solo hay marcador
  final**: sin minutos de gol, sin estadísticas. Esas temporadas **quedan fuera** de este feature
  (no mezclar ventanas: cada fila del perfil lleva su `n` y este feature promete datos completos).
- Partidos muy recientes aún sin eventos (~60 Liga, ~40 Premier, ~27 Champions, sobre todo de
  noviembre-diciembre 2026): **correr primero los backfills existentes** (§8, paso 0). Son
  endpoints que ya existen y se reanudan solos; ~30-70 por liga quedarán para siempre sin eventos
  (fixtures que no emparejaron con la API) — el `n` de cada equipo simplemente los excluye.
- La Champions **sí tiene `team_stats`** (la nota vieja de `AGENTS.md` que dice lo contrario está
  desactualizada; verificado con datos reales: p. ej. un partido del 4-nov-2026 tiene
  corner_kicks, fouls, xG, posesión).

### Formato exacto de lo guardado (`matches.extra_data`, JSONB)

```
goals:     [{m: minuto (1-94), x: minutos de descuento (0-16), s: home|away (el lado que ANOTA), k: g|p|o}]
           g = gol, p = penal, o = autogol — la API ya acredita el autogol al equipo que se
           beneficia (verificado contra marcadores; NO invertirlo).
reds:      [{m, s}]            s = lado del expulsado
halftime:  {home, away}        marcador al descanso
team_stats: {home: {...}, away: {...}}   claves (snake_case, números): corner_kicks, yellow_cards,
           red_cards, fouls, total_shots, shots_on_goal, shots_off_goal, shots_insidebox,
           shots_outsidebox, blocked_shots, expected_goals, ball_possession, passes, passes_accurate,
           total_passes, offsides, free_kicks, goalkeeper_saves, goals_prevented
```

- Marcador final: `match_scores` con `period='FULL_TIME'` (`home_score`/`away_score`), unido por
  `match_id`. Lados: `match_competitors` con `side` `home`/`away` y `competitor_id`.
- Descuentos (verificado en los datos): primer tiempo llega como `m=45, x=1..9` (272 goles);
  segundo tiempo como `m=90, x=1..16` (~490 goles) y algunos sueltos como `m=91..94` con `x=0`.

### Regla de denominador (crítico)

El `n` de cada métrica cuenta **solo partidos con el dato que la métrica necesita**:

- métricas de tramos/penales/autogoles → solo partidos con `extra_data['goals']` (clave presente,
  aunque sea array vacío: un 0-0 con eventos es un partido válido sin goles);
- métricas de córners/tiros/faltas/xG/posesión → solo partidos con `team_stats` con esa clave;
- métricas de resultado/descanso/remontada → partidos con marcador FULL_TIME (+ `halftime` para las
  de descanso).

Nunca dividir por el total de partidos si al partido le falta el dato.

### Deduplicación (salvaguarda)

Un mismo (fecha ±0, local, visitante) podría existir dos veces (histórico de archivos + API). Hoy
los totales por temporada cuadran (380/380), pero por seguridad: si aparece un duplicado exacto,
conservar la fila con eventos (`goals`) para el cálculo. Una pasada de dedup por
`(fecha, local, visitante)` antes de agregar.

---

## 3. La métrica de los tramos (definición congelada)

### Los 7 tramos

| # | Tramo | Regla con los datos reales (`m` = minuto, `x` = descuento) |
|---|---|---|
| 0 | `0-15` | `m <= 15` |
| 1 | `16-30` | `16 <= m <= 30` |
| 2 | `31-45` | `31 <= m <= 45` — **incluye el descuento del 1T** (`m=45, x>0` cae AQUÍ; el usuario no pidió tramo 45+ aparte) |
| 3 | `46-60` | `46 <= m <= 60` |
| 4 | `61-75` | `61 <= m <= 75` |
| 5 | `76-90` | `76 <= m <= 90` con `x == 0` |
| 6 | `90+` | `m = 90` con `x > 0`, o `m > 90` |

Etiquetas para la UI: `["0-15", "16-30", "31-45", "46-60", "61-75", "76-90", "90+"]`.
Esta definición **no** toca los `BANDS` de 6 tramos de `football_simulation_service.py` (esa
especificación está medida y congelada; queda como está).

### Hallazgo que hay que saber (y decirle al usuario)

- **"Marcar en los 7 tramos en un MISMO partido" tiene 0 casos en los 4.137 partidos con eventos
  (22-23 → hoy, las tres ligas).** Un equipo necesitaría 7+ goles repartidos exactamente. Si alguien
  filtra por eso, la respuesta honesta es "nadie todavía" — mostrar el dato más cercano: el máximo
  de tramos que un equipo cubrió en un partido y en cuál fue.
- Distribución REAL de los 12.731 goles por tramo (ambos lados, todas las ligas):
  `0-15: 1603 · 16-30: 1741 · 31-45: 2225 · 46-60: 2022 · 61-75: 2099 · 76-90: 2285 · 90+: 756`.
  Los goles suben hacia el final de cada tiempo; el 90+ es el más escaso.
- Sobre una ventana de 30 partidos, **casi cualquier ataque decente cubre los 7 tramos** (con ~1.4
  goles/partido, la probabilidad de no marcar JAMÁS en 0-15 en 30 partidos es ~0.02%). Por eso la
  tabla muestra dos barras: **cobertura en los últimos 30** (contexto) y **cobertura en los últimos
  10** (la vara estricta que sí discrimina), más el % por tramo.

### Métricas de tramo por equipo (en su liga, ventana de N partidos, N default 30)

Para cada tramo `i` (0..6):

- `scoredPct[i]` = % de sus N partidos donde el equipo marcó ≥1 gol en el tramo (goles con su `s`);
- `concededPct[i]` = % donde recibió ≥1 en el tramo;
- `scoredInLast10[i]` = si marcó ahí en alguno de sus últimos 10.

Más:

- `coveredLast30` = número de tramos con ≥1 gol suyo en los últimos 30 (0-7) y `coveredAll30`
  (true/false, solo con `n >= 20`);
- `coveredLast10` = ídem en los últimos 10;
- `bestMatch` = partido (fecha, rival, marcador) donde más tramos cubrió (para responder lo del
  "casi 7/7");
- `scoredBothHalvesPct`, `over05FirstHalfPct`, `over05SecondHalfPct` (del mismo array de goles).

Ventana: últimos N partidos del equipo **en esa liga** (Champions es una "liga" propia: un equipo
tiene ~40 partidos desde 22-23, así que ahí N efectivo es el máximo disponible). `MIN_N = 10` para
mostrar algo; menos → "muestra insuficiente". El `n` va siempre visible.

---

## 4. Inventario de las demás métricas (el "mismo tratamiento")

Todas por equipo, en su liga, misma ventana y misma regla de denominador (§2), cada una como
`{key, label, value, n}` agrupada para la UI:

| Grupo | Métricas | Fuente |
|---|---|---|
| Resultado | winPct, drawPct, lossPct; homeWinPct (n_local), awayWinPct (n_visitante); ganabaAlDescanso y ganó (pct, n con halftime); remontasGanadas (perdía al descanso y ganó) | `match_scores` + `halftime` |
| Goles | goalsForAvg, goalsAgainstAvg; over05/15/25 de los partidos del equipo (total); bttsPct; vallaInvictaPct; sinMarcarPct; penalesA favor (cuenta, `k='p'`); autogolesA favor (cuenta, `k='o'`) | `match_scores` + `goals` |
| Tramos | §3 completo | `goals` |
| Córners | cornersForAvg, cornersAgainstAvg; over7.5/8.5/9.5/10.5/11.5 del partido (pct) | `team_stats.corner_kicks` |
| Tarjetas y faltas | yellowAvg (equipo), cardsTotalAvg (partido, amarillas+rojas ambos lados), over3.5/4.5 tarjetas (pct), rojaEnPartidoPct, foulsAvg (partido) | `team_stats.yellow_cards/red_cards/fouls` + `reds` |
| Tiros y xG | shotsAvg, shotsOnGoalAvg, xgForAvg, xgAgainstAvg, possessionAvg, offsidesAvg | `team_stats` |

No van al perfil: pases/saves/goals_prevented/free_kicks (ruido para el usuario; quedan en la base
por si acaso). **Nada de esto se conecta al motor ni a `footballPicks.js`**: es solo pantalla.

---

## 5. "Qué estadística se dio más en cada partido" (partidos terminados)

Por cada partido `FINISHED` con datos, un objeto `matchReport`:

1. **Recuento**: `goals` (total), `corners` (home+away `corner_kicks`), `cards` (amarillas+rojas,
   ambos lados), `fouls`, `shots`, `offsides`. Cada uno con su valor.
2. **La más frecuente en absoluto** (`mostFrequent`): la de mayor conteo. Spoiler honesto que la UI
   debe asumir: casi siempre son las **faltas** — es la respuesta literal a "cuál se dio más" y está
   bien mostrarla, pero sola no informa.
3. **La que más se dio DE LO NORMAL** (`standout`): para goles/córners/tarjetas/faltas/tiros/
   offsides se calcula el promedio por partido de esa LIGA (`leagueAverages`, solo partidos con el
   dato, misma ventana 22-23→hoy); `standout` = la estadística con mayor razón
   `valor / promedio_liga`, y **solo se nombra si la razón ≥ 1.3** (si no: "partido dentro de lo
   normal para su liga"). Es la parte interesante: "córners: 14 (la liga promedia 9.9)".
4. **Qué salió** (`hits`): over2.5, btts, roja en el partido, penal marcado, autogol, remontada
   (ganaba el que perdía al descanso), y `maxSegmentsBySide` = máximo de tramos que cubrió un lado
   en ese partido (con el lado y la lista).

Agregado por equipo (`dominantSummary`, ventana de N): % de sus partidos donde cada estadística fue
el `standout`, promedios de cada recuento, y % de partidos con cada `hit` (esto último ya es §4, se
reutiliza).

**Dónde se ve**: en el detalle de un partido terminado (`/futbol/:id`) como panel "Qué se dio más
en este partido". La tabla por liga (§7) muestra por equipo su estadística "más liderada".

---

## 6. Arquitectura — solo archivos nuevos (+ 4 puntos de inserción puramente aditivos)

### Backend nuevo: `backend/src/application/football_team_metrics_service.py`

Patrón de `goals_trend_service.py` / `football_simulation_service.py`: **funciones puras sin DB**
(testeables) + una o dos funciones que arman los datos con una query acotada.

```python
SEGMENTS = [(0,15),(16,30),(31,45),(46,60),(61,75),(76,90),(90,None)]
SEGMENT_LABELS = ["0-15","16-30","31-45","46-60","61-75","76-90","90+"]
WINDOW = 30        # partidos por equipo (default)
MIN_N = 10         # menos que esto -> "muestra insuficiente"
STANDOUT_RATIO = 1.3
COVER_MIN_N = 20   # para afirmar coveredAll30

# --- puras ---
segment_of(goal: dict) -> int                    # regla exacta de §3 (test de bordes obligatorio)
segments_by_side(goals: list, side: str) -> set[int]
team_segment_profile(match_rows) -> dict          # scoredPct/concededPct/coveredLast30/coveredLast10/bestMatch...
team_metric_rows(match_rows, stats_rows) -> dict # §4, agrupado por grupos
league_averages(league_rows) -> dict              # promedios por partido para el standout
match_report(match_row, stats_row, league_avg) -> dict   # §5 (mostFrequent, standout, hits, recuento)
dominant_summary(reports) -> dict

# --- con DB (acotadas, ver reglas de rendimiento) ---
metrics_for_match(db, match) -> dict | None       # panel del fixture: home/away + contexto de liga
league_metrics_table(db, league_id, window) -> dict  # tabla por liga: una pasada, cache 10 min en proceso
```

`match_rows` = lista newest-first de `(goals, my_side, rival_side, score_o_halftime, match_meta)` de
los partidos del equipo en su liga; el servicio puro no toca SQLAlchemy.

Reglas para las partes con DB:

- Una sola query por equipo (como `_team_matches` de `football_simulation_service.py`): join
  `MatchCompetitor`, filtro por liga y `match.match_date < fecha_del_partido` (para el panel de un
  fixture: **solo partidos anteriores**, sin look-ahead; el `matchReport` de un partido terminado
  sí usa el propio partido). `.limit(window)` y traer `extra_data` ya filtrado en Python.
- `league_metrics_table`: UNA query por liga (todos los terminados 22-23→hoy con `goals` o
  `team_stats`), agrupar en Python. Cache en proceso de 10 min (dict simple con timestamp, como
  `tennis_stats_service`).
- Fechas: `src.timezone.to_bogota()` para cualquier `match_date` que se muestre.
- No escribir NADA en la base (cero `commit`, cero mutaciones de JSONB — gotcha #43 no aplica
  porque no se escribe, pero tampoco lo provoques).

### Rutas nuevas (aditivas)

En `backend/src/presentation/routers/matches.py` (junto a la de `football-simulation`, sin tocar las
existentes):

- `GET /api/v1/matches/{match_id}/football-team-metrics` → `metrics_for_match` del fixture (404 si
  el id no es de fútbol). Función **`def`**, no `async def` (gotcha #47).

En `backend/src/presentation/routers/analytics.py` (junto a `/football-lab`):

- `GET /api/v1/analytics/football-team-metrics?league=<league_id>&window=30` →
  `league_metrics_table`. `league` opcional: sin él, las tres ligas (La Liga, Premier League,
  Champions League por nombre en la tabla `leagues`). `def`, no `async def`.

### Frontend nuevo

- `frontend/src/components/FootballTeamMetrics.vue` — panel plegado del DETALLE
  (`/futbol/:id`): perfil de los dos equipos (tramos con % y cobertura, tabla de métricas §4,
  dominantSummary) y, si el partido está terminado, arriba del panel el "Qué se dio más en este
  partido" (§5). Estilo de los paneles existentes (`FootballSimulation.vue`): `<details>` con
  resumen informativo, tablas compactas, `n` visible, nota fija al pie: "Información descriptiva;
  no está medida contra la cuota y no es una señal de apuesta". Llama a la API directo con el
  adaptador `stores/api.js` (el fútbol no pasa por stores, mismo patrón que `Football.vue`).
- `frontend/src/components/FootballTeamMetricsTable.vue` — panel plegado por LIGA para
  `Football.vue`: filas por equipo con `n`, cobertura 30 (✓ 7/7 o N/7), cobertura 10, % por tramo
  (7 mini-columnas), y la estadística que más lidera. Arriba: "Equipos que cubren los 7 tramos en
  sus últimos 30: …" (chips). Prop: `leagueId` (la página ya itera ligas).

### Inserciones permitidas (LO ÚNICO que se edita de archivos existentes, solo agregar líneas)

1. `FootballDetail.vue`: import + `<FootballTeamMetrics :match-id="match.matchId" :key="match.matchId" />`
   justo después de `<FootballSimulation ... />` (mismo bloque).
2. `Football.vue`: import + un tag `<FootballTeamMetricsTable :league-id="…" />` dentro de la
   sección de cada liga (la que ya itera).
3. `AGENTS.md`: entrada nueva bajo "Recent updates" (convención del proyecto, §9).
4. Opcional siguiendo el patrón del repo: `frontend/audit/shot-team-metrics.mjs` (captura el panel,
   como `shot-football.mjs`).

### Tests nuevos: `backend/tests/application/test_football_team_metrics_service.py`

Solo funciones puras, estilo de los tests existentes:

- `segment_of` en TODOS los bordes con casos reales: `(15,0)→0, (16,0)→1, (30,0)→1, (31,0)→2,
  (45,0)→2, (45,3)→2 (descuento 1T), (46,0)→3, (60,0)→3, (61,0)→4, (75,0)→4, (76,0)→5, (90,0)→5,
  (90,1)→6, (90,16)→6, (93,0)→6`.
- `segments_by_side` ignora el lado contrario y los `k` no importan (g/p/o cuentan igual para el
  tramo: un penal en 90+ es gol del tramo 90+).
- Perfil: equipo con 3 partidos sintéticos → % por tramo, cobertura, `bestMatch`.
- Denominador: un partido SIN `goals` no entra al `n` de tramos; un partido SIN `team_stats` no
  entra al `n` de córners; un 0-0 con `goals: []` SÍ cuenta (0 tramos cubiertos).
- `match_report`: el más frecuente (faltas), el standout con razón ≥ 1.3, y con razones bajas →
  "dentro de lo normal"; hits (remontada, penal, roja, over2.5, btts).
- `MIN_N`: con `n < 10` devuelve "muestra insuficiente" y no números.

---

## 7. Preguntas que el feature debe responder tal cual (criterio de aceptación funcional)

Con los datos del 2026-12-09, al abrir la tabla de una liga debe poder responderse:

1. "¿Qué equipos cumplieron marcar en cada tramo?" → lista de los que cubren 7/7 en sus últimos 30
   (y cuántos cubren en los últimos 10, la vara estricta). Y la aclaración: en un MISMO partido
   nadie (0 de 4.137) — con el récord (quién más cubrió y cuándo).
2. "¿Qué se dio más en este partido?" → panel del partido terminado: recuento, la más frecuente y
   la que más se salió de lo normal de su liga, con los hits.
3. "¿Cómo le va con el resto de métricas?" → la tabla §4 del equipo (ganar, local/visitante,
   córners, tarjetas, xG…), todo con `n`.

---

## 8. Orden de ejecución

Paso 0 (operativo, endpoints existentes, SIN código nuevo): completar los eventos de los partidos
recientes:

```
POST /api/v1/internal/matches/football/events-backfill    (con la clave interna; espera o corre en 2do plano, se reanuda solo)
POST /api/v1/internal/matches/football/stats-backfill
```

Luego: servicio → tests → rutas → componentes → deploy
(`docker compose build backend frontend -q && docker compose up -d --no-deps backend frontend`) →
verificación manual de los tres puntos de §7 contra la app en el puerto 80 → captura del panel →
entrada en `AGENTS.md`.

```bash
# Tests (Git Bash en Windows; en Linux/macOS quitar MSYS_NO_PATHCONV y usar $(pwd))
MSYS_NO_PATHCONV=1 docker run --rm --network none \
  -v "$(pwd -W)/backend/tests:/app/tests:ro" \
  -e DATABASE_URL=postgresql://x:x@localhost/x -e INTERNAL_API_KEY=x \
  brainbets-backend python -m pytest tests/application -q
```

---

## 9. Reglas del repo que aplican aquí (resumen; si hay contradicción, manda `AGENTS.md`)

| Regla | Detalle |
|---|---|
| Imports | Absolutos: `from src.application...`, `from src.domain...` |
| Endpoints | `def`, no `async def` (gotcha #47: SQLAlchemy síncrono) |
| Lógica pura + tests | Cálculos en el servicio nuevo sin DB; tests en `backend/tests/application/` |
| Fechas | Hora Bogotá con `to_bogota()`; nunca formatear `match_date` crudo |
| JSONB | Este feature NO escribe en la base; si por algo escribieras, reasignar dict nuevo (gotcha #43) |
| Migraciones | Ninguna (todo lee `extra_data` ya guardado) |
| Secretos | Nada nuevo; no hay llamadas externas |
| Commits | Mensaje en inglés; no commitear `storage/`; revisar el diff antes |
| Documentar | Entrada en `AGENTS.md` → "Recent updates (2026-XX-XX)" en español con números y límites |

### Límites que la UI debe decir sin vergüenza

- Ventana real: **2022-23 → hoy**; antes de eso solo marcadores (por eso un equipo "histórico"
  muestra n≈160 en Liga/Premier y n≈40 en Champions, no 500).
- Champions: pocos partidos por equipo/temporada → perfiles más ruidosos; el `n` avisa.
- Descriptivo, **no señal de apuesta**: no hay histórico de cuotas de estos mercados antes del
  24-nov-2026 (`odds_extra`) y el patrón de minutos por equipo ya se midió (predijo peor que el de
  la liga; `AGENTS.md` 2026-11-23, `eval_minutes.py`). Mostrar el dato, no prometer valor.
- "La que más se dio" en absoluto casi siempre son faltas; lo que discrimina es el `standout`
  contra el promedio de la liga.
