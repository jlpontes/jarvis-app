// Gera os ícones do PWA (PNG) e o favicon.svg a partir da marca do Jarvis: um "J" sobre o acento.
// Usa o Chromium do Playwright (já instalado para o smoke test) e a fonte Geist do app.
// Rode quando a marca mudar:  node tools/icons/render-icons.mjs   (na pasta web/)
// Os arquivos gerados vão para web/public e são commitados; o build não roda este script.
import { readFileSync, writeFileSync } from 'node:fs'
import path from 'node:path'
import { chromium } from '@playwright/test'

const web = path.resolve(import.meta.dirname, '../..')
const out = path.join(web, 'public')

// As mesmas cores de src/index.css (--primary e --primary-foreground no tema claro).
const PRIMARY = 'oklch(0.52 0.10 195)'
const ON_PRIMARY = 'oklch(0.99 0 0)'

const font = readFileSync(
  path.join(web, 'node_modules/@fontsource-variable/geist/files/geist-latin-wght-normal.woff2'),
).toString('base64')

/**
 * size: lado em px. inset: margem transparente em volta do quadrado (0 = sangra até a borda).
 * radius: arredondamento do quadrado em fração do lado. glyph: tamanho do "J" em fração do lado.
 */
const ICONS = [
  { file: 'pwa-192.png', size: 192, inset: 0, radius: 0.22, glyph: 0.62 },
  { file: 'pwa-512.png', size: 512, inset: 0, radius: 0.22, glyph: 0.62 },
  // "maskable": o Android recorta no formato que quiser; o "J" fica na zona segura (80% central).
  { file: 'maskable-512.png', size: 512, inset: 0, radius: 0, glyph: 0.46 },
  // O iOS arredonda os cantos sozinho: o ícone precisa ser um quadrado cheio.
  { file: 'apple-touch-icon.png', size: 180, inset: 0, radius: 0, glyph: 0.6 },
]

function page({ size, inset, radius, glyph }) {
  const box = size - inset * 2
  return `<!doctype html><html><head><style>
    @font-face { font-family: Geist; src: url(data:font/woff2;base64,${font}) format('woff2'); font-weight: 100 900; }
    html, body { margin: 0; background: transparent; }
    .icon { width: ${box}px; height: ${box}px; margin: ${inset}px; border-radius: ${radius * box}px;
      background: ${PRIMARY}; color: ${ON_PRIMARY}; display: grid; place-items: center;
      font: 600 ${glyph * box}px/1 Geist; letter-spacing: -0.02em; }
    /* O "J" desce abaixo da linha de base: um leve ajuste vertical centra a forma visível. */
    .icon span { transform: translateY(-4%); }
  </style></head><body><div class="icon"><span>J</span></div></body></html>`
}

const browser = await chromium.launch()
try {
  const ctx = await browser.newContext({ deviceScaleFactor: 1 })
  const tab = await ctx.newPage()
  for (const icon of ICONS) {
    await tab.setViewportSize({ width: icon.size, height: icon.size })
    await tab.setContent(page(icon))
    await tab.evaluate(() => document.fonts.ready)
    await tab.screenshot({ path: path.join(out, icon.file), omitBackground: true })
    console.log(`gerado public/${icon.file}`)
  }

  // Cores em hex para o manifesto e o <meta name="theme-color"> (nem todo navegador entende oklch).
  const hex = await tab.evaluate(() => {
    const canvas = document.createElement('canvas')
    canvas.width = canvas.height = 1
    const c = canvas.getContext('2d', { willReadFrequently: true })
    const toHex = (color) => {
      c.clearRect(0, 0, 1, 1)
      c.fillStyle = color
      c.fillRect(0, 0, 1, 1)
      return '#' + [...c.getImageData(0, 0, 1, 1).data.slice(0, 3)].map((v) => v.toString(16).padStart(2, '0')).join('')
    }
    return {
      primary: toHex('oklch(0.52 0.10 195)'),
      backgroundLight: toHex('oklch(0.985 0.003 75)'),
      backgroundDark: toHex('oklch(0.17 0.006 60)'),
    }
  })
  console.log('cores:', JSON.stringify(hex))

  // favicon.svg: vetorial, com o "J" em texto (o navegador usa a fonte do sistema se não tiver Geist).
  const favicon = `<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 64 64">
  <rect width="64" height="64" rx="14" fill="${hex.primary}"/>
  <text x="32" y="45" text-anchor="middle" font-family="Geist, ui-sans-serif, system-ui, -apple-system, sans-serif" font-size="40" font-weight="600" fill="#fcfcfc">J</text>
</svg>
`
  writeFileSync(path.join(out, 'favicon.svg'), favicon)
  console.log('gerado public/favicon.svg')
} finally {
  await browser.close()
}
