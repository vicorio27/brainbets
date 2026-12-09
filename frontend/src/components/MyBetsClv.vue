<template>
  <details class="mb-6 rounded-lg border border-slate-200 bg-white" @toggle="onToggle">
    <summary class="flex cursor-pointer flex-wrap items-center justify-between gap-2 px-3 py-2 text-sm">
      <span class="font-medium text-slate-800">CLV · ¿le ganamos a la cuota de cierre?</span>
      <span v-if="data && data.n" class="text-xs text-slate-600">{{ pct(data.avgClv) }} de media · {{ data.n }} selecciones</span>
      <span v-else class="text-xs text-slate-600">tu cuota contra el cierre</span>
    </summary>
    <div class="space-y-2 border-t border-slate-100 px-3 py-2 text-xs text-slate-700">
      <p v-if="loading" class="text-slate-500">Calculando…</p>
      <p v-else-if="error" class="text-amber-800">No se pudo cargar: {{ error }}</p>
      <template v-else-if="data && data.n">
        <p>
          CLV = cuota que tomaste / cuota de cierre − 1, por selección. <b>Positivo</b> = mejor precio que el cierre,
          la señal de ventaja más temprana; <b>no es lo mismo que ganar</b>. Las combinadas solo entran cuando todas
          sus patas tienen cierre.
        </p>
        <div class="grid grid-cols-2 gap-2 sm:grid-cols-4">
          <div class="rounded bg-slate-50 p-2"><div class="text-slate-500">CLV medio</div><div class="text-base font-semibold" :class="tone(data.avgClv)">{{ pct(data.avgClv) }}</div></div>
          <div class="rounded bg-slate-50 p-2"><div class="text-slate-500">Mediana</div><div class="text-base font-semibold" :class="tone(data.medianClv)">{{ pct(data.medianClv) }}</div></div>
          <div class="rounded bg-slate-50 p-2"><div class="text-slate-500">Mejor que el cierre</div><div class="text-base font-semibold">{{ pct(data.positivePct) }}</div></div>
          <div class="rounded bg-slate-50 p-2"><div class="text-slate-500">Muestra</div><div class="text-base font-semibold">{{ data.n }} selecciones</div><div class="text-slate-500">{{ data.bets.length }} apuestas completas</div></div>
        </div>

        <div class="overflow-x-auto" tabindex="0">
          <table class="w-full min-w-[34rem] text-left">
            <thead class="text-slate-500">
              <tr><th class="py-1 pr-2 font-medium">Tipo de apuesta</th><th class="px-2 font-medium">n</th><th class="px-2 font-medium">CLV medio</th><th class="px-2 font-medium">Mediana</th><th class="px-2 font-medium">Mejor que el cierre</th><th class="px-2 font-medium">Cuota media tuya</th><th class="px-2 font-medium">Cuota media de cierre</th></tr>
            </thead>
            <tbody>
              <tr v-for="k in data.byKind" :key="k.kind" class="border-t border-slate-100">
                <td class="py-1 pr-2">{{ k.label }}</td>
                <td class="px-2 tabular-nums">{{ k.n }}</td>
                <td class="px-2 font-medium tabular-nums" :class="tone(k.avgClv)">{{ pct(k.avgClv) }}</td>
                <td class="px-2 tabular-nums" :class="tone(k.medianClv)">{{ pct(k.medianClv) }}</td>
                <td class="px-2 tabular-nums">{{ pct(k.positivePct) }}</td>
                <td class="px-2 tabular-nums">{{ k.avgOurOdds }}</td>
                <td class="px-2 tabular-nums">{{ k.avgClosingOdds }}</td>
              </tr>
            </tbody>
          </table>
        </div>

        <details class="border-t border-slate-100 pt-1" @click.stop>
          <summary class="cursor-pointer text-slate-700">Apuestas con cierre completo ({{ data.bets.length }})</summary>
          <div class="mt-1 overflow-x-auto" tabindex="0">
            <table class="w-full min-w-[30rem] text-left">
              <thead class="text-slate-500">
                <tr><th class="py-1 pr-2 font-medium">Fecha</th><th class="px-2 font-medium">Tipo</th><th class="px-2 font-medium">Estado</th><th class="px-2 font-medium">Tu cuota</th><th class="px-2 font-medium">Cierre</th><th class="px-2 font-medium">CLV</th></tr>
              </thead>
              <tbody>
                <tr v-for="b in data.bets.slice(0, 25)" :key="b.id" class="border-t border-slate-100">
                  <td class="py-1 pr-2 tabular-nums">{{ b.date }}</td>
                  <td class="px-2">{{ b.type }}</td>
                  <td class="px-2">{{ statusText(b.status) }}</td>
                  <td class="px-2 tabular-nums">{{ b.ourOdds }}</td>
                  <td class="px-2 tabular-nums">{{ b.closingOdds }}</td>
                  <td class="px-2 font-medium tabular-nums" :class="tone(b.clv)">{{ pct(b.clv) }}</td>
                </tr>
              </tbody>
            </table>
          </div>
        </details>
        <p class="rounded bg-amber-50 px-2 py-1 text-amber-900">{{ data.note }}</p>
      </template>
      <p v-else class="text-slate-600">
        Todavía no hay selecciones con cuota de cierre. El cierre se captura cerca del inicio; las apuestas manuales
        y los mercados sin cierre no se inventan.
      </p>
    </div>
  </details>
</template>

<script setup>
import { ref, watch } from 'vue'
import api from '../stores/api.js'

const props = defineProps({ sport: { type: String, default: '' } })
const data = ref(null)
const loading = ref(false)
const error = ref('')

const pct = (x) => (x == null ? '—' : `${x > 0 ? '+' : ''}${(x * 100).toFixed(1)}%`)
const tone = (x) => (x == null ? 'text-slate-500' : x > 0 ? 'text-emerald-700' : x < 0 ? 'text-red-700' : 'text-slate-700')
const statusText = (s) => ({ PENDING: 'pendiente', WON: 'ganada', LOST: 'perdida', VOID: 'anulada' }[s] || s)

async function load() {
  loading.value = true
  error.value = ''
  try {
    const params = props.sport ? { sport: props.sport } : {}
    data.value = (await api.get('/my-bets/clv', { params })).data
  } catch (err) {
    error.value = err.response?.data?.detail || err.message
  } finally {
    loading.value = false
  }
}

watch(() => props.sport, () => { data.value = null })

async function onToggle(e) {
  if (!e.target.open || data.value || loading.value) return
  await load()
}
</script>
