import { expect, test, type Page } from '@playwright/test'

// Senha definida em e2e/serve.sh (banco temporário, só para este teste).
const PASSWORD = 'senha-do-teste-e2e'

async function login(page: Page) {
  await page.goto('/')
  await expect(page).toHaveURL(/\/login$/)
  await page.getByLabel('Senha').fill(PASSWORD)
  await page.getByRole('button', { name: 'Entrar' }).click()
  await expect(page.getByLabel('Falar com o Jarvis')).toBeVisible()
}

/** A navegação de baixo (celular); a lateral está escondida nesta largura. */
async function open(page: Page, name: string) {
  await page.getByRole('navigation', { name: 'Principal' }).getByRole('link', { name }).click()
  await expect(page.getByRole('heading', { name, level: 1 })).toBeVisible()
}

test('login → adicionar → concluir → recarregar → continua lá', async ({ page }) => {
  const title = `Comprar pão ${Date.now()}`

  await login(page)
  await open(page, 'Tarefas')

  // Adicionar
  await page.getByLabel('Nova tarefa').fill(title)
  await page.keyboard.press('Enter')
  const pending = page.getByRole('checkbox', { name: `Concluir “${title}”` })
  await expect(pending).toBeVisible()
  await expect(pending).toBeEnabled() // o servidor já respondeu (sem id temporário)

  // Concluir: sai da lista de pendentes e aparece o "Desfazer"
  await pending.click()
  await expect(page.getByRole('button', { name: 'Desfazer' })).toBeVisible()
  await expect(pending).toBeHidden()

  // Recarregar: a sessão continua e a tarefa está em "Concluídas"
  await page.waitForLoadState('networkidle')
  await page.reload()
  await expect(page.getByRole('heading', { name: 'Tarefas' })).toBeVisible()
  await page.getByRole('button', { name: /Concluídas/ }).click()
  await expect(page.getByRole('checkbox', { name: `Reabrir “${title}”` })).toBeChecked()
})

test('conversa: registra um gasto direto e só apaga com o ok', async ({ page }) => {
  await login(page)

  // Fala com o Jarvis pela tela Hoje; a resposta chega na Conversa.
  await page.getByLabel('Falar com o Jarvis').fill('gastei 32,50 no almoço')
  await page.keyboard.press('Enter')
  await expect(page).toHaveURL(/\/conversa$/)
  await expect(page.getByRole('list', { name: 'O que foi feito' })).toContainText('R$ 32,50')

  await open(page, 'Finanças')
  await expect(page.getByRole('button', { name: /almoço/ })).toContainText('R$ 32,50')

  // Apagar vira um cartão: enquanto não aprovar, o gasto continua lá.
  await open(page, 'Conversa')
  await page.getByLabel('Falar com o Jarvis').fill('apaga o almoço')
  await page.keyboard.press('Enter')
  const card = page.getByRole('region', { name: /Apaga um lançamento/ })
  await expect(card).toContainText('almoço')
  await open(page, 'Finanças')
  await expect(page.getByRole('button', { name: /almoço/ })).toBeVisible()

  await open(page, 'Conversa')
  await card.getByRole('button', { name: 'Apagar' }).click()
  await expect(card).toContainText('Aprovado')
  await open(page, 'Finanças')
  await expect(page.getByText('Nada lançado neste mês.')).toBeVisible()
})

test('finanças: lança e corrige pela tela', async ({ page }, info) => {
  const name = `Mercado do mês ${info.repeatEachIndex}`
  await login(page)
  await open(page, 'Finanças')
  await page.getByRole('button', { name: 'Lançar' }).click()
  await page.getByLabel('Valor (R$)').fill('1.234,56')
  await page.getByLabel('Descrição').fill(name)
  await page.getByLabel('Categoria').fill('mercado')
  await page.getByRole('button', { name: 'Salvar' }).click()
  await expect(page.getByRole('dialog')).toBeHidden()
  const row = page.getByRole('button', { name: new RegExp(name) })
  await expect(row).toContainText('R$ 1.234,56')

  await row.click()
  await expect(page.getByLabel('Valor (R$)')).toHaveValue('1234,56')
  await page.getByLabel('Valor (R$)').fill('99,9')
  await page.getByRole('button', { name: 'Salvar' }).click()
  await expect(row).toContainText('R$ 99,90')
})

test('avisos: hora na tarefa e resumo do dia', async ({ page }, info) => {
  const title = `Ligar pro banco ${info.repeatEachIndex}`
  await login(page)
  await open(page, 'Tarefas')
  await page.getByLabel('Nova tarefa').fill(title)
  await page.keyboard.press('Enter')
  await expect(page.getByRole('checkbox', { name: `Concluir “${title}”` })).toBeEnabled()

  // Sem dia não há hora.
  await page.getByRole('button', { name: new RegExp(title) }).click()
  await expect(page.getByLabel('Hora do aviso')).toBeDisabled()
  await page.getByRole('button', { name: 'Amanhã', exact: true }).click()
  await page.getByLabel('Hora do aviso').fill('15:00')
  await page.getByRole('button', { name: 'Salvar' }).click()
  await expect(page.getByRole('button', { name: new RegExp(title) })).toContainText('amanhã 15:00')

  await page.getByRole('navigation', { name: 'Principal' }).getByRole('link', { name: 'Hoje' }).click()
  await page.getByRole('button', { name: 'Avisos' }).click()
  const sheet = page.getByRole('dialog', { name: 'Avisos' })
  await expect(sheet.getByLabel('Resumo do dia')).toHaveValue(/^\d{2}:\d{2}$/)
  await sheet.getByLabel('Resumo do dia').fill('07:15')
  await sheet.getByRole('button', { name: 'Salvar' }).click()
  await expect(page.getByText('Resumo do dia às 07:15.')).toBeVisible()
  await sheet.getByRole('button', { name: 'Desligar' }).click()
  await expect(sheet.getByLabel('Resumo do dia (desligado)')).toBeVisible()
})

test('voz: ouve, manda para o Jarvis e mostra a resposta', async ({ page }) => {
  // O Whisper não roda no teste: a transcrição é combinada. O microfone é o de mentira do Chrome.
  await page.route('**/api/voice/prepare', (route) => route.fulfill({ json: { ok: true, message: '', data: null } }))
  await page.route('**/api/voice/transcribe', async (route) => {
    const audio = route.request().postDataBuffer()
    expect(audio?.subarray(0, 4).toString()).toBe('RIFF')
    await route.fulfill({ json: { ok: true, message: '', data: { text: 'gastei 32,50 no almoço' } } })
  })
  await page.route('**/api/assistant', async (route) => {
    if (route.request().method() !== 'GET') return route.continue()
    const response = await route.fetch()
    const body = await response.json()
    body.data.voice = true
    return route.fulfill({ response, json: body })
  })
  await login(page)
  await page.getByRole('button', { name: 'Falar em voz alta' }).click()
  await expect(page.getByText('Ouvindo…')).toBeVisible()
  await page.waitForTimeout(400)
  await page.getByRole('button', { name: 'Terminar de falar' }).click()
  await expect(page).toHaveURL(/\/conversa$/)
  await expect(page.getByText('gastei 32,50 no almoço').last()).toBeVisible()
  await expect(page.getByRole('list', { name: 'O que foi feito' }).last()).toContainText('R$ 32,50')
  await page.unrouteAll({ behavior: 'ignoreErrors' }) // a tela ainda pode estar buscando dados
})

test('rotina: cria hábito, monta o modo, registra e troca de modo', async ({ page }) => {
  await login(page)
  await open(page, 'Rotina')
  await page.getByRole('link', { name: 'Ajustes', exact: true }).click()
  await page.getByLabel('Norte').fill('Trabalhar com liberdade')
  await page.getByRole('button', { name: 'Salvar' }).click()
  await expect(page.getByText('Norte salvo.')).toBeVisible()

  await page.getByRole('button', { name: 'Novo hábito' }).click()
  await page.getByLabel('Nome').fill('Estudo')
  await page.getByLabel('Medida').selectOption('minutes')
  await page.getByLabel('Os minutos somam no Norte').click()
  await page.getByRole('button', { name: 'Salvar' }).click()
  await expect(page.getByRole('dialog')).toBeHidden()
  await expect(page.getByRole('button', { name: /^Estudo/ })).toContainText('soma no Norte')

  // Os dois modos que podem valer hoje (dia útil ou fim de semana) ganham o hábito.
  for (const mode of ['Normal', 'Fim de semana']) {
    await page.getByRole('listitem').getByRole('button', { name: new RegExp(`^${mode}`) }).first().click()
    await page.getByLabel('Adicionar hábito').selectOption({ label: 'Estudo' })
    await page.getByLabel('Meta (min)').fill('60')
    await page.getByLabel('Mínimo (min)').fill('20')
    await page.getByRole('button', { name: 'Salvar' }).click()
    await expect(page.getByRole('dialog')).toBeHidden()
  }

  await page.getByRole('navigation', { name: 'Principal' }).getByRole('link', { name: 'Hoje' }).click()
  const habit = page.getByRole('button', { name: 'Registrar “Estudo”', exact: true })
  const row = page.getByRole('list', { name: 'Hábitos' }).getByRole('listitem')
  await page.getByRole('button', { name: /só o mínimo de “Estudo”/ }).click()
  await expect(habit).toHaveAttribute('aria-pressed', 'true')
  await expect(row).toContainText('mínimo mantido')
  await expect(page.getByRole('region', { name: 'Norte' })).toContainText('20 min')

  // Desfazer devolve a quantidade que estava lá.
  await habit.click()
  await expect(habit).toHaveAttribute('aria-pressed', 'false')
  await page.getByRole('button', { name: 'Desfazer' }).click()
  await expect(row).toContainText('20 min de 1h')

  // A quantidade exata, tocando no nome.
  await page.getByRole('button', { name: /^Estudo/ }).click()
  await page.getByLabel('Minutos').fill('75')
  await page.getByRole('button', { name: 'Salvar' }).click()
  await expect(row).toContainText('1h15')

  await page.getByRole('button', { name: 'Viagem', exact: true }).click()
  await expect(page.getByText('Escolhido por você')).toBeVisible()
  await expect(row).toContainText('1h15') // o que foi feito continua contando
  await page.getByRole('button', { name: 'voltar ao automático' }).click()
  await expect(page.getByText('Escolhido por você')).toBeHidden()
})
