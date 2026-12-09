<template>
  <details class="mb-4 rounded-lg border border-slate-200 bg-white" @toggle="onToggle">
    <summary class="flex cursor-pointer flex-wrap items-center justify-between gap-2 px-3 py-2 text-sm">
      <span class="font-medium text-slate-800">Métricas por equipo · tramos de gol</span>
      <span v-if="table" class="text-xs text-slate-600">{{ covering30.length }} con los 7 tramos en los últimos 30</span>
      <span v-else class="text-xs text-slate-600">goles, córners, tarjetas, xG</span>
    </summary>
    <div class="space-y-2 border-t border-slate-100 px-3 py-2 text-xs text-slate-700">
      <p v-if="loading" class="text-slate-500">Calculando…</p>
      <p v-else-if="error" class="text-amber-800">No se pudo cargar: {{ error }}</p>
      <template v-else-if="table">
        <div>
          <b>Equipos que cubren los 7 tramos en sus últimos {{ table.window }}:</b>
          <span v-if="!covering30.length" class="text-slate-500">todavía ninguno.</span>
          <span v-else class="ml-1 inline-flex flex-wrap gap-1">
            <span v-for="name in covering30" :key="name" class="rounded bg-emerald-100 px-1.5 py-0.5 text-emerald-900">{{ name }}</span>
          </span>
        </div>
        <p class="text-slate-600">
          En sus últimos 10 lo cubren <b>{{ covering10.length }}</b><span v-if="covering10.length" class="ml-1">({{ covering10.join(', ') }})</span>.
          La vara estricta es esa: en 30 partidos casi cualquier ataque decente toca los 7 tramos.
        </p>
        <p v-if="table.bestSingleMatch" class="rounded bg-slate-50 px-2 py-1 text-slate-700">
          En un MISMO partido nadie lo logra: el récord es <b>{{ table.bestSingleMatch.count }}/7</b> —
          {{ table.bestSingleMatch.team }}, {{ table.bestSingleMatch.date }} contra {{ table.bestSingleMatch.opponent }}
          ({{ table.bestSingleMatch.segments.join(', ') }}).
        </p>

        <div class="overflow-x-auto" tabindex="0">
          <table class="w-full min-w-[46rem] text-left">
            <thead class="text-slate-500">
              <tr>
                <th class="py-1 pr-2 font-medium">Equipo</th>
                <th class="px-1 font-medium">n</th>
                <th class="px-1 font-medium">30</th>
                <th class="px-1 font-medium">10</th>
                <th v-for="label in table.teams[0]?.segments.labels || []" :key="label" class="px-1 text-right font-medium">{{ label }}</th>
                <th class="pl-2 font-medium">Lo que más lidera</th>
              </tr>
            </thead>
            <tbody>
              <tr v-for="t in table.teams" :key="t.teamId || t.team" class="border-t border-slate-100">
                <td class="py-1 pr-2">{{ t.team }}</td>
                <td class="px-1 tabular-nums">{{ t.segments.n }}<span v-if="t.insufficient" class="text-amber-800">*</span></td>
                <td class="px-1 tabular-nums" :class="t.segments.coveredAll30 ? 'font-semibold text-emerald-800' : ''">{{ n7(t.segments.coveredLast30) }}/7</td>
                <td class="px-1 tabular-nums" :class="t.segments.coveredAll10 ? 'font-semibold text-emerald-800' : ''">{{ n7(t.segments.coveredLast10) }}/7</td>
                <td v-for="(label, i) in t.segments.labels" :key="label" class="px-1 text-right tabular-nums">
                  <div class="font-medium">{{ countText(t.segments.scoredCount[i], t.segments.n) }}</div>
                  <div class="text-[10px] leading-tight text-slate-500">{{ pctText(t.segments.scoredPct[i]) }}</div>
                </td>
                <td class="pl-2">{{ t.dominant && t.dominant.mostLed ? t.dominant.mostLed.label : '—' }}</td>
              </tr>
            </tbody>
          </table>
        </div>
        <p class="text-slate-500">
          * menos de {{ table.minN }} partidos con datos de goles: muestra insuficiente. En cada tramo va la cantidad de partidos en que marcó (de los N) y debajo el %. {{ table.note }}
        </p>
      </template>
    </div>
  </details>
</template>

<script setup>
import { computed, ref } from 'vue'
import api from '../stores/api.js'

const props = defineProps({ leagueId: { type: String, required: true } })
const table = ref(null)
const loading = ref(false)
const error = ref('')

const pctText = (x) => (x == null ? '—' : `${Math.round(x * 100)}%`)
const countText = (c, n) => (c == null ? '—' : `${c}/${n}`)
const n7 = (x) => (x == null ? '—' : x)
const covering30 = computed(() => table.value?.coverAll30 || [])
const covering10 = computed(() => table.value?.coverAll10 || [])

async function onToggle(e) {
  if (!e.target.open || table.value || loading.value) return
  loading.value = true
  error.value = ''
  try {
    const r = await api.get('/analytics/football-team-metrics', { params: { league: props.leagueId, window: 30 } })
    table.value = (r.data.leagues || [])[0] || null
    if (!table.value) error.value = 'no hay datos de esta liga todavía'
  } catch (err) {
    error.value = err.response?.data?.detail || err.message
  } finally {
    loading.value = false
  }
}
</script>
