// "Qué se dio más en el partido" (tennis): the folded panel inside a finished prediction's
// "Justificación estadística" tab. Screenshot + overflow + page errors, desktop and mobile.
import { chromium } from 'playwright'

const base = process.env.AUDIT_BASE_URL || 'http://localhost:80'
const out = (n) => `audit/output/tennis-report-${n}.png`

async function predictionFor(matchId) {
  const r = await fetch(`${base}/api/v1/predictions/history?sport=tennis&matchId=${matchId}&limit=5`)
  const d = await r.json()
  return (d.predictions || [])[0] || null
}

async function oneFinished() {
  const latest = await (await fetch(`${base}/api/v1/matches/latest`)).json()
  return (latest.tennis || []).find((m) => m.status === 'FINISHED' && m.matchId) || null
}

// Prefer the match used to verify the feature (it has double faults stored); else the latest finished.
let match = { matchId: 'TENNIS-12169691' }
let pred = await predictionFor(match.matchId)
if (!pred) {
  match = await oneFinished()
  pred = match ? await predictionFor(match.matchId) : null
}

const browser = await chromium.launch()
if (!pred || !match) {
  console.log('sin partido terminado con predicción')
  await browser.close()
  process.exit(0)
}
const url = `${base}/predictions/${pred.predictionId}?matchId=${match.matchId}&date=${(pred.eventDate || '').slice(0, 10)}`

for (const [name, width] of [['desktop', 1400], ['mobile', 390]]) {
  const page = await browser.newPage({ viewport: { width, height: 1000 } })
  const errors = []
  page.on('pageerror', (e) => errors.push(e.message))
  await page.goto(url, { waitUntil: 'networkidle' })
  await page.getByRole('button', { name: 'Justificación estadística' }).click()
  await page.waitForTimeout(800)
  const panel = page.locator('details:has(summary:has-text("Qué se dio más en el partido"))').first()
  let shown = false
  if (await panel.count()) {
    await panel.locator('summary').click()
    shown = await page.waitForSelector('text=La que más se repitió', { timeout: 20000 }).then(() => true).catch(() => false)
    await panel.screenshot({ path: out(name) })
  }
  const overflow = await page.evaluate(() => document.documentElement.scrollWidth - window.innerWidth)
  console.log(name, '| partido:', match.matchId, '| panel:', await panel.count(), '| datos:', shown,
    '| desborde:', overflow, '| errores:', errors.join(' / ') || 0)
  await page.close()
}
await browser.close()
