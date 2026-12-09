<template>
  <details class="mt-4 rounded-lg border border-slate-200 bg-white" @toggle="onToggle">
    <summary class="flex cursor-pointer flex-wrap items-center justify-between gap-2 px-3 py-2 text-sm">
      <span class="font-semibold text-slate-800">Alineaciones</span>
      <span class="text-xs text-slate-600">once inicial, formación y suplentes</span>
    </summary>
    <div class="space-y-3 border-t border-slate-100 px-3 py-3 text-xs text-slate-700">
      <p v-if="loading" class="text-slate-500">Calculando…</p>
      <p v-else-if="error" class="text-amber-800">No se pudo cargar: {{ error }}</p>
      <template v-else-if="data">
        <p v-if="!data.lineups" class="text-slate-600">
          Todavía no hay alineaciones guardadas. La API las publica cerca del inicio; el collect las pide
          cuando el partido está a menos de dos horas y reintenta hasta que aparecen.
        </p>
        <div v-else class="grid grid-cols-1 gap-3 md:grid-cols-2">
          <section v-for="side in ['home', 'away']" :key="side" class="rounded border border-slate-200 p-2">
            <div class="flex flex-wrap items-baseline justify-between gap-2">
              <h3 class="text-sm font-semibold text-slate-800">{{ side === 'home' ? data.home : data.away }}</h3>
              <span class="text-slate-500">
                <span v-if="data.lineups[side].formation">{{ data.lineups[side].formation }}</span>
                <span v-if="data.lineups[side].coach"> · {{ data.lineups[side].coach }}</span>
              </span>
            </div>
            <ul class="mt-1 space-y-0.5">
              <li v-for="p in data.lineups[side].startXI" :key="p.name + p.number" class="flex justify-between gap-2">
                <span><span class="text-slate-400">{{ p.number ?? '—' }}</span> {{ p.name }}</span>
                <span class="text-slate-400">{{ position(p.pos) }}</span>
              </li>
            </ul>
            <p v-if="data.lineups[side].subs && data.lineups[side].subs.length" class="mt-2 text-slate-500">
              <b class="text-slate-700">Suplentes:</b>
              <span v-for="(p, i) in data.lineups[side].subs" :key="p.name + p.number">{{ i ? ' · ' : ' ' }}{{ p.name }}</span>
            </p>
          </section>
        </div>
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

const POSITIONS = { G: 'Portero', D: 'Defensa', M: 'Medio', F: 'Delantero' }
const position = (p) => POSITIONS[p] || p || '—'

async function onToggle(e) {
  if (!e.target.open || data.value || loading.value) return
  loading.value = true
  error.value = ''
  try {
    data.value = (await api.get(`/matches/${props.matchId}/football-lineups`)).data
  } catch (err) {
    error.value = err.response?.data?.detail || err.message
  } finally {
    loading.value = false
  }
}
</script>
