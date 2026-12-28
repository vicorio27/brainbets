// README screenshots: real pages of the running app -> docs/screenshots/.
// Usage: AUDIT_BASE_URL=http://localhost:80 node audit/shot-readme.mjs
// Pages are chosen to have real data (football today window, a finished
// Finals tennis prediction, bankroll, own bets, analytics).
import { chromium } from 'playwright'
import { mkdir } from 'node:fs/promises'
import { fileURLToPath } from 'node:url'
import { dirname, join } from 'node:path'

const BASE = process.env.AUDIT_BASE_URL || 'http://localhost:80'
const OUT = join(dirname(fileURLToPath(import.meta.url)), '..', '..', 'docs', 'screenshots')

const SHOTS = [
  { file: 'futbol.png', path: '/futbol' },
  { file: 'futbol-detalle.png', path: '/futbol/FOOTBALL-AF-1570494?date=2026-12-21' },
  { file: 'prediccion-detalle.png', path: '/predictions/PRED-20261117-11186' },
  { file: 'caja.png', path: '/caja' },
  { file: 'mis-apuestas.png', path: '/mis-apuestas?sport=tennis' },
  { file: 'analytics.png', path: '/analytics' },
  {
    file: 'dashboard-fiabilidad.png',
    path: '/',
    action: async (page) => {
      await page.getByRole('button', { name: 'Fiabilidad', exact: true }).click()
      await page.waitForTimeout(800)
    },
  },
]

await mkdir(OUT, { recursive: true })
const browser = await chromium.launch()
for (const shot of SHOTS) {
  const page = await browser.newPage({ viewport: { width: 1440, height: 900 } })
  const errors = []
  page.on('pageerror', (e) => errors.push(e.message))
  await page.goto(BASE + shot.path, { waitUntil: 'networkidle' })
  await page.locator('text=Cargando datos').waitFor({ state: 'hidden', timeout: 15000 }).catch(() => {})
  await page.waitForTimeout(600)
  if (shot.action) {
    await shot.action(page)
    await page.locator('text=Cargando datos').waitFor({ state: 'hidden', timeout: 15000 }).catch(() => {})
  }
  await page.screenshot({ path: join(OUT, shot.file) })
  console.log(shot.file, '| errores:', errors.join(' / ') || 0)
  await page.close()
}
await browser.close()
