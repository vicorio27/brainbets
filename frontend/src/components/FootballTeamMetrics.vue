<template>
  <details class="mt-4 rounded-lg border border-slate-200 bg-white" @toggle="onToggle">
    <summary class="flex cursor-pointer flex-wrap items-center justify-between gap-2 px-3 py-2 text-sm">
      <span class="font-semibold text-slate-800">Métricas por equipo</span>
      <span class="text-xs text-slate-600">tramos de gol, goles, córners, tarjetas, tiros y xG</span>
    </summary>
    <div class="space-y-4 border-t border-slate-100 px-3 py-3 text-xs text-slate-700">
      <p v-if="loading" class="text-slate-500">Calculando…</p>
      <p v-else-if="error" class="text-amber-800">No se pudo calcular: {{ error }}</p>
      <template v-else-if="data">
        <p v-if="data.referee" class="rounded bg-slate-50 px-2 py-1">
          <b>Árbitro:</b> {{ data.referee.name }}
          <template v-if="data.referee.n === 0"> · sin historial con datos en esta liga.</template>
          <template v-else-if="data.referee.insufficient">
            · solo {{ data.referee.n }} partidos con dato; todavía no hay promedio fiable
            <template v-if="data.referee.cardsAvg != null">({{ data.referee.cardsAvg }} tarjetas por partido)</template>.
          </template>
          <template v-else>
            · {{ data.referee.n }} partidos: <b>{{ data.referee.cardsAvg }}</b> tarjetas y
            <b>{{ data.referee.foulsAvg }}</b> faltas por partido · <b>{{ pctText(data.referee.redPct) }}</b> con expulsión.
          </template>
        </p>

        <section v-if="data.report" class="rounded border border-emerald-200 bg-emerald-50 p-2">
          <h3 class="text-sm font-semibold text-emerald-900">Qué se dio más en este partido</h3>
          <p class="mt-1 text-slate-700">
            <b>{{ data.report.home }} {{ data.report.score }} {{ data.report.away }}</b>
          </p>
          <div class="mt-1 flex flex-wrap gap-x-3 gap-y-1 text-slate-700">
            <span v-for="c in countEntries" :key="c.key"><span class="text-slate-500">{{ c.label }}:</span> <b>{{ c.value }}</b></span>
          </div>
          <p v-if="data.report.mostFrequent" class="mt-1">
            Lo más frecuente: <b>{{ data.report.mostFrequent.label }} ({{ data.report.mostFrequent.value }})</b>.
          </p>
          <p v-if="data.report.standout" class="mt-1">
            Lo que más se salió de lo normal: <b>{{ data.report.standout.label }} {{ data.report.standout.value }}</b>
            (la liga promedia {{ data.report.standout.leagueAvg }}, {{ data.report.standout.ratio }}×).
          </p>
          <p v-else class="mt-1 text-slate-600">Nada se salió de lo normal para su liga.</p>
          <p v-if="data.report.hits && data.report.hits.length" class="mt-1 flex flex-wrap gap-1">
            <span v-for="h in data.report.hits" :key="h.key" class="rounded px-1.5 py-0.5"
                  :class="h.value ? 'bg-white text-emerald-800' : 'bg-slate-100 text-slate-500'">
              {{ h.value ? '✓' : '✗' }} {{ h.label }}
            </span>
          </p>
          <p v-if="data.report.maxSegmentsBySide" class="mt-1">
            Más tramos cubiertos por un lado en este partido: <b>{{ data.report.maxSegmentsBySide.team }}</b>
            ({{ data.report.maxSegmentsBySide.count }}/7<span v-if="data.report.maxSegmentsBySide.segments.length">: {{ data.report.maxSegmentsBySide.segments.join(', ') }}</span>).
          </p>
          <p class="mt-1 text-slate-500">{{ data.report.note }}</p>
        </section>

        <section v-for="block in blocks" :key="block.team" class="rounded border border-slate-200 p-2">
          <div class="flex flex-wrap items-baseline justify-between gap-2">
            <h3 class="text-sm font-semibold text-slate-800">{{ block.team }}</h3>
            <span class="text-slate-500">
              {{ block.n }} partidos con datos de goles
              <span v-if="block.insufficient" class="ml-1 rounded bg-amber-100 px-1.5 py-0.5 text-amber-900">muestra insuficiente</span>
            </span>
          </div>

          <p class="mt-1 text-slate-700">
            Cubre <b>{{ n7(block.segments.coveredLast30) }}/7</b> tramos en sus últimos 30 partidos
            · <b>{{ n7(block.segments.coveredLast10) }}/7</b> en sus últimos 10.
          </p>

          <div class="mt-1 overflow-x-auto" tabindex="0">
            <table class="w-full min-w-[30rem] text-left">
              <thead class="text-slate-500">
                <tr>
                  <th class="py-1 pr-2 font-medium">Tramo</th>
                  <th class="px-2 font-medium">Marca</th>
                  <th class="px-2 font-medium">Goles</th>
                  <th class="px-2 font-medium">Recibe</th>
                  <th class="px-2 font-medium">Goles recibidos</th>
                  <th class="px-2 font-medium">En los últimos 10</th>
                </tr>
              </thead>
              <tbody>
                <tr v-for="(label, i) in block.segments.labels" :key="label" class="border-t border-slate-100">
                  <td class="py-1 pr-2 tabular-nums">{{ label }}'</td>
                  <td class="px-2 tabular-nums">{{ pctText(block.segments.scoredPct[i]) }}</td>
                  <td class="px-2 font-medium tabular-nums">{{ numText(block.segments.scoredGoals[i]) }}</td>
                  <td class="px-2 tabular-nums">{{ pctText(block.segments.concededPct[i]) }}</td>
                  <td class="px-2 font-medium tabular-nums">{{ numText(block.segments.concededGoals[i]) }}</td>
                  <td class="px-2">{{ block.segments.scoredInLast10[i] ? '✓' : '—' }}</td>
                </tr>
              </tbody>
            </table>
          </div>
          <p v-if="block.segments.bestMatch" class="mt-1 text-slate-600">
            Su mejor partido: {{ block.segments.bestMatch.date }} contra {{ block.segments.bestMatch.opponent }}
            <span v-if="block.segments.bestMatch.score">({{ block.segments.bestMatch.score }})</span>:
            {{ block.segments.bestMatch.count }} tramos.
          </p>

          <p class="mt-2">
            <b>Lo que más lidera:</b>
            <span v-if="block.dominant && block.dominant.mostLed" class="ml-1">
              {{ block.dominant.mostLed.label }} ({{ pctText(block.dominant.mostLed.pct) }} de sus partidos)
            </span>
            <span v-else class="ml-1 text-slate-500">todavía nada destaca sobre la media de la liga.</span>
          </p>

          <details v-for="group in block.metrics.groups" :key="group.key" class="mt-1 border-t border-slate-100 pt-1" @click.stop>
            <summary class="cursor-pointer text-slate-700">{{ group.label }}</summary>
            <div class="overflow-x-auto" tabindex="0">
              <table class="w-full min-w-[20rem] text-left">
                <tbody>
                  <tr v-for="row in group.rows" :key="row.key" class="border-t border-slate-100">
                    <td class="py-0.5 pr-2">{{ row.label }}</td>
                    <td class="px-2 text-right font-medium tabular-nums">{{ valueText(row) }}</td>
                    <td class="px-2 text-right text-slate-500 tabular-nums">n={{ row.n }}</td>
                  </tr>
                </tbody>
              </table>
            </div>
          </details>
        </section>

        <p class="rounded bg-amber-50 px-2 py-1 text-amber-900">
          Información descriptiva con los partidos anteriores de cada equipo en esta liga (desde 2022-23).
          No está medida contra la cuota y no es una señal de apuesta.
        </p>
      </template>
    </div>
  </details>
</template>

<script setup>
import { computed, ref } from 'vue'
import api from '../stores/api.js'

const props = defineProps({ matchId: { type: String, required: true } })
const data = ref(null)
const loading = ref(false)
const error = ref('')

const pctText = (x) => (x == null ? '—' : `${Math.round(x * 100)}%`)
const numText = (x) => (x == null ? '—' : x)
const n7 = (x) => (x == null ? '—' : x)
const valueText = (row) => {
  if (row.value == null) return '—'
  if (row.unit === 'pct') return row.count == null ? `${Math.round(row.value * 100)}%` : `${Math.round(row.value * 100)}% · ${row.count}/${row.n}`
  if (row.unit === 'avg') return row.total == null ? row.value : `${row.value} · ${row.total} en ${row.n}`
  return row.value
}

const blocks = computed(() => (data.value ? [data.value.homeMetrics, data.value.awayMetrics] : []))
const countEntries = computed(() => {
  const c = data.value?.report?.counts || {}
  const labels = { goals: 'Goles', corners: 'Córners', cards: 'Tarjetas', fouls: 'Faltas', shots: 'Tiros', offsides: 'Offsides' }
  return Object.entries(c).filter(([, v]) => v != null).map(([key, value]) => ({ key, label: labels[key] || key, value }))
})

async function onToggle(e) {
  if (!e.target.open || data.value || loading.value) return
  loading.value = true
  error.value = ''
  try {
    data.value = (await api.get(`/matches/${props.matchId}/football-team-metrics`)).data
  } catch (err) {
    error.value = err.response?.data?.detail || err.message
  } finally {
    loading.value = false
  }
}
</script>
