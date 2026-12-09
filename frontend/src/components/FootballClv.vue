<template>
  <details class="mb-4 rounded-lg border border-slate-200 bg-white" @toggle="onToggle">
    <summary class="flex cursor-pointer flex-wrap items-center justify-between gap-2 px-3 py-2 text-sm">
      <span class="font-medium text-slate-800">CLV · ¿le ganamos a la cuota de cierre?</span>
      <span v-if="data && data.n" class="text-xs text-slate-600">{{ pct(data.avgClv) }} de media · {{ data.n }} apuestas con cierre</span>
      <span v-else class="text-xs text-slate-600">precio nuestro contra el cierre</span>
    </summary>
    <div class="space-y-2 border-t border-slate-100 px-3 py-2 text-xs text-slate-700">
      <p v-if="loading" class="text-slate-500">Calculando…</p>
      <p v-else-if="error" class="text-amber-800">No se pudo cargar: {{ error }}</p>
      <template v-else-if="data && data.n">
        <p>
          CLV = cuota nuestra / cuota de cierre − 1. <b>Positivo</b> significa que conseguimos mejor precio que el cierre;
          es la señal de ventaja más temprana (cada apuesta aporta un número), pero <b>no es lo mismo que ganar</b>.
          Se compara lo que usamos al predecir con la foto que el collect toma en los ~100 minutos antes del inicio.
        </p>
        <div class="grid grid-cols-2 gap-2 sm:grid-cols-4">
          <div class="rounded bg-slate-50 p-2"><div class="text-slate-500">CLV medio</div><div class="text-base font-semibold" :class="tone(data.avgClv)">{{ pct(data.avgClv) }}</div></div>
          <div class="rounded bg-slate-50 p-2"><div class="text-slate-500">Mediana</div><div class="text-base font-semibold" :class="tone(data.medianClv)">{{ pct(data.medianClv) }}</div></div>
          <div class="rounded bg-slate-50 p-2"><div class="text-slate-500">Mejor que el cierre</div><div class="text-base font-semibold">{{ pct(data.positivePct) }}</div></div>
          <div class="rounded bg-slate-50 p-2"><div class="text-slate-500">Muestra</div><div class="text-base font-semibold">{{ data.n }} apuestas</div><div class="text-slate-500">{{ data.matches }} partidos</div></div>
        </div>

        <div class="overflow-x-auto" tabindex="0">
          <table class="w-full min-w-[36rem] text-left">
            <thead class="text-slate-500">
              <tr>
                <th class="py-1 pr-2 font-medium">Mercado</th>
                <th class="px-2 font-medium">n</th>
                <th class="px-2 font-medium">CLV medio</th>
                <th class="px-2 font-medium">Mediana</th>
                <th class="px-2 font-medium">Mejor que el cierre</th>
                <th class="px-2 font-medium">Cuota media nuestra</th>
                <th class="px-2 font-medium">Cuota media de cierre</th>
              </tr>
            </thead>
            <tbody>
              <tr v-for="m in data.byMarket" :key="m.market" class="border-t border-slate-100">
                <td class="py-1 pr-2">{{ m.market }}</td>
                <td class="px-2 tabular-nums">{{ m.n }}</td>
                <td class="px-2 font-medium tabular-nums" :class="tone(m.avgClv)">{{ pct(m.avgClv) }}</td>
                <td class="px-2 tabular-nums" :class="tone(m.medianClv)">{{ pct(m.medianClv) }}</td>
                <td class="px-2 tabular-nums">{{ pct(m.positivePct) }}</td>
                <td class="px-2 tabular-nums">{{ m.avgOurOdds }}</td>
                <td class="px-2 tabular-nums">{{ m.avgClosingOdds }}</td>
              </tr>
            </tbody>
          </table>
        </div>

        <details class="border-t border-slate-100 pt-1" @click.stop>
          <summary class="cursor-pointer text-slate-700">Últimas apuestas con cierre ({{ data.items.length }})</summary>
          <div class="mt-1 overflow-x-auto" tabindex="0">
            <table class="w-full min-w-[34rem] text-left">
              <thead class="text-slate-500">
                <tr><th class="py-1 pr-2 font-medium">Fecha</th><th class="px-2 font-medium">Partido</th><th class="px-2 font-medium">Mercado</th><th class="px-2 font-medium">Pick</th><th class="px-2 font-medium">Nuestra</th><th class="px-2 font-medium">Cierre</th><th class="px-2 font-medium">CLV</th></tr>
              </thead>
              <tbody>
                <tr v-for="(i, k) in data.items.slice(0, 25)" :key="`${i.matchId}-${i.market}-${k}`" class="border-t border-slate-100">
                  <td class="py-1 pr-2 tabular-nums">{{ i.date }}</td>
                  <td class="px-2">{{ i.match }}</td>
                  <td class="px-2">{{ i.market }}</td>
                  <td class="px-2">{{ i.pick }}</td>
                  <td class="px-2 tabular-nums">{{ i.ourOdds }}</td>
                  <td class="px-2 tabular-nums">{{ i.closingOdds }}</td>
                  <td class="px-2 font-medium tabular-nums" :class="tone(i.clv)">{{ pct(i.clv) }}</td>
                </tr>
              </tbody>
            </table>
          </div>
        </details>
        <p class="rounded bg-amber-50 px-2 py-1 text-amber-900">{{ data.note }}</p>
      </template>
      <p v-else class="text-slate-600">
        Todavía no hay partidos con cuota de cierre y una predicción anterior al inicio. La muestra empieza con la captura de cierre.
      </p>
    </div>
  </details>
</template>

<script setup>
import { ref } from 'vue'
import api from '../stores/api.js'

const data = ref(null)
const loading = ref(false)
const error = ref('')

const pct = (x) => (x == null ? '—' : `${x > 0 ? '+' : ''}${(x * 100).toFixed(1)}%`)
const tone = (x) => (x == null ? 'text-slate-500' : x > 0 ? 'text-emerald-700' : x < 0 ? 'text-red-700' : 'text-slate-700')

async function onToggle(e) {
  if (!e.target.open || data.value || loading.value) return
  loading.value = true
  error.value = ''
  try {
    data.value = (await api.get('/analytics/football-clv', { params: { days: 180 } })).data
  } catch (err) {
    error.value = err.response?.data?.detail || err.message
  } finally {
    loading.value = false
  }
}
</script>
