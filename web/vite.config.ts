import path from 'node:path'
import tailwindcss from '@tailwindcss/vite'
import react from '@vitejs/plugin-react'
import { defineConfig } from 'vite'
import { VitePWA } from 'vite-plugin-pwa'

// Fundo do tema claro (src/index.css) em hex: o manifesto não aceita oklch em todo lugar.
// Valor impresso por tools/icons/render-icons.mjs. O index.html tem a versão escura.
const BACKGROUND_LIGHT = '#fbfaf8'

// https://vite.dev/config/
export default defineConfig({
  plugins: [
    react(),
    tailwindcss(),
    VitePWA({
      // O service worker novo assume sozinho quando sai uma versão nova do app.
      registerType: 'autoUpdate',
      injectRegister: 'script-defer',
      includeAssets: ['favicon.svg', 'apple-touch-icon.png'],
      manifest: {
        name: 'Jarvis',
        short_name: 'Jarvis',
        description: 'Tarefas e finanças do dia a dia.',
        lang: 'pt-BR',
        start_url: '/',
        scope: '/',
        display: 'standalone',
        orientation: 'portrait',
        theme_color: BACKGROUND_LIGHT,
        background_color: BACKGROUND_LIGHT,
        icons: [
          { src: 'pwa-192.png', sizes: '192x192', type: 'image/png', purpose: 'any' },
          { src: 'pwa-512.png', sizes: '512x512', type: 'image/png', purpose: 'any' },
          { src: 'maskable-512.png', sizes: '512x512', type: 'image/png', purpose: 'maskable' },
        ],
      },
      workbox: {
        // Só o "app shell" (HTML, JS, CSS, fontes, ícones) fica em cache.
        globPatterns: ['**/*.{js,css,html,svg,png,woff2}'],
        // Navegação offline cai no index.html, mas nunca para a API nem para o Swagger.
        navigateFallback: 'index.html',
        navigateFallbackDenylist: [/^\/api\//, /^\/docs/, /^\/redoc/, /^\/openapi\.json/],
        // Sem runtimeCaching: chamadas à API sempre vão para a rede.
        cleanupOutdatedCaches: true,
      },
      // Em `make dev` o service worker fica desligado, para não atrapalhar o reload.
      devOptions: { enabled: false },
    }),
  ],
  resolve: {
    alias: { '@': path.resolve(import.meta.dirname, './src') },
  },
  server: {
    port: 5173,
    strictPort: true,
    // Em desenvolvimento, /api vai para a API Python na porta 8000.
    proxy: { '/api': 'http://127.0.0.1:8000' },
  },
})
