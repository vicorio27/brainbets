// "Métricas por equipo" (goal segments and per-match stats): the league panel on /futbol and the
// per-match panel on a finished match detail. Screenshots + console errors + horizontal overflow.
import { chromium } from 'playwright'

const base = process.env.AUDIT_BASE_URL || 'http://localhost:80'
const out = (n) => `audit/output/team-metrics-${n}.png`
const day = (offset) => new Date(Date.now() + offset * 86400000).toLocaleDateString('en-CA', { timeZone: 'America/Bogota' })

const res = await fetch(`${base}/api/v1/matches/by-date?from=${day(-1)}&to=${day(3)}`)
const football = (await res.json()).football || []
const finished = football.find((m) => m.status === 'FINISHED')

const browser = await chromium.launch()
for (const [name, width] of [['desktop', 1280], ['mobile', 390]]) {
  const page = await browser.newPage({ viewport: { width, height: 1000 } })
  const errors = []
  page.on('pageerror', (e) => errors.push(e.message))

  await page.goto(base + '/futbol', { waitUntil: 'networkidle' })
  const leaguePanel = page.locator('summary:has-text("Métricas por equipo · tramos de gol")').first()
  let rows = 0
  if (await leaguePanel.count()) {
    await leaguePanel.click()
    await page.waitForSelector('text=Equipos que cubren los 7 tramos', { timeout: 15000 }).catch(() => {})
    rows = await page.locator('table tbody tr').count()
  }
  const overflow = await page.evaluate(() => document.documentElement.scrollWidth - window.innerWidth)
  await page.screenshot({ path: out(`league-${name}`), fullPage: true })

  // A finished match: the "what the match gave" report and both teams' profiles.
  let matchText = 'sin partido terminado'
  let report = false
  if (finished) {
    await page.goto(`${base}/futbol/${finished.matchId}?date=${finished.eventDate}`, { waitUntil: 'networkidle' })
    const panel = page.locator('summary:has-text("Métricas por equipo")').first()
    if (await panel.count()) {
      await panel.click()
      await page.waitForSelector('text=Información descriptiva', { timeout: 15000 }).catch(() => {})
      report = (await page.locator('text=Qué se dio más en este partido').count()) > 0
      matchText = (await page.locator('h1').first().innerText()).replace(/\s+/g, ' ').trim()
    }
    await page.screenshot({ path: out(`match-${name}`), fullPage: true })
  }

  console.log(name, '| filas liga:', rows, '| partido:', matchText, '| reporte:', report,
    '| desborde:', overflow, '| errores:', errors.join(' / ') || 0)
  await page.close()
}
await browser.close()
