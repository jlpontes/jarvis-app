import { expect, test, type Page } from '@playwright/test'

// O que só existe em tela larga: a lateral e a conversa ao lado da tela. O resto está em smoke.e2e.ts.
const PASSWORD = 'senha-do-teste-e2e'

async function login(page: Page) {
  await page.goto('/')
  await page.getByLabel('Senha').fill(PASSWORD)
  await page.getByRole('button', { name: 'Entrar' }).click()
  await expect(page.getByLabel('Falar com o Jarvis')).toBeVisible()
}

const side = (page: Page) => page.getByRole('navigation', { name: 'Principal' })
const panel = (page: Page) => page.getByRole('complementary', { name: 'Jarvis' })

test('a conversa fica ao lado enquanto a pessoa muda de tela', async ({ page }) => {
  await login(page)
  await side(page).getByRole('link', { name: 'Dinheiro' }).click()
  await expect(page.getByRole('heading', { name: 'Dinheiro', level: 1 })).toBeVisible()

  // A barra (/) chama o Jarvis de qualquer tela, já com o cursor na caixa.
  await page.keyboard.press('/')
  const box = panel(page).getByLabel('Falar com o Jarvis')
  await expect(box).toBeFocused()
  await page.waitForLoadState('networkidle')
  const answers = panel(page).getByRole('list', { name: 'O que foi feito' })
  const before = await answers.count() // os outros testes já conversaram neste banco
  await box.fill('gastei 32,50 no almoço')
  await page.keyboard.press('Enter')
  await expect(answers).toHaveCount(before + 1) // a resposta nova, e não a de antes
  await expect(answers.last()).toContainText('R$ 32,50')
  await expect(page.getByRole('button', { name: /almoço/ }).first()).toBeVisible() // a tela ao lado já mostra

  const done = answers.last()
  await done.getByRole('button', { name: /^Desfazer/ }).click() // o banco é o mesmo dos outros testes
  await expect(done).toContainText('Desfeito.')

  // O rascunho e a conversa seguem junto, e existe uma caixa só.
  await box.fill('uma ideia pela metade')
  await side(page).getByRole('link', { name: 'Meu dia' }).click()
  await expect(page.getByRole('button', { name: 'A conversa está aberta.' })).toBeVisible()
  await expect(page.getByLabel('Falar com o Jarvis')).toHaveCount(1)
  await expect(box).toHaveValue('uma ideia pela metade')
  await box.press('Escape') // não apaga o que a pessoa escreveu
  await page.getByRole('button', { name: 'Fechar o Jarvis' }).click()
  await expect(panel(page)).toBeHidden()
  await expect(page.getByLabel('Falar com o Jarvis')).toHaveValue('uma ideia pela metade')
})

test('um arquivo mandado pela conversa abre mesmo na tela que já está aberta', async ({ page }) => {
  await login(page)
  await side(page).getByRole('link', { name: 'Dinheiro' }).click()
  await page.getByRole('button', { name: 'Jarvis', exact: true }).click()
  const pixel = 'iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mP8z8BQDwAEhQGAhKmMIQAAAABJRU5ErkJggg=='
  await page.getByLabel('Arquivo para o Jarvis').setInputFiles({ name: 'pix.png', mimeType: 'image/png', buffer: Buffer.from(pixel, 'base64') })
  await expect(page.getByRole('dialog', { name: 'Novo lançamento' }).getByRole('img', { name: 'Comprovante enviado' })).toBeVisible()
})

test('“Mais” abre na lateral, marca a tela aberta e o tema fica guardado', async ({ page }) => {
  await login(page)
  await expect(side(page).getByRole('link', { name: 'Memória' })).toBeHidden()
  await side(page).getByRole('button', { name: 'Mais' }).click()
  await side(page).getByRole('link', { name: 'Memória' }).click()
  await expect(page.getByRole('heading', { name: 'Memória', level: 1 })).toBeVisible()
  await expect(side(page).getByRole('link', { name: 'Memória' })).toHaveAttribute('aria-current', 'page')

  await page.getByRole('button', { name: 'Escuro' }).click()
  const background = () => page.evaluate<string>('getComputedStyle(document.body).backgroundColor')
  const dark = await background()
  await page.reload()
  await expect(page.getByRole('button', { name: 'Escuro' })).toHaveAttribute('aria-pressed', 'true')
  expect(await background()).toBe(dark)
  await page.getByRole('button', { name: 'Claro' }).click()
  expect(await background()).not.toBe(dark)
})

test('⌘J fala de qualquer tela, Esc só cancela a gravação e um erro devolve o texto', async ({ page }) => {
  await page.route('**/api/voice/prepare', (route) => route.fulfill({ json: { ok: true, message: '', data: null } }))
  await page.route('**/api/assistant', async (route) => {
    if (route.request().method() !== 'GET') return route.fulfill({ status: 503, body: '' })
    const response = await route.fetch()
    const body = await response.json()
    body.data.voice = true
    return route.fulfill({ response, json: body })
  })
  await login(page)
  await side(page).getByRole('link', { name: 'Dinheiro' }).click()
  await expect(page.getByRole('heading', { name: 'Dinheiro', level: 1 })).toBeVisible()
  await page.keyboard.press('ControlOrMeta+j')
  await expect(page.getByText('Ouvindo…')).toBeVisible()
  await page.keyboard.press('Escape')
  await expect(page.getByText('Ouvindo…')).toBeHidden()
  await expect(panel(page)).toBeVisible()

  const box = page.getByLabel('Falar com o Jarvis')
  await box.fill('isto não pode sumir')
  await page.keyboard.press('Enter')
  await expect(page.getByText(/^Não consegui falar com o Jarvis/)).toBeVisible()
  await expect(box).toHaveValue('isto não pode sumir')

  // Pela primeira tela a caixa muda de lugar no meio do pedido; o texto volta do mesmo jeito.
  await page.getByRole('button', { name: 'Fechar o Jarvis' }).click()
  await side(page).getByRole('link', { name: 'Meu dia' }).click()
  await box.fill('nem isto')
  await page.keyboard.press('Enter')
  await expect(panel(page)).toBeVisible()
  await expect(box).toHaveValue('nem isto')
  await page.unrouteAll({ behavior: 'ignoreErrors' })
})

test('Meu dia do jeito da pessoa: põe, muda a ordem e continua igual em outro aparelho', async ({ page, browser, baseURL }) => {
  await login(page)
  const post = (path: string, data: object) => page.request.post(`/api/${path}`, { data })
  await post('tela/guardar', { blocks: [] })
  // O bloco mostra as cinco maiores categorias, e os outros testes gastam neste mesmo banco.
  await post('financas/add', { description: 'Sabão', amount: 4321, category: 'limpeza de teste' })
  await page.reload()
  await page.getByRole('button', { name: 'Personalizar' }).click()
  await page.getByRole('button', { name: 'Pôr Seis meses' }).click()
  await page.getByRole('button', { name: 'Pôr Onde o dinheiro foi' }).click()
  await expect(page.getByRole('list', { name: 'Na tela' }).getByRole('listitem')).toHaveText(['Seis meses', 'Onde o dinheiro foi'])
  const saved = page.waitForResponse('**/api/tela/guardar')
  await page.getByRole('button', { name: 'Subir Onde o dinheiro foi' }).click()
  await saved
  await expect(page.getByRole('list', { name: 'Na tela' }).getByRole('listitem')).toHaveText(['Onde o dinheiro foi', 'Seis meses'])
  await page.keyboard.press('Escape')
  await expect(page.getByRole('main').getByText('Limpeza de teste')).toBeVisible()

  const other = await browser.newPage({ baseURL })
  await login(other)
  const titles = other.getByRole('main').getByRole('link', { name: /^(Seis meses|Onde o dinheiro foi)$/ })
  await expect(titles).toHaveText(['Onde o dinheiro foi', 'Seis meses'])
  await other.close()
  await post('tela/guardar', { blocks: [] })
})

test('gráfico: tocar num mês mostra os valores, e a categoria leva aos gastos dela', async ({ page }) => {
  await login(page)
  await page.request.post('/api/financas/add', { data: { description: 'Pilha', amount: 9, category: 'miudezas' } })
  await side(page).getByRole('link', { name: 'Dinheiro' }).click()
  const chart = page.getByRole('figure')
  const first = chart.getByRole('button', { name: /entrou/ }).first()
  await expect(first).toHaveAttribute('aria-pressed', 'false')
  await expect(chart.getByRole('button', { name: 'Abrir o mês' })).toBeHidden() // já é o mês da tela
  await first.click()
  await expect(first).toHaveAttribute('aria-pressed', 'true')
  await expect(chart).toContainText('saiu R$')
  await expect(chart.getByRole('button', { name: 'Abrir o mês' })).toBeVisible()

  await page.getByRole('button', { name: 'Limite de miudezas' }).click()
  await page.getByRole('link', { name: /^Ver os gastos de miudezas/ }).click()
  await expect(page.getByRole('heading', { name: 'Procurar gastos', level: 1 })).toBeVisible()
  await expect(page.getByLabel('Lugar ou categoria')).toHaveValue('miudezas')
})
