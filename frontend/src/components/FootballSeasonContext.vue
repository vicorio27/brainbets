<template>
  <details class="mt-4 rounded-lg border border-slate-200 bg-white" @toggle="onToggle">
    <summary class="flex cursor-pointer flex-wrap items-center justify-between gap-2 px-3 py-2 text-sm">
      <span class="font-semibold text-slate-800">Clasificación y ausencias</span>
      <span class="text-xs text-slate-600">puesto, forma y ausencias</span>
    </summary>
    <div class="space-y-3 border-t border-slate-100 px-3 py-3 text-xs text-slate-700">
      <p v-if="loading" class="text-slate-500">Calculando…</p>
      <p v-else-if="error" class="text-amber-800">No se pudo cargar: {{ error }}</p>
      <template v-else-if="data">
        <template v-if="data.standings.home || data.standings.away">
          <h3 class="text-sm font-semibold text-slate-800">Clasificación {{ data.standings.label || data.standings.season }}</h3>
          <div class="overflow-x-auto" tabindex="0">
            <table class="w-full min-w-[38rem] text-left">
              <thead class="text-slate-500">
                <tr>
                  <th class="py-1 pr-2 font-medium">Equipo</th><th class="px-2 font-medium">Pos</th>
                  <th class="px-2 font-medium">Pts</th><th class="px-2 font-medium">PJ</th>
                  <th class="px-2 font-medium">G-E-P</th><th class="px-2 font-medium">GF-GC</th>
                  <th class="px-2 font-medium">Forma</th><th class="px-2 font-medium">Zona</th>
                </tr>
              </thead>
              <tbody>
                <tr v-for="(row, side) in [data.standings.home, data.standings.away]" :key="side" class="border-t border-slate-100">
                  <td class="py-1 pr-2 font-medium">{{ side === 0 ? data.home : data.away }}</td>
                  <template v-if="row">
                    <td class="px-2 tabular-nums">{{ row.rank }}</td>
                    <td class="px-2 font-medium tabular-nums">{{ row.points }}</td>
                    <td class="px-2 tabular-nums">{{ row.played }}</td>
                    <td class="px-2 tabular-nums">{{ row.win }}-{{ row.draw }}-{{ row.lose }}</td>
                    <td class="px-2 tabular-nums">{{ row.goalsFor }}-{{ row.goalsAgainst }}</td>
                    <td class="px-2 tracking-wide">{{ row.form || '—' }}</td>
                    <td class="px-2 text-slate-600">{{ row.description || '—' }}</td>
                  </template>
                  <td v-else colspan="7" class="px-2 text-slate-500">Sin fila en la tabla guardada.</td>
                </tr>
              </tbody>
            </table>
          </div>
        </template>
        <p v-else class="text-slate-500">Todavía no se ha cargado la clasificación de esta liga.</p>

        <section>
          <h3 class="text-sm font-semibold text-slate-800">{{ data.injuries.scope === 'season' ? 'Ausencias registradas en la temporada' : 'Ausencias recientes' }}</h3>
          <p class="text-slate-500">
            {{ data.injuries.scope === 'season'
              ? 'Último registro de cada jugador en esa temporada (lesión, sanción u otro motivo).'
              : 'Último registro de cada jugador en las últimas 3 semanas (lesión, sanción u otro motivo).' }}
          </p>
          <div class="mt-1 grid grid-cols-1 gap-2 md:grid-cols-2">
            <div v-for="(list, side) in [data.injuries.home, data.injuries.away]" :key="side" class="rounded border border-slate-200 p-2">
              <div class="mb-1 font-medium text-slate-800">{{ side === 0 ? data.home : data.away }}</div>
              <ul v-if="list && list.length" class="space-y-0.5">
                <li v-for="p in list" :key="p.player" class="flex justify-between gap-2">
                  <span>{{ p.player }}<span v-if="p.reason" class="text-slate-500"> · {{ p.reason }}</span></span>
                  <span class="text-slate-400">{{ p.date }}</span>
                </li>
              </ul>
              <p v-else class="text-slate-500">Sin ausencias recientes registradas.</p>
            </div>
          </div>
        </section>

        <p class="rounded bg-amber-50 px-2 py-1 text-amber-900">{{ data.note }}</p>
      </template>
    </div>
  </details>
</template>

<script setup>
import { ref } from 'vue'
import api from '../stores/api.js'

const props = defineProps({ matchId: { type: String, required: true } })
const data = ref(null)
const loading = ref(false)
const error = ref('')

async function onToggle(e) {
  if (!e.target.open || data.value || loading.value) return
  loading.value = true
  error.value = ''
  try {
    data.value = (await api.get(`/matches/${props.matchId}/football-season-context`)).data
  } catch (err) {
    error.value = err.response?.data?.detail || err.message
  } finally {
    loading.value = false
  }
}
</script>
