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
