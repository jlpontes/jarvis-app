import { defineConfig, devices } from '@playwright/test'

const port = Number(process.env.E2E_PORT ?? 8765)
const baseURL = `http://localhost:${port}`

// Quase tudo no tamanho de um celular (375 px); a lateral e o painel, em tela larga. Contra o app em modo produção numa porta só.
export default defineConfig({
  testDir: './e2e',
  testMatch: '*.e2e.ts', // não usa *.spec/*.test para o Vitest não pegar estes arquivos
  fullyParallel: false,
  workers: 1, // os dois arquivos usam o mesmo banco; o celular vem antes, porque a IA de mentira apaga o lançamento nº 1
  forbidOnly: !!process.env.CI,
  retries: process.env.CI ? 1 : 0,
  reporter: process.env.CI ? 'github' : 'list',
  use: {
    baseURL,
    locale: 'pt-BR',
    timezoneId: 'America/Sao_Paulo',
    trace: 'retain-on-failure',
    permissions: ['microphone'],
    launchOptions: { args: ['--use-fake-device-for-media-stream', '--use-fake-ui-for-media-stream'] },
  },
  projects: [
    {
      name: 'celular',
      testMatch: 'smoke.e2e.ts',
      use: { ...devices['Desktop Chrome'], viewport: { width: 375, height: 812 }, isMobile: false },
    },
    {
      name: 'computador',
      testMatch: 'desktop.e2e.ts',
      use: { ...devices['Desktop Chrome'], viewport: { width: 1280, height: 800 } },
    },
  ],
  webServer: {
    command: './e2e/serve.sh',
    url: `${baseURL}/api/health`,
    env: { E2E_PORT: String(port) },
    reuseExistingServer: false,
    gracefulShutdown: { signal: 'SIGTERM', timeout: 3000 }, // deixa o serve.sh limpar a pasta temporária
    timeout: 120_000,
  },
})
