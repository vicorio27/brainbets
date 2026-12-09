<template>
  <details class="mt-6 rounded-lg border border-slate-200 bg-white" @toggle="onToggle">
    <summary class="flex cursor-pointer flex-wrap items-center justify-between gap-2 px-3 py-2 text-sm">
      <span class="font-semibold text-slate-800">Qué se dio más en el partido</span>
      <span class="text-xs text-slate-600">aces, dobles faltas, breaks y tiebreaks</span>
    </summary>
    <div class="space-y-3 border-t border-slate-100 px-3 py-3 text-xs text-slate-700">
      <p v-if="loading" class="text-slate-500">Calculando…</p>
      <p v-else-if="error" class="text-amber-800">No se pudo calcular: {{ error }}</p>
      <template v-else-if="data">
        <p v-if="!data.report" class="text-slate-600">{{ data.note }}</p>
        <template v-else>
          <p>
            <b>{{ data.report.player1 }}</b> {{ data.report.score }} <b>{{ data.report.player2 }}</b>
            <span v-if="data.report.tournament" class="text-slate-500">· {{ data.report.tournament }}</span>
          </p>

          <p class="flex flex-wrap gap-x-3 gap-y-1">
            <span v-for="c in countEntries" :key="c.key"><span class="text-slate-500">{{ c.label }}:</span> <b>{{ c.value }}</b></span>
          </p>

          <p v-if="data.report.mostFrequent">
            La que más se repitió: <b>{{ data.report.mostFrequent.label }} ({{ data.report.mostFrequent.value }})</b>.
          </p>
          <p v-if="data.report.standout">
            Lo que más se salió de lo normal: <b>{{ data.report.standout.label }} {{ data.report.standout.value }}</b>
            (el ATP promedia {{ data.report.standout.atpAvg }} por partido, {{ data.report.standout.ratio }}×).
          </p>
          <p v-else class="text-slate-600">Nada se salió de lo normal para el ATP.</p>

          <p class="flex flex-wrap gap-1">
            <span v-for="h in data.report.hits" :key="h.key" class="rounded px-1.5 py-0.5"
                  :class="h.value ? 'bg-white text-emerald-800' : 'bg-slate-100 text-slate-500'">
              {{ h.value ? '✓' : '✗' }} {{ h.label }}
            </span>
          </p>

          <div class="overflow-x-auto" tabindex="0">
            <table class="w-full min-w-[52rem] text-left">
              <thead class="text-slate-500">
                <tr>
                  <th class="py-1 pr-2 font-medium">Jugador</th>
                  <th class="px-2 font-medium">Aces</th>
                  <th class="px-2 font-medium">Dobles faltas</th>
                  <th class="px-2 font-medium">1ª al saque</th>
                  <th class="px-2 font-medium">Pts con 1º</th>
                  <th class="px-2 font-medium">Pts con 2º</th>
                  <th class="px-2 font-medium">Pts al saque</th>
                  <th class="px-2 font-medium">Juegos al saque</th>
                  <th class="px-2 font-medium">Breaks</th>
                  <th class="px-2 font-medium">Pts de break</th>
                </tr>
              </thead>
              <tbody>
                <tr v-for="p in data.report.players" :key="p.side" class="border-t border-slate-100">
                  <td class="py-1 pr-2 font-medium">{{ p.name }}</td>
                  <td class="px-2 tabular-nums">{{ num(p.aces) }}</td>
                  <td class="px-2 tabular-nums">{{ p.doubleFaults == null ? 'sin dato' : p.doubleFaults }}</td>
                  <td class="px-2 tabular-nums">{{ pctText(p.firstServePct) }}</td>
                  <td class="px-2 tabular-nums">{{ fraction(p.firstServeWonPct, p.firstServeWon, p.firstServeTotal) }}</td>
                  <td class="px-2 tabular-nums">{{ fraction(p.secondServeWonPct, p.secondServeWon, p.secondServeTotal) }}</td>
                  <td class="px-2 tabular-nums">{{ fraction(p.servePtsWonPct, p.servePtsWon, p.servePtsTotal) }}</td>
                  <td class="px-2 tabular-nums">{{ fraction(p.holds, p.serveGamesWon, p.serveGamesTotal) }}</td>
                  <td class="px-2 tabular-nums">{{ fraction(p.breaksPct, p.breaks, p.returnGamesTotal) }}</td>
                  <td class="px-2 tabular-nums">{{ fraction(p.breakPointsWon == null || p.breakPointsTotal == null ? null : p.breakPointsWon / p.breakPointsTotal, p.breakPointsWon, p.breakPointsTotal) }}</td>
                </tr>
              </tbody>
            </table>
          </div>

          <p class="rounded bg-amber-50 px-2 py-1 text-amber-900">{{ data.report.note }}</p>
        </template>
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

const LABELS = { aces: 'Aces', doubleFaults: 'Dobles faltas', breaks: 'Breaks', tiebreaks: 'Tiebreaks', totalGames: 'Games', totalPoints: 'Puntos' }
const ORDER = ['aces', 'doubleFaults', 'breaks', 'tiebreaks', 'totalGames', 'totalPoints']

const num = (x) => (x == null ? '—' : x)
const pctText = (x) => (x == null ? '—' : `${Math.round(x * 100)}%`)
const fraction = (pct, won, total) => {
  if (pct == null) return '—'
  return `${Math.round(pct * 100)}%${won == null || total == null ? '' : ` (${won}/${total})`}`
}

const countEntries = computed(() => {
  const c = data.value?.report?.counts || {}
  return ORDER.filter((k) => c[k] != null).map((k) => ({ key: k, label: LABELS[k], value: c[k] }))
})

async function onToggle(e) {
  if (!e.target.open || data.value || loading.value) return
  loading.value = true
  error.value = ''
  try {
    data.value = (await api.get(`/matches/${props.matchId}/tennis-match-report`)).data
  } catch (err) {
    error.value = err.response?.data?.detail || err.message
  } finally {
    loading.value = false
  }
}
</script>
