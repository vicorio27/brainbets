<template>
  <details class="mb-6 rounded-lg border border-slate-200 bg-white" @toggle="onToggle">
    <summary class="flex cursor-pointer flex-wrap items-center justify-between gap-2 px-3 py-2 text-sm">
      <span class="font-semibold text-slate-800">Estado de la muestra</span>
      <span v-if="data" class="text-xs text-slate-600">{{ pending }} juntando muestra · {{ data.labs.length }} laboratorios</span>
      <span v-else class="text-xs text-slate-600">qué falta para poder concluir</span>
    </summary>
    <div class="space-y-3 border-t border-slate-100 px-3 py-3 text-xs text-slate-700">
      <p v-if="loading" class="text-slate-500">Calculando…</p>
      <p v-else-if="error" class="text-amber-800">No se pudo cargar: {{ error }}</p>
      <template v-else-if="data">
        <p>Esto no dice si hay ventaja: dice cuánta muestra falta para poder decirlo. Un laboratorio se pronuncia cuando llega a los partidos que pide y su intervalo de mejora excluye el cero.</p>

        <div class="overflow-x-auto" tabindex="0">
          <table class="w-full min-w-[42rem] text-left">
            <thead class="text-slate-500">
              <tr>
                <th class="py-1 pr-2 font-medium">Laboratorio</th>
                <th class="px-2 font-medium">Deporte</th>
                <th class="px-2 font-medium">Evaluados</th>
                <th class="px-2 font-medium">Falta</th>
                <th class="px-2 font-medium">Estado</th>
                <th class="px-2 font-medium">Mejora (IC)</th>
              </tr>
            </thead>
            <tbody>
              <tr v-for="l in data.labs" :key="l.sport + l.key" class="border-t border-slate-100">
                <td class="py-1 pr-2">{{ l.market }}</td>
                <td class="px-2">{{ l.sport === 'tennis' ? 'Tenis' : 'Fútbol' }}</td>
                <td class="px-2 tabular-nums">{{ l.evaluated }} / {{ l.needed }}</td>
                <td class="px-2 tabular-nums">{{ l.remaining }}</td>
                <td class="px-2">
                  <span class="rounded px-1.5 py-0.5" :class="levelClass(l.level)">{{ l.levelText }}</span>
                </td>
                <td class="px-2 tabular-nums">
                  <template v-if="l.improvement != null">{{ pct(l.improvement) }} ({{ pct(l.ciLow) }} a {{ pct(l.ciHigh) }})</template>
                  <span v-else class="text-slate-400">—</span>
                </td>
              </tr>
            </tbody>
          </table>
        </div>

        <div class="grid grid-cols-1 gap-2 md:grid-cols-2">
          <div class="rounded border border-slate-200 p-2">
            <div class="font-medium text-slate-800">Cuotas de tarjetas (fútbol)</div>
            <p class="text-slate-600">
              {{ data.cards.withOdds }} partidos con cuota previa · {{ data.cards.withClosing }} con cuota de cierre.
            </p>
            <p class="text-amber-800">Laboratorio sin montar: necesita {{ data.cards.needed }} partidos evaluables y un modelo de tarjetas. Las cuotas se acumulan desde el 9-dic.</p>
          </div>
          <div class="rounded border border-slate-200 p-2">
            <div class="font-medium text-slate-800">CLV de tus apuestas</div>
            <p v-if="data.userBets.n" class="text-slate-600">
              {{ data.userBets.n }} selecciones con cierre · {{ data.userBets.bets }} apuestas completas ·
              <b :class="tone(data.userBets.avgClv)">{{ pct(data.userBets.avgClv) }}</b> de media ·
              {{ pct(data.userBets.positivePct) }} mejor que el cierre.
            </p>
            <p v-else class="text-slate-500">Todavía sin selecciones con cuota de cierre.</p>
            <p class="text-slate-500">Sin umbral fijo: cada selección suma. Es la señal más temprana que tenemos.</p>
          </div>
        </div>

        <p class="rounded bg-amber-50 px-2 py-1 text-amber-900">{{ data.note }}</p>
      </template>
    </div>
  </details>
</template>

<script setup>
import { computed, ref } from 'vue'
import api from '../stores/api.js'

const data = ref(null)
const loading = ref(false)
const error = ref('')

const pct = (x) => (x == null ? '—' : `${x > 0 ? '+' : ''}${(x * 100).toFixed(1)}%`)
const tone = (x) => (x == null ? 'text-slate-500' : x > 0 ? 'text-emerald-700' : x < 0 ? 'text-red-700' : 'text-slate-700')
const levelClass = (level) => ({
  juntando_muestra: 'bg-amber-100 text-amber-900',
  demostrado: 'bg-emerald-100 text-emerald-900',
  no_demostrado: 'bg-slate-100 text-slate-700',
  descartado: 'bg-red-100 text-red-800',
  sin_laboratorio: 'bg-slate-100 text-slate-700',
}[level] || 'bg-slate-100 text-slate-700')
const pending = computed(() => (data.value?.labs || []).filter((l) => l.level === 'juntando_muestra').length)

async function onToggle(e) {
  if (!e.target.open || data.value || loading.value) return
  loading.value = true
  error.value = ''
  try {
    data.value = (await api.get('/analytics/sample-status')).data
  } catch (err) {
    error.value = err.response?.data?.detail || err.message
  } finally {
    loading.value = false
  }
}
</script>
