// Gera os ícones em PNG a partir de public/favicon.svg, a marca do Jarvis: uma esfera de luz com
// um "J" fluido. Usa o Chromium do Playwright (já instalado para o smoke test).
// Rode quando a marca mudar:  node tools/icons/render-icons.mjs   (na pasta web/)
// Os arquivos gerados vão para web/public e são commitados; o build não roda este script.
import { readFileSync } from 'node:fs'
import path from 'node:path'
import { chromium } from '@playwright/test'

const out = path.resolve(import.meta.dirname, '../../public')
const orb = `data:image/svg+xml;base64,${readFileSync(path.join(out, 'favicon.svg')).toString('base64')}`

/** size: lado em px. orb: diâmetro da esfera em fração do lado. background: null = transparente. */
const ICONS = [
  { file: 'pwa-192.png', size: 192, orb: 1, background: null },
  { file: 'pwa-512.png', size: 512, orb: 1, background: null },
  // "maskable": o Android recorta no formato que quiser; a esfera fica na zona segura.
  { file: 'maskable-512.png', size: 512, orb: 0.72, background: '#0a0b1c' },
  // O iOS arredonda os cantos sozinho: o ícone precisa ser um quadrado cheio.
  { file: 'apple-touch-icon.png', size: 180, orb: 0.84, background: '#0a0b1c' },
]

const browser = await chromium.launch()
try {
  const tab = await browser.newPage({ deviceScaleFactor: 1 })
  for (const icon of ICONS) {
    const side = icon.size * icon.orb
    await tab.setViewportSize({ width: icon.size, height: icon.size })
    await tab.setContent(`<body style="margin:0;height:100vh;display:grid;place-items:center;background:${icon.background ?? 'transparent'}">
      <img src="${orb}" width="${side}" height="${side}"></body>`)
    await tab.screenshot({ path: path.join(out, icon.file), omitBackground: true })
    console.log(`gerado public/${icon.file}`)
  }
} finally {
  await browser.close()
}
