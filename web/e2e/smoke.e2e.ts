import { readFile, utimes, writeFile } from 'node:fs/promises'
import { tmpdir } from 'node:os'
import { join } from 'node:path'
import { expect, test, type Page } from '@playwright/test'

// Senha definida em e2e/serve.sh (banco temporário, só para este teste).
const PASSWORD = 'senha-do-teste-e2e'

/** O dia no fuso do servidor e do navegador do teste. A máquina do CI vive em UTC. */
function saoPauloDate(daysAgo = 0): string {
  return new Date(Date.now() - daysAgo * 86_400_000).toLocaleDateString('en-CA', { timeZone: 'America/Sao_Paulo' })
}

async function login(page: Page) {
  await page.goto('/')
  await expect(page).toHaveURL(/\/login$/)
  await page.getByLabel('Senha').fill(PASSWORD)
  await page.getByRole('button', { name: 'Entrar' }).click()
  await expect(page.getByLabel('Falar com o Jarvis')).toBeVisible()
}

/** A folha do assistente, que abre por cima de qualquer tela. */
const jarvis = (page: Page) => page.getByRole('dialog', { name: 'Jarvis' })

/** O caminho que a pessoa faz no celular: três lugares embaixo, e o resto em “Mais”. */
async function open(page: Page, name: string) {
  const bar = page.getByRole('navigation', { name: 'Principal' })
  if (name === 'Conversa') {
    await bar.getByRole('button', { name: /^Jarvis/ }).click()
    await expect(jarvis(page)).toBeVisible()
    return
  }
  if (await jarvis(page).isVisible()) await page.getByRole('button', { name: 'Fechar o Jarvis' }).click()
  await expect(jarvis(page)).toBeHidden()
  if (name === 'Meu dia' || name === 'O dia todo') {
    await bar.getByRole('link', { name: 'Meu dia' }).click()
    await expect(page.getByLabel('Falar com o Jarvis')).toBeVisible()
    if (name === 'Meu dia') return
    await page.getByRole('link', { name: /^Ver o dia todo/ }).click()
  } else if (name === 'Dinheiro') {
    await bar.getByRole('link', { name }).click()
  } else {
    await page.getByRole('button', { name: 'Mais', exact: true }).click()
    await page.getByRole('dialog', { name: 'Mais' }).getByRole('link', { name }).click()
  }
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

test('tarefas: entende a frase, volta ao concluir e some ao desfazer', async ({ page }) => {
  await login(page)
  await open(page, 'Tarefas')
  const box = page.getByLabel('Nova tarefa')
  await box.fill('regar a horta amanhã às 9h')
  await expect(page.getByRole('status')).toContainText('amanhã 09:00 · Regar a horta')
  await page.getByRole('button', { name: /Deixar sem data/ }).click()
  await expect(page.getByRole('status')).toBeHidden()
  await box.fill('')

  await box.fill('regar a horta a cada 3 dias') // Enter antes de a ficha aparecer
  await page.keyboard.press('Enter')
  const done = page.getByRole('checkbox', { name: 'Concluir “Regar a horta”' })
  const row = page.getByRole('button', { name: /Regar a horta/ })
  await expect(done).toBeEnabled()
  await expect(row).toContainText('hoje')
  await done.click()
  await expect(row).not.toContainText('hoje')
  await expect(done).toBeEnabled()
  await page.getByRole('button', { name: 'Desfazer' }).click()
  await expect(row).toContainText('hoje')
  await expect(done).toHaveCount(1)
})

test('plano do dia: mostra a proposta e marca a hora com um toque', async ({ page }) => {
  await login(page)
  await open(page, 'Tarefas')
  const added = page.waitForResponse('**/api/tarefas/add')
  await page.getByLabel('Nova tarefa').fill('podar a roseira hoje')
  await page.keyboard.press('Enter')
  const { id, title } = (await (await added).json()).data

  // A proposta depende da hora em que o teste roda; aqui ela vem pronta.
  const slot = { start: '10:00', end: '10:30', title, note: null, kind: 'task', id, proposed: true }
  const data = { date: saoPauloDate(), slots: [slot], left: ['Lavar o carro'] }
  await page.route('**/api/plano/dia', (route) => route.fulfill({ json: { ok: true, message: '', data } }))
  await open(page, 'O dia todo')

  const plan = page.getByRole('region', { name: 'Plano de hoje' })
  await plan.getByRole('button', { name: /Como encaixar o dia/ }).click()
  await expect(plan).toContainText('Fica para outro dia: Lavar o carro')
  await plan.getByRole('button', { name: 'Avisar às 10:00: Podar a roseira' }).click()
  await expect(page.getByRole('button', { name: /Podar a roseira hoje 10:00/ })).toBeVisible()
})

test('plano do dia: marca tudo com um toque e desfaz com outro', async ({ page }) => {
  await login(page)
  const added = await page.request.post('/api/tarefas/add', { data: { title: 'Adubar a horta' } })
  const { id, title } = (await added.json()).data
  const slot = { start: '23:58', end: '23:59', title, note: null, kind: 'task', id, proposed: true }
  const data = { date: saoPauloDate(), slots: [slot], left: [] }
  await page.route('**/api/plano/dia', (route) => route.fulfill({ json: { ok: true, message: '', data } }))
  await open(page, 'O dia todo')
  await page.getByRole('button', { name: /Como encaixar o dia/ }).click()
  await page.getByRole('button', { name: 'Marcar o plano' }).click()
  await expect(page.getByText('Marcado: 23:58 Adubar a horta.')).toBeVisible()
  const task = page.getByRole('button', { name: /Adubar a horta hoje 23:58/ })
  await expect(task).toBeVisible()
  await page.getByRole('button', { name: 'Desfazer' }).click()
  await expect(task).toBeHidden()
  await page.request.post('/api/tarefas/remover', { data: { id } })
})

test('conversa: responde a vários cartões com um toque', async ({ page }) => {
  await login(page)
  await page.getByLabel('Falar com o Jarvis').fill('limite de 400 em lazer e de 300 em saúde')
  await page.keyboard.press('Enter')
  await expect(page.getByRole('button', { name: 'Aprovar os 2' })).toBeVisible()
  await page.getByRole('button', { name: 'Recusar todos' }).click()
  await expect(page.getByText('Recusado. Nada mudou.')).toHaveCount(2)
  await expect(page.getByRole('button', { name: 'Recusar todos' })).toBeHidden()
})

test('conversa: registra um gasto direto e só apaga com o ok', async ({ page }) => {
  await login(page)

  // Fala com o Jarvis pela primeira tela; a conversa abre por cima, com a resposta.
  await page.getByLabel('Falar com o Jarvis').fill('gastei 32,50 no almoço')
  await page.keyboard.press('Enter')
  await expect(jarvis(page)).toBeVisible()
  await expect(page.getByRole('list', { name: 'O que foi feito' })).toContainText('R$ 32,50')

  await open(page, 'Dinheiro')
  await expect(page.getByRole('button', { name: /almoço/ })).toContainText('R$ 32,50')

  // Apagar vira um cartão: enquanto não aprovar, o gasto continua lá.
  await open(page, 'Conversa')
  await page.getByLabel('Falar com o Jarvis').fill('apaga o almoço')
  await page.keyboard.press('Enter')
  const card = page.getByRole('region', { name: /Apaga um lançamento/ })
  await expect(card).toContainText('almoço')
  await open(page, 'Dinheiro')
  await expect(page.getByRole('button', { name: /almoço/ })).toBeVisible()

  await open(page, 'Conversa')
  await card.getByRole('button', { name: 'Apagar' }).click()
  await expect(card).toContainText('Aprovado')
  await open(page, 'Dinheiro')
  await expect(page.getByText('Nada lançado neste mês.')).toBeVisible()
})

test('conversa: desfaz com um toque o que o Jarvis fez', async ({ page }) => {
  await login(page)
  await open(page, 'Dinheiro')
  const lunches = page.getByRole('button', { name: /almoço/ })
  await expect(page.getByRole('heading', { name: 'Dinheiro' })).toBeVisible()
  await page.waitForLoadState('networkidle')
  const before = await lunches.count()

  await open(page, 'Conversa')
  await expect(page.getByLabel('Falar com o Jarvis')).toBeVisible()
  await page.waitForLoadState('networkidle')
  const lists = page.getByRole('list', { name: 'O que foi feito' })
  const answers = await lists.count()
  await page.getByLabel('Falar com o Jarvis').fill('gastei 32,50 no almoço')
  await page.keyboard.press('Enter')
  await expect(lists).toHaveCount(answers + 1) // a resposta nova, e não a de antes
  const last = lists.last()
  await last.getByRole('button', { name: /^Desfazer/ }).click()
  await expect(last).toContainText('Desfeito.')
  await expect(last.getByRole('button', { name: /^Desfazer/ })).toBeHidden()

  await open(page, 'Dinheiro')
  await page.waitForLoadState('networkidle')
  await expect(lunches).toHaveCount(before)
})

test('finanças: soma os gastos com um lugar, a partir da busca', async ({ page }, info) => {
  const place = `Livraria Sol${'abcdefgh'[info.repeatEachIndex]}${info.project.name.length}`
  await login(page)
  for (const value of ['40,00', '25,50']) {
    await open(page, 'Dinheiro')
    await page.getByRole('button', { name: 'Lançar' }).click()
    await page.getByLabel('Valor (R$)').fill(value)
    await page.getByLabel('Descrição').fill(place)
    await page.getByRole('button', { name: 'Salvar' }).click()
    await expect(page.getByRole('dialog')).toBeHidden()
  }
  await page.keyboard.press('ControlOrMeta+k')
  await page.getByRole('combobox', { name: 'Procurar ou pedir' }).fill(place)
  await page.getByRole('option', { name: /Quanto gastei com/ }).click()
  await expect(page.getByRole('heading', { name: 'Procurar gastos' })).toBeVisible()
  await expect(page.getByRole('region', { name: 'Total' })).toContainText('R$ 65,50')
  await expect(page.getByRole('region', { name: 'Total' })).toContainText('2 lançamentos')
  await page.getByLabel('Lugar ou categoria').fill('nada parecido')
  await expect(page.getByText('Nenhum gasto com “nada parecido” neste período.')).toBeVisible()
})

test('finanças: lança e corrige pela tela', async ({ page }, info) => {
  const name = `Mercado do mês ${info.repeatEachIndex}`
  await login(page)
  await open(page, 'Dinheiro')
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
  await page.getByRole('button', { name: 'Amanhã', exact: true }).click() // o atalho já salva
  await expect(page.getByText('Prazo: amanhã.')).toBeVisible()
  await page.getByRole('button', { name: new RegExp(title) }).click()
  await page.getByLabel('Hora do aviso').fill('15:00')
  await page.getByRole('button', { name: 'Salvar' }).click()
  await expect(page.getByRole('button', { name: new RegExp(title) })).toContainText('amanhã 15:00')

  await page.getByRole('button', { name: 'Mais', exact: true }).click()
  await page.getByRole('button', { name: 'Avisos' }).click()
  const sheet = page.getByRole('dialog', { name: 'Avisos' })
  const summary = sheet.getByRole('form', { name: 'Resumo do dia' })
  await expect(summary.getByLabel('Resumo do dia')).toHaveValue(/^\d{2}:\d{2}$/)
  await summary.getByLabel('Resumo do dia').fill('07:15')
  await summary.getByRole('button', { name: 'Salvar' }).click()
  await expect(page.getByText('Resumo do dia às 07:15.')).toBeVisible()
  await summary.getByRole('button', { name: 'Desligar' }).click()
  await expect(summary.getByLabel('Resumo do dia (desligado)')).toBeVisible()
  await sheet.getByRole('form', { name: 'Fechar o dia' }).getByRole('button', { name: 'Ligar' }).click()
  await expect(page.getByText('Fechar o dia às 21:30.')).toBeVisible()
})

/** Uma voz combinada: cada frase "dura" até o teste mandar terminar. Nada toca no computador. */
async function fakeSpeech(page: Page) {
  await page.addInitScript(() => {
    type Said = EventTarget & { text: string; volume: number }
    const said: Said[] = []
    class Utterance extends EventTarget {
      volume = 1
      text: string
      constructor(text: string) {
        super()
        this.text = text
      }
    }
    const synth = Object.assign(new EventTarget(), {
      getVoices: () => [{ name: 'Luciana', lang: 'pt-BR', localService: true, voiceURI: 'luciana' }],
      speak: (one: Said) => void (one.volume > 0 && said.push(one)),
      cancel: () => {},
    })
    Object.defineProperty(globalThis, 'SpeechSynthesisUtterance', { value: Utterance })
    Object.defineProperty(globalThis, 'speechSynthesis', { value: synth })
    Object.assign(globalThis, { said, endSentence: () => said.at(-1)?.dispatchEvent(new Event('end')) })
  })
}
const heard = (page: Page) => page.evaluate(() => (globalThis as unknown as { said: { text: string }[] }).said.map((one) => one.text))
const endSentence = (page: Page) => page.evaluate(() => (globalThis as unknown as { endSentence: () => void }).endSentence())

/** O Whisper não roda no teste: a transcrição é combinada. O microfone é o de mentira do Chrome. */
async function fakeListening(page: Page, texts: string[]) {
  await page.route('**/api/voice/prepare', (route) => route.fulfill({ json: { ok: true, message: '', data: null } }))
  await page.route('**/api/voice/transcribe', async (route) => {
    const audio = route.request().postDataBuffer()
    expect(audio?.subarray(0, 4).toString()).toBe('RIFF')
    await route.fulfill({ json: { ok: true, message: '', data: { text: texts.shift() ?? '' } } })
  })
  await page.route('**/api/assistant', async (route) => {
    if (route.request().method() !== 'GET') return route.continue()
    const response = await route.fetch()
    const body = await response.json()
    body.data.voice = true
    return route.fulfill({ response, json: body })
  })
}

async function sayAloud(page: Page) {
  await expect(page.getByText('Ouvindo…')).toBeVisible()
  await page.waitForTimeout(400)
  await page.getByRole('button', { name: 'Terminar de falar' }).click()
}

test('voz: ouve, manda para o Jarvis e fala a resposta', async ({ page }) => {
  await fakeSpeech(page)
  await fakeListening(page, ['gastei 32,50 no almoço'])
  await login(page)
  await page.getByRole('button', { name: 'Falar em voz alta' }).click()
  await sayAloud(page)
  await expect(jarvis(page)).toBeVisible()
  await expect(page.getByText('gastei 32,50 no almoço').last()).toBeVisible()
  await expect(page.getByRole('list', { name: 'O que foi feito' }).last()).toContainText('R$ 32,50')
  await expect(page.getByText('Falando…')).toBeVisible()
  expect(await heard(page)).toHaveLength(1)
  await page.getByRole('button', { name: 'Parar de falar' }).click()
  await expect(page.getByText('Falando…')).toBeHidden()
  await endSentence(page) // o aviso atrasado de uma fala parada não recomeça nada
  await expect(page.getByText('Falando…')).toBeHidden()
  await page.unrouteAll({ behavior: 'ignoreErrors' }) // a tela ainda pode estar buscando dados
})

test('voz: uma conversa sem tocar na tela, até o "só isso"', async ({ page }) => {
  await fakeSpeech(page)
  await fakeListening(page, ['oi, tudo bem?', 'só isso, obrigado'])
  await login(page)
  await page.evaluate(() => localStorage.setItem('jarvis:voz', JSON.stringify({ keepListening: true })))
  await page.reload()
  await page.getByRole('button', { name: 'Falar em voz alta' }).click()
  await sayAloud(page)
  await expect(page.getByText('Falando…')).toBeVisible()
  const spoken = (await heard(page)).length
  expect(spoken).toBe(1)
  await expect(jarvis(page).locator('[aria-current]').first()).toBeVisible() // a frase falada, em destaque
  for (let i = 0; i < 20 && (await page.getByText('Falando…').isVisible()); i++) await endSentence(page)
  await sayAloud(page) // voltou a ouvir sozinho
  await expect(page.getByRole('button', { name: 'Falar em voz alta' })).toBeVisible()
  await expect(page.getByText('só isso, obrigado')).toHaveCount(0) // despedida não é pergunta
  await page.unrouteAll({ behavior: 'ignoreErrors' })
})

test('progresso: mostra o que já fez e para quando a pessoa pede', async ({ page }) => {
  await login(page)
  await page.getByLabel('Falar com o Jarvis').fill('vê devagar as minhas tarefas')
  await page.keyboard.press('Enter')
  await expect(page.getByRole('list', { name: 'Até agora' })).toHaveText('Olhei as tarefas')
  await page.getByRole('button', { name: 'Parar a resposta' }).click()
  await expect(page.getByText('Parei. Nada mudou.').last()).toBeVisible({ timeout: 2000 }) // sem esperar a IA
  await expect(page.getByRole('list', { name: 'Até agora' })).toBeHidden()
})

test('progresso: recarregar a página ou perder a ligação não perde a resposta', async ({ page }) => {
  await login(page)
  const done = page.getByText('Terminei com calma.')
  await page.getByLabel('Falar com o Jarvis').fill('olha devagar o que falta')
  await page.keyboard.press('Enter')
  await expect(page.getByRole('list', { name: 'Até agora' })).toBeVisible()
  await page.goto('/conversa')
  await expect(page.getByRole('list', { name: 'Até agora' })).toHaveText('Olhei as tarefas')
  await expect(page.getByText('olha devagar o que falta')).toHaveCount(1)
  await expect(done).toHaveCount(1)
  await expect(page.getByText('olha devagar o que falta')).toHaveCount(1)

  // O celular bloqueia a tela: o pedido chegou, mas a resposta não tem por onde voltar.
  await page.route('**/api/assistant', async (route) => {
    if (route.request().method() === 'GET') return route.continue()
    void route.fetch().catch(() => {})
    await page.waitForTimeout(500)
    return route.abort()
  })
  await page.getByLabel('Falar com o Jarvis').fill('de novo, devagar')
  await page.keyboard.press('Enter')
  await expect(done).toHaveCount(2)
  await expect(page.getByText('de novo, devagar')).toHaveCount(1) // uma vez, e não de volta na caixa
  await expect(page.getByLabel('Falar com o Jarvis')).toHaveValue('')
  await page.unrouteAll({ behavior: 'ignoreErrors' })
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
  await page.getByLabel('Lembrar às').fill('21:30')
  await page.getByRole('button', { name: 'Salvar' }).click()
  await expect(page.getByRole('dialog')).toBeHidden()
  await expect(page.getByRole('button', { name: /^Estudo/ })).toContainText('soma no Norte · lembra às 21:30')

  // Os dois modos que podem valer hoje (dia útil ou fim de semana) ganham o hábito.
  for (const mode of ['Normal', 'Fim de semana']) {
    await page.getByRole('listitem').getByRole('button', { name: new RegExp(`^${mode}`) }).first().click()
    await page.getByLabel('Adicionar hábito').selectOption({ label: 'Estudo' })
    await page.getByLabel('Meta (min)').fill('60')
    await page.getByLabel('Mínimo (min)').fill('20')
    await page.getByRole('button', { name: 'Salvar' }).click()
    await expect(page.getByRole('dialog')).toBeHidden()
  }

  await open(page, 'O dia todo')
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

test('fechar o dia: a meia-noite não apaga nem troca o dia', async ({ page }) => {
  const today = new Date(`${saoPauloDate()}T00:01:00-03:00`)
  await page.clock.install({ time: new Date(today.getTime() - 5 * 60_000) }) // ontem, 23:56
  await login(page)
  await page.getByLabel('Como foi o dia?').fill('Um dia longo')
  await page.clock.fastForward('10:00')
  const note = page.getByLabel('Como foi o dia (ontem)?')
  await expect(note).toHaveValue('Um dia longo')
  const sent = page.waitForRequest('**/api/revisao/fechar_dia')
  await page.getByRole('button', { name: 'Fechar o dia' }).click()
  const { date } = (await sent).postDataJSON() as { date: string }
  expect(date < saoPauloDate()).toBe(true)
  await expect(note).toBeHidden() // hoje mal começou
})

test('rituais: traz o treino, fecha o dia e revê a semana', async ({ page }) => {
  await page.clock.setFixedTime(new Date(`${saoPauloDate()}T20:00:00-03:00`)) // a tela só oferece à noite
  await login(page)
  await page.getByRole('button', { name: 'Fechar o dia' }).click() // recolhido até as 21h
  await page.getByLabel('Como foi o dia?').fill('Aprendi a ler um dump')
  await page.getByRole('button', { name: 'Fechar o dia' }).click()
  await expect(page.getByRole('region', { name: 'Diário de hoje' })).toContainText('Aprendi a ler um dump')

  await open(page, 'Rotina')
  await page.getByRole('link', { name: /^Treino/ }).click()
  await expect(page.getByText('Nenhum treino por aqui ainda.')).toBeVisible()
  const start = Date.now() - 2 * 86_400_000
  const set = { load: 20, reps: 10, done: true }
  const backup = {
    version: 3,
    format: 'gymapp-backup',
    exportedAt: new Date().toISOString(),
    sessions: [
      {
        id: 's1',
        workoutName: 'Ficha A',
        startedAt: start,
        finishedAt: start + 55 * 60_000,
        blocks: [{ exercises: [{ sets: [set, set] }] }],
      },
    ],
  }
  const file = { name: 'gymapp-backup.json', mimeType: 'application/json', buffer: Buffer.from(JSON.stringify(backup)) }
  await page.getByLabel('Backup do GymApp').setInputFiles(file)
  await expect(page.getByText('1 treino novo.')).toBeVisible()
  await expect(page.getByRole('list', { name: 'Últimos treinos' })).toContainText('55 min · 2 séries')

  await page.getByRole('link', { name: 'Voltar para Rotina' }).click()
  await page.getByRole('link', { name: /^Revisão da semana/ }).click()
  await expect(page.getByRole('list', { name: 'Diário da semana' })).toContainText('Aprendi a ler um dump')
  const kept = page.getByRole('region', { name: 'O que eu mantive' })
  await expect(kept).toContainText('Gastos registrados')
  await expect(kept).toContainText('Tarefas concluídas')
  await page.getByLabel('O que eu aprendi nesta semana').fill('Dumps contam uma história')
  await page.getByRole('button', { name: 'Semana anterior' }).click()
  await expect(page.getByLabel('O que eu aprendi nesta semana')).toHaveValue('')
  await page.getByRole('button', { name: 'Próxima semana' }).click()
  await expect(page.getByLabel('O que eu aprendi nesta semana')).toHaveValue('Dumps contam uma história')
  await page.getByRole('combobox', { name: /^Modo de/ }).first().selectOption({ label: 'Viagem' })
  await expect(page.getByRole('combobox', { name: /^Modo de/ }).first()).toBeEnabled()
  await page.getByLabel('Tema da próxima semana', { exact: true }).fill('Automação')
  await page.getByRole('button', { name: 'Concluir revisão' }).click()
  await expect(page.getByText('Semana revista.')).toBeVisible()
  await expect(page).toHaveURL(/\/hoje$/)
  await open(page, 'Rotina')
  await page.getByRole('link', { name: /^Revisão da semana/ }).click()
  await expect(page.getByLabel('O que eu aprendi nesta semana')).toHaveValue('Dumps contam uma história')
  await expect(page.getByRole('combobox', { name: /^Modo de/ }).first()).toHaveValue('3') // o rascunho e o modo ficaram
})

test('planejamento: conta fixa, limite e meta de liberdade', async ({ page }) => {
  await login(page)
  await open(page, 'Dinheiro')
  await page.getByRole('button', { name: 'Nova conta fixa' }).click()
  await page.getByLabel('Nome').fill('Internet')
  await page.getByLabel('Dia do mês').fill(String(Number(saoPauloDate().slice(8)))) // vence hoje
  await page.getByLabel('Valor (R$)').fill('119,90')
  await page.getByLabel('Categoria').fill('contas')
  await page.getByRole('button', { name: 'Salvar' }).click()
  await expect(page.getByRole('list', { name: 'Contas do mês' })).toContainText('R$ 119,90 · hoje')
  await expect(page.getByText('Previsto, ainda a pagar: R$ 119,90')).toBeVisible()

  // Em Meu dia, um toque paga; o gasto entra no mês.
  await open(page, 'Meu dia')
  await page.getByRole('button', { name: 'Paguei Internet' }).click()
  await expect(page.getByText('Internet paga: R$ 119,90.')).toBeVisible()
  await expect(page.getByRole('button', { name: 'Paguei Internet' })).toBeHidden()

  await open(page, 'Dinheiro')
  await expect(page.getByRole('list', { name: 'Contas do mês' })).toContainText('Paga')
  await page.getByRole('button', { name: 'Limite de contas' }).click()
  await page.getByLabel('Limite por mês (R$)').fill('200')
  await page.getByRole('button', { name: 'Salvar' }).click()
  await expect(page.getByRole('button', { name: 'Limite de contas' })).toContainText('restam R$ 80,10')

  const freedom = page.getByRole('region', { name: 'Liberdade' })
  await freedom.getByRole('button', { name: 'Começar' }).click()
  await page.getByLabel('Quanto tenho guardado (R$)').fill('9.000')
  await page.getByLabel('Meta, em meses de vida').fill('12')
  await page.getByLabel('Custo de um mês (R$)').fill('2.000')
  await page.getByRole('button', { name: 'Salvar' }).click()
  await expect(freedom).toContainText('4,5 meses')
})

test('aprendizado: anota, barra dado da empresa, procura e edita', async ({ page }) => {
  await login(page)
  await open(page, 'Rotina')
  await page.getByRole('link', { name: /^Aprendizado/ }).click()
  await page.getByRole('button', { name: 'Anotar' }).click()
  await page.getByLabel('Em uma frase').fill('Índice demais deixa a escrita lenta')
  await page.getByLabel('Detalhes (opcional)').fill('Vi isso no servidor 10.20.30.40')
  await page.getByLabel('Assuntos').fill('SQL, bancos')
  await page.getByRole('button', { name: 'Salvar' }).click()
  await expect(page.getByRole('alert')).toContainText('um endereço de rede')
  await page.getByLabel('Detalhes (opcional)').fill('Cada gravação atualiza todos os índices')
  await page.getByRole('button', { name: 'Salvar' }).click()
  await expect(page.getByRole('dialog')).toBeHidden()

  await page.getByLabel('Procurar no diário').fill('indices gravacao')
  const notes = page.getByRole('list', { name: 'Anotações' })
  await expect(notes).toContainText('sql · bancos · hoje')
  await notes.getByText('Índice demais').click()
  await expect(notes).toContainText('Cada gravação atualiza')
  await notes.getByRole('button', { name: 'Editar' }).click()
  await page.getByLabel('Tipo').selectOption('guide')
  await page.getByRole('button', { name: 'Salvar' }).click()
  await expect(notes).toContainText('passo a passo')
  await page.getByLabel('Procurar no diário').fill('culinária')
  await expect(page.getByText('Nada com essas palavras.')).toBeVisible()
})

test('agenda: marca, repete, edita e aparece no dia', async ({ page }) => {
  await login(page)
  await open(page, 'Rotina')
  await page.getByRole('link', { name: /^Agenda/ }).click()
  await page.getByRole('button', { name: 'Marcar' }).click()
  await page.getByLabel('O quê').fill('Aula de cálculo')
  await page.getByLabel('Começa').fill('19:00')
  await page.getByLabel('Termina').fill('22:00')
  await page.getByLabel('Lugar (opcional)').fill('Sala 3')
  await page.getByLabel('Repete').selectOption({ label: 'Toda semana' })
  await page.getByRole('button', { name: 'Salvar' }).click()
  const event = page.getByRole('button', { name: /Aula de cálculo/ })
  await expect(event).toContainText('19:00–22:00')
  await expect(event).toContainText('Sala 3 · toda semana')

  await page.getByRole('button', { name: 'Próxima semana' }).click()
  await event.click()
  await page.getByLabel('Começa').fill('18:30')
  await page.getByRole('button', { name: 'Salvar' }).click()
  await expect(event).toContainText('18:30–22:00')

  // Só nesta semana não tem; o modo Aula vale nas outras.
  await event.click()
  await page.getByLabel('Modo da rotina nesses dias').selectOption({ label: 'Aula' })
  await page.getByRole('button', { name: 'Salvar' }).click()
  await event.click()
  await expect(page.getByLabel('Modo da rotina nesses dias')).toHaveValue('2')
  await page.getByRole('button', { name: /^Não tem em/ }).click()
  await expect(event).toContainText('neste dia não tem')
  await event.click()
  await page.getByRole('button', { name: /^Vai ter, sim, em/ }).click()
  await expect(event).not.toContainText('neste dia não tem')

  // A série mudou inteira, sem perder o dia de hoje.
  await open(page, 'O dia todo')
  await expect(page.getByText('Aula de cálculo').first()).toBeVisible()
  await expect(page.getByText('18:30–22:00').first()).toBeVisible()
})

test('sugestão: aceita com um toque, desfaz e dispensa', async ({ page }) => {
  await page.clock.setFixedTime(new Date(`${saoPauloDate()}T10:00:00-03:00`)) // tarde da noite o lugar é do ritual
  await login(page)
  for (const days of [2, 3, 4]) {
    await page.request.post('/api/tarefas/add', { data: { title: `Atrasada ${days}`, due_date: saoPauloDate(days) } })
  }
  await page.reload()
  const card = page.getByRole('region', { name: 'Sugestão' })
  // Perto de um feriado há outras na frente.
  await expect(card).toBeVisible()
  while (!(await card.textContent())?.includes('de dias anteriores')) {
    const before = await card.textContent()
    await card.getByRole('button', { name: 'Não sugerir mais' }).click()
    await expect(card).not.toHaveText(before ?? '')
  }
  await card.getByRole('button', { name: 'Trazer' }).click()
  await expect(page.getByText('Feito.')).toBeVisible()
  await page.getByRole('button', { name: 'Desfazer' }).click()
  await expect(page.getByText('Desfeito.')).toBeVisible()
  await expect(card).toBeHidden()
})

test('Meu dia: anota, remove e desfaz, e não paga duas vezes a mesma conta', async ({ page }) => {
  await login(page)
  await open(page, 'O dia todo')
  const box = page.getByLabel('Nova tarefa')
  await box.fill('Passar no correio')
  await box.press('Enter')
  const task = page.getByRole('button', { name: /^Passar no correio/ })
  await expect(task).toContainText('hoje') // aqui, sem dia é para hoje
  await expect(page.getByRole('checkbox', { name: 'Concluir “Passar no correio”' })).toBeEnabled()
  await task.click()
  await page.getByRole('button', { name: 'Remover' }).click()
  await expect(task).toBeHidden()
  await page.getByRole('button', { name: 'Desfazer' }).click()
  await expect(task).toContainText('hoje')

  const today = saoPauloDate()
  const day = Number(today.slice(8))
  await page.request.post('/api/planejamento/nova_conta', { data: { name: 'Ginástica', amount: 87, day } })
  await page.request.post('/api/financas/add', { data: { description: 'Studio Corpo', amount: 87, date: today } })
  await page.goto('/hoje')
  const bills = page.getByRole('list', { name: 'Contas a pagar' })
  await bills.getByRole('button', { name: 'Paguei Ginástica' }).click()
  await expect(bills).toContainText('Você já lançou “Studio Corpo” com esse valor.')
  await bills.getByRole('button', { name: 'É essa' }).click()
  await expect(bills).toBeHidden()
  const month = await page.request.post('/api/financas/listar', { data: { month: today.slice(0, 7) } })
  expect((await month.json()).data.filter((t: { amount_cents: number }) => t.amount_cents === 8700)).toHaveLength(1)
})

test('comprovante: a foto preenche o lançamento e só entra ao salvar', async ({ page }) => {
  await login(page)
  const pixel = 'iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mP8z8BQDwAEhQGAhKmMIQAAAABJRU5ErkJggg=='
  const photo = { name: 'pix.png', mimeType: 'image/png', buffer: Buffer.from(pixel, 'base64') }
  await page.getByLabel('Arquivo para o Jarvis').setInputFiles(photo)
  const sheet = page.getByRole('dialog', { name: 'Novo lançamento' })
  await expect(sheet.getByRole('img', { name: 'Comprovante enviado' })).toBeVisible()
  await expect(sheet.getByRole('status')).toContainText('Não consegui ler a data. Confira antes de salvar.')
  await expect(sheet.getByLabel('Valor (R$)')).toHaveValue('47,80')
  await expect(sheet.getByLabel('Descrição')).toHaveValue('Padaria do Sol')
  await expect(sheet.getByLabel('Categoria')).toHaveValue('alimentação')
  await sheet.getByRole('button', { name: 'Salvar' }).click()
  await expect(sheet).toBeHidden()
  await expect(page.getByRole('list', { name: /Lançamentos/ })).toContainText('Padaria do Sol')

  // A mesma foto de novo: ele avisa que já existe.
  await page.getByRole('button', { name: 'Lançar' }).click()
  await expect(sheet.getByRole('img')).toHaveCount(0)
  await sheet.getByLabel('Descrição').fill('Café da manhã')
  await sheet.getByLabel('Arquivo do comprovante ou da fatura').setInputFiles(photo)
  await expect(sheet.getByRole('status')).toContainText('Já existe um lançamento assim: “Padaria do Sol”.')
  // O que a pessoa já tinha escrito fica; o resto vem da foto.
  await expect(sheet.getByLabel('Descrição')).toHaveValue('Café da manhã')
  await expect(sheet.getByLabel('Valor (R$)')).toHaveValue('47,80')
})

test('paleta: abre com ⌘K, procura em tudo, abre o item e pede ao Jarvis', async ({ page }) => {
  await login(page)
  await open(page, 'Tarefas')
  await page.getByLabel('Nova tarefa').fill('Levar o câmbio na oficina')
  await page.keyboard.press('Enter')
  await expect(page.getByRole('checkbox', { name: 'Concluir “Levar o câmbio na oficina”' })).toBeEnabled()

  // Ir para uma tela só com o teclado, sem acento.
  await page.keyboard.press('ControlOrMeta+k')
  const field = page.getByRole('combobox', { name: 'Procurar ou pedir' })
  await expect(field).toBeFocused()
  await field.fill('financas')
  await page.keyboard.press('Enter')
  await expect(page.getByRole('heading', { name: 'Dinheiro', level: 1 })).toBeVisible()

  // Uma ação rápida abre o formulário; fechar não deixa rastro no endereço.
  await page.getByRole('button', { name: 'Procurar' }).click()
  await field.fill('lancar')
  await page.keyboard.press('Enter')
  await expect(page.getByRole('dialog', { name: 'Novo lançamento' })).toBeVisible()
  await expect(page).toHaveURL(/\/financas$/)
  await page.keyboard.press('Escape')

  // Achar a tarefa e abrir direto nela.
  await page.keyboard.press('ControlOrMeta+k')
  await field.fill('cambio')
  await page.getByRole('option', { name: /Levar o câmbio/ }).click()
  await expect(page.getByRole('dialog')).toBeVisible()
  await expect(page.getByLabel('Título')).toHaveValue('Levar o câmbio na oficina')
  await page.keyboard.press('Escape')

  // O que não é tela nem achado vai para o Jarvis.
  await page.keyboard.press('ControlOrMeta+k')
  await field.fill('gastei 32,50 no almoço')
  await expect(page.getByRole('option')).toHaveCount(1)
  await page.keyboard.press('Enter')
  await expect(jarvis(page)).toBeVisible()
  await expect(page.getByRole('list', { name: 'O que foi feito' }).last()).toContainText('R$ 32,50')
})

test('faturas: do clipe na conversa às parcelas dos próximos meses', async ({ page }) => {
  await login(page)
  await open(page, 'Conversa')
  const day = saoPauloDate()
  const file = [
    'date,title,amount',
    `${day},Loja Azul - Parcela 1/3,"50,00"`,
    `${day},Quitanda Sol,"12,50"`,
    `${day},Multa por fatura atrasada,"8,00"`,
    `${day},Pix no Crédito,"30,00"`,
    `${day},Pagamento recebido,"- 1.300,00"`,
  ].join('\n')
  const statement = { name: 'Banco_2030-01-06.csv', mimeType: 'text/csv', buffer: Buffer.from(file) }
  await page.getByLabel('Arquivo para o Jarvis').setInputFiles(statement)

  // Confere antes de gravar: nome e vencimento saem do arquivo.
  const preview = page.getByRole('dialog', { name: 'Conferir a fatura' })
  await expect(preview.getByLabel('Cartão')).toHaveValue('Banco')
  await expect(preview.getByLabel('Vencimento', { exact: true })).toHaveValue('2030-01-06')
  await expect(preview).toContainText('R$ 100,50') // a pagar
  await expect(preview).toContainText('R$ 70,50 são gasto')
  await preview.getByRole('button', { name: 'Gravar a fatura' }).click()
  await expect(preview).toBeHidden()

  await expect(page.getByText('R$ 100,50', { exact: true })).toBeVisible()
  // Conferir com o banco: a diferença aponta a linha, e o total certo encerra o assunto.
  await expect(page.getByText(/ainda sem conferir/)).toBeVisible()
  await page.getByRole('button', { name: 'Conferir com o banco' }).click()
  await expect(page.getByLabel('Total (R$)')).toHaveValue('')
  await page.getByLabel('Total (R$)').fill('88,00')
  await page.getByRole('button', { name: 'Salvar' }).click()
  await expect(page.getByRole('dialog')).toBeHidden()
  await expect(page.getByText('R$ 88,00', { exact: true })).toBeVisible()
  await expect(page.getByRole('list', { name: 'De onde pode vir a diferença' })).toContainText('Quitanda Sol')
  await page.getByRole('button', { name: 'Corrigir total' }).click()
  await page.getByLabel('Total (R$)').fill('100,50')
  await page.getByRole('button', { name: 'Salvar' }).click()
  await expect(page.getByRole('dialog')).toBeHidden()
  await expect(page.getByText(/Confere com o banco/)).toBeVisible()
  await expect(page.getByRole('list', { name: 'Vale atenção' })).toContainText('Atraso custou R$ 8,00')
  const next = page.getByRole('list', { name: 'Próximas faturas' }).getByRole('listitem')
  await expect(next).toHaveCount(2)
  await expect(next.first()).toContainText('R$ 50,00')

  // Corrigir a categoria vale também em Dinheiro.
  await page.getByRole('list', { name: 'Onde foi' }).getByRole('button', { name: /Quitanda Sol/ }).click()
  await page.getByLabel('Categoria').fill('feira')
  await page.getByRole('button', { name: 'Salvar' }).click()
  await expect(page.getByRole('dialog')).toBeHidden()
  await open(page, 'Dinheiro')
  await expect(page.getByRole('button', { name: /Quitanda Sol/ })).toContainText('feira')
  await expect(page.getByRole('link', { name: /Faturas do cartão/ })).toContainText('R$ 50,00 em parcelas')

  // Pelo Lançar também dá para trazer a fatura.
  await page.getByRole('button', { name: 'Lançar' }).click()
  await page.getByLabel('Arquivo do comprovante ou da fatura').setInputFiles(statement)
  await expect(preview.getByLabel('Cartão')).toHaveValue('Banco')
  await page.keyboard.press('Escape')
  await open(page, 'Dinheiro')

  // O lembrete de pagar, e o erro claro para o arquivo errado.
  await page.getByRole('link', { name: /Faturas do cartão/ }).click()
  await page.getByLabel('Arquivo da fatura').setInputFiles({ name: 'x.pdf', mimeType: 'application/pdf', buffer: Buffer.from('%PDF-1.7') })
  await expect(page.getByRole('alert')).toContainText('Não consegui abrir este PDF')
  await open(page, 'Tarefas')
  await expect(page.getByRole('checkbox', { name: 'Concluir “Pagar a fatura Banco”' })).toBeVisible()
})

test('extrato: a conta corrente entra em Dinheiro sem repetir', async ({ page }) => {
  await login(page)
  await open(page, 'Dinheiro')
  await page.getByRole('link', { name: /Extrato da conta/ }).click()
  const [year, month, day] = saoPauloDate().split('-')
  const row = (value: string, id: number, title: string) => `${day}/${month}/${year},${value},0f1e2d3c-0000-4000-8000-00000000000${id},${title}`
  const lines = [
    'Data,Valor,Identificador,Descrição',
    row('41.00', 1, 'Transferência recebida pelo Pix - LIA MODELO - •••.1'),
    row('-17.30', 2, 'Compra no débito - PAPELARIA LUA'),
    row('-900.00', 3, 'Pagamento de fatura'),
    row('-64.00', 4, 'Transferência enviada pelo Pix - RUI MODELO - •••.2'),
  ]
  const statement = { name: 'NU_1_extrato.csv', mimeType: 'text/csv', buffer: Buffer.from(lines.join('\n')) }
  await page.getByLabel('Arquivo do extrato').setInputFiles(statement)

  const preview = page.getByRole('dialog', { name: 'Conferir o extrato' })
  await expect(preview.getByLabel('Conta', { exact: true })).toHaveValue('Nubank')
  await expect(preview).toContainText('R$ 81,30')
  await expect(preview.getByRole('list', { name: 'Fica de fora' })).toContainText('as compras vêm da fatura')
  // Se ele errar o tipo do arquivo, dá para dizer qual é, e voltar.
  await preview.getByRole('button', { name: /^Não é extrato/ }).click()
  await page.getByRole('dialog', { name: 'Conferir a fatura' }).getByRole('button', { name: /^Não é fatura/ }).click()
  // Este Pix foi para outra conta da própria pessoa: não é gasto.
  await preview.getByRole('checkbox', { name: /Pix para Rui Modelo/ }).click()
  await expect(preview).toContainText('R$ 17,30')
  await preview.getByRole('button', { name: 'Gravar o extrato' }).click()
  await expect(preview).toBeHidden()
  await expect(page.getByRole('list', { name: 'Extratos' })).toContainText('entrou R$ 41,00, saiu R$ 17,30')

  // De novo, agora pela porta das faturas: é o mesmo extrato, e nada se repete.
  await page.goto('/faturas')
  await page.getByLabel('Arquivo da fatura').setInputFiles(statement)
  await expect(preview).toContainText('4 linhas já tinham vindo antes')
  await expect(preview.getByRole('button', { name: 'Gravar o extrato' })).toBeDisabled()
  await page.keyboard.press('Escape')
  await open(page, 'Dinheiro')
  await expect(page.getByRole('button', { name: /Papelaria Lua/ })).toHaveCount(1)
})

test('investimentos: cadastra, põe a empresa na previdência e corrige com o saldo real', async ({ page }) => {
  await login(page)
  await open(page, 'Dinheiro')
  await page.getByRole('link', { name: /^Investimentos/ }).click()
  await page.getByRole('button', { name: 'Adicionar' }).click()
  await page.getByLabel('Nome').fill('CDB Azul')
  await page.getByLabel('Quanto do CDI (%)').fill('110')
  await page.getByLabel('Saldo de hoje (R$)').fill('1.000,00')
  await page.getByLabel('Já aplicado (opcional)').fill('900')
  await page.getByRole('button', { name: 'Salvar' }).click()
  await page.getByLabel('CDI por ano (%)').fill('13,65')
  await page.getByRole('button', { name: 'Usar', exact: true }).click()
  await expect(page.getByText('CDI de hoje: 13,65% ao ano')).toBeVisible()

  await page.getByRole('button', { name: 'Adicionar' }).click()
  await page.getByLabel('Nome').fill('Previdência')
  await page.getByLabel('Tipo').selectOption('pension')
  await page.getByLabel('Saldo de hoje (R$)').fill('5000')
  await page.getByRole('button', { name: 'Salvar' }).click()
  const list = page.getByRole('list', { name: 'Investimentos' })
  await list.getByRole('button', { name: /Previdência/ }).click()
  await page.getByText('Aporte automático').click()
  await page.getByLabel('Eu, por mês (R$)').fill('300')
  await page.getByLabel('A empresa, por mês (R$)').fill('300')
  await page.getByRole('button', { name: 'Salvar o aporte' }).click()
  await expect(list.getByRole('button', { name: /Previdência/ })).toContainText('Entram R$ 600,00 todo dia 5, R$ 300,00 da empresa')
  await expect(page.getByRole('list', { name: 'Projeção' }).getByRole('listitem')).toHaveCount(3)
  // Os juros: 110% de um CDI de 13,65% dão 15,11% ao ano, ou 12,85% depois do imposto.
  const yields = page.getByRole('region', { name: 'Juros' })
  await expect(yields).toContainText('R$ 11,80 por mês')
  await expect(yields).toContainText('15,11% ao ano, 12,85% já sem o imposto')
  await expect(yields).toContainText('a mais por ano que um CDB de 100% do CDI')

  // O saldo real corrige, e a previdência fica fora da meta de liberdade.
  await list.getByRole('button', { name: /CDB Azul/ }).click()
  await page.getByLabel('Saldo que aparece (R$)').fill('1.012,30')
  await page.getByRole('button', { name: 'Atualizar com o valor real' }).click()
  await expect(list.getByRole('button', { name: /CDB Azul/ })).toContainText('+R$ 112,30')
  await page.getByRole('button', { name: 'Usar R$ 1.012,30 na meta de liberdade' }).click()
  await page.getByRole('link', { name: 'Voltar para Dinheiro' }).click()
  await expect(page.getByRole('link', { name: /^Investimentos/ })).toContainText('R$ 6.012,30 hoje')
  await expect(page.getByRole('region', { name: 'Liberdade' })).toContainText('Atualizar')
})

test('entrada: a fatura deixada na pasta espera a conferência', async ({ page }) => {
  const file = join(process.env.TMPDIR ?? tmpdir(), `jarvis-e2e-entrada-${process.env.E2E_PORT ?? '8765'}`, 'Cartão Lua.csv')
  await writeFile(file, `date,title,amount\n${saoPauloDate(3)},Livraria Sol,"41,00"\n`)
  const before = new Date(Date.now() - 60_000)
  await utimes(file, before, before) // já terminou de ser copiado

  await page.clock.setFixedTime(new Date(`${saoPauloDate()}T10:00:00-03:00`))
  await login(page)
  const card = page.getByRole('region', { name: 'Sugestão' })
  await expect(card).toContainText('Chegou “Cartão Lua.csv”')
  await card.getByRole('button', { name: 'Conferir' }).click()
  const sheet = page.getByRole('dialog')
  await expect(sheet).toContainText('Livraria Sol')
  await sheet.getByLabel('Vencimento', { exact: true }).fill(saoPauloDate(-10))
  await sheet.getByRole('button', { name: 'Gravar a fatura' }).click()
  await expect(sheet).toBeHidden()
  await expect(page.getByText('Livraria Sol')).toBeVisible()
  await open(page, 'Meu dia')
  await expect(page.getByLabel('Falar com o Jarvis')).toBeVisible()
  await expect(page.getByText('Chegou “Cartão Lua.csv”')).toBeHidden()
})

test('posso comprar? responde com a conta e não lança nada', async ({ page }) => {
  await login(page)
  await page.request.post('/api/planejamento/nova_conta', {
    data: { name: 'Salário de teste', amount: 5000, day: Number(saoPauloDate().slice(8)), kind: 'income' },
  })
  await open(page, 'Dinheiro')
  const card = page.getByRole('region', { name: 'Previsão do mês' })
  await expect(card).toContainText('deve sobrar neste mês')

  await card.getByLabel('Posso comprar?').fill('90.000')
  await card.getByRole('button', { name: 'Ver' }).click()
  await expect(card).toContainText('Ainda não cabe. R$ 90.000,00 à vista')
  await expect(card).toContainText('faltariam')

  // Um preço sem sentido avisa, e a previsão continua na tela.
  await card.getByLabel('Posso comprar?').fill('caro')
  await card.getByRole('button', { name: 'Ver' }).click()
  await expect(card.getByRole('alert')).toBeVisible()
  await expect(card).toContainText('deve sobrar neste mês')

  await card.getByLabel('Posso comprar?').fill('500')
  await card.getByLabel('Como').selectOption('10')
  await card.getByRole('button', { name: 'Ver' }).click()
  await expect(card).toContainText('Cabe. R$ 500,00 em 10x')
  await expect(card).toContainText('Nada foi lançado.')

  // Venceu antes de ser cadastrada: só vale no mês que vem, e a tela diz isso.
  if (Number(saoPauloDate().slice(8)) > 1) {
    await page.request.post('/api/planejamento/nova_conta', { data: { name: 'Aluguel de teste', amount: 10, day: 1 } })
    await page.reload()
    await expect(page.getByText(/^A partir de .*Aluguel de teste/)).toBeVisible()
    await expect(card).toContainText('Aluguel de teste também neste mês')
    await page.request.post('/api/planejamento/encerrar_conta', { data: { bill: 'Aluguel de teste' } })
  }
  await page.request.post('/api/planejamento/encerrar_conta', { data: { bill: 'Salário de teste' } })
})

test('o mês: compara com o normal e põe o limite com um toque', async ({ page }) => {
  await login(page)
  const post = (path: string, data: object) => page.request.post(`/api/${path}`, { data })
  // Meses longe dos outros testes: o de abril passa bem do normal.
  for (const [month, amount] of [['01', 200], ['02', 200], ['03', 200], ['04', 420]] as const) {
    await post('financas/add', { description: 'Pet Feliz', amount, category: 'bichos', date: `2025-${month}-02` })
    await post('financas/add', { description: 'Bolsa de estudo', amount: 1000, kind: 'income', category: 'bolsa', date: `2025-${month}-01` })
  }
  await open(page, 'Dinheiro')
  await page.getByRole('link', { name: /^Fechamento do mês/ }).click()
  await expect(page.getByRole('heading', { name: 'O mês' })).toBeVisible()

  await page.goto('/mes?mes=2025-04')
  await expect(page.getByRole('region', { name: 'Dinheiro' })).toContainText('R$ 580,00')
  await expect(page.getByRole('region', { name: 'Por categoria' })).toContainText('R$ 220,00 acima do normal')
  await page.getByRole('button', { name: 'Limite de R$ 200,00' }).click()
  await expect(page.getByText('Bichos: até R$ 200,00 por mês.')).toBeVisible()
  await expect(page.getByRole('region', { name: 'Para o próximo mês' })).toBeHidden()
  await post('planejamento/definir_orcamento', { category: 'bichos', limit: null })

  await page.getByRole('button', { name: 'Mês anterior' }).click()
  await expect(page.getByText('Março de 2025')).toBeVisible()
})

test('faculdade: conta a falta e separa o estudo antes da prova', async ({ page }) => {
  await login(page)
  const post = (path: string, data: object) => page.request.post(`/api/${path}`, { data })
  const lesson = { title: 'Física de teste', date: saoPauloDate(7), start_time: '07:00', weekly: true, until: saoPauloDate(-90) }
  await post('agenda/criar', lesson)
  await open(page, 'Rotina')
  await page.getByRole('link', { name: /^Agenda/ }).click()
  const row = page.getByRole('listitem').filter({ hasText: 'Física de teste' })
  await page.getByRole('button', { name: /Física de teste/ }).click()
  await page.getByRole('button', { name: /^Faltei em/ }).click()
  await expect(page.getByRole('button', { name: /Física de teste/ })).toContainText('faltou')
  await expect(row.filter({ hasText: 'Ainda dá para faltar' })).toContainText('1 de')

  await post('agenda/criar', { title: 'Prova de teste', date: saoPauloDate(-6) })
  const { data } = await (await post('sugestoes/listar', {})).json()
  const offer = data.find((s: { key: string }) => s.key.startsWith('study:prova de teste'))
  expect(offer.detail).toContain('Separar 50 minutos antes?')
  const accepted = await (await post('sugestoes/aceitar', { key: offer.key })).json()
  expect(accepted.data.can_undo).toBe(true)
  await open(page, 'Tarefas')
  await expect(page.getByText('Estudar: Prova de teste')).toHaveCount(3)
  await post('sugestoes/desfazer', { key: offer.key })
})

test('primeiros passos: cadastra uma aula e pula o que não usa', async ({ page }) => {
  await login(page)
  await page.request.post('/api/inicio/esconder', { data: { hide: false } })
  await page.reload()
  await open(page, 'Primeiros passos')
  const step = (name: RegExp) => page.getByRole('listitem').filter({ has: page.getByRole('button', { name }) })

  // Outro teste do mesmo banco pode já ter feito um passo: abre o que ainda falta.
  const show = async (name: RegExp) => {
    const button = page.getByRole('button', { name })
    if ((await button.getAttribute('aria-expanded')) === 'false') await button.click()
  }
  await show(/^Aulas do semestre/)
  await page.getByLabel('Matéria').fill('Química de teste')
  // Olhar outro passo não apaga o que foi digitado.
  await page.getByRole('button', { name: /^Fatura do cartão/ }).click()
  await expect(page.getByLabel('Matéria')).toBeHidden()
  await show(/^Aulas do semestre/)
  await expect(page.getByLabel('Matéria')).toHaveValue('Química de teste')
  await step(/^Aulas do semestre/).getByLabel('Dia', { exact: true }).selectOption({ label: 'Quarta' })
  await page.getByLabel('Começa').fill('06:10')
  await page.getByLabel('Até', { exact: true }).fill(saoPauloDate(-90))
  await page.getByRole('button', { name: 'Salvar aula' }).click()
  await expect(page.getByRole('list', { name: 'Aulas cadastradas agora' })).toContainText('Química de teste, quarta às 06:10')
  await expect(page.getByRole('button', { name: /^Aulas do semestre\s*, pronto/ })).toBeVisible()

  await show(/^Fatura do cartão/)
  const statement = step(/^Fatura do cartão/)
  if (await statement.getByRole('button', { name: 'Não uso, pular' }).isVisible()) {
    await statement.getByRole('button', { name: 'Não uso, pular' }).click()
    await expect(page.getByRole('button', { name: /^Fatura do cartão\s*· pulado/ })).toBeVisible()
  }
})

test('memória: guarda, corrige, acha pelo ⌘K e esquece', async ({ page }) => {
  await login(page)
  await open(page, 'Rotina')
  await page.getByRole('link', { name: /^Memória/ }).click()
  await page.getByLabel('Lembrar que').fill('A vaga de teste é a 37')
  await page.getByRole('button', { name: 'Guardar' }).click()
  await expect(page.getByLabel('Lembrar que')).toHaveValue('')
  await page.getByRole('button', { name: 'A vaga de teste é a 37' }).click()
  await page.getByLabel('O que lembrar').fill('A vaga de teste é a 38')
  await page.getByRole('button', { name: 'Salvar' }).click()
  await expect(page.getByRole('list', { name: 'Memória' })).toContainText('é a 38')

  // Uma senha não entra, e o que foi digitado continua lá.
  await page.getByLabel('Lembrar que').fill('A senha do banco é 1234')
  await page.getByRole('button', { name: 'Guardar' }).click()
  await expect(page.getByText(/gerenciador de senhas/)).toBeVisible()
  await expect(page.getByLabel('Lembrar que')).toHaveValue('A senha do banco é 1234')

  await open(page, 'Tarefas')
  await page.keyboard.press('ControlOrMeta+k')
  await page.getByRole('combobox', { name: 'Procurar ou pedir' }).fill('vaga de teste')
  await page.getByRole('option', { name: /Memória/ }).click()
  await page.getByRole('list', { name: 'Memória' }).getByRole('button').click()
  await page.getByRole('button', { name: 'Esquecer' }).click()
  await page.getByRole('alertdialog').getByRole('button', { name: 'Esquecer' }).click()
  await expect(page.getByRole('list', { name: 'Memória' })).toBeHidden()
})

test('busca pelo sentido: acha o que foi escrito com outras palavras, embaixo do resto', async ({ page }) => {
  await login(page)
  await page.goto('/memoria')
  await page.getByLabel('Lembrar que').fill('Tenho alergia a camarão')
  await page.getByRole('button', { name: 'Guardar' }).click()
  await expect(page.getByLabel('Lembrar que')).toHaveValue('')

  await page.keyboard.press('ControlOrMeta+k')
  const field = page.getByRole('combobox', { name: 'Procurar ou pedir' })
  await field.fill('o que não posso comer')
  const alike = page.getByRole('group', { name: 'Parecido' })
  await expect(alike.getByRole('option', { name: /Tenho alergia a camarão/ })).toBeVisible()
  // O Enter continua sendo do Jarvis: o que chega depois não passa na frente.
  await expect(page.getByRole('option').first()).toContainText('Pedir ao Jarvis')
  await expect(page.getByRole('option').first()).toHaveAttribute('aria-selected', 'true')

  // Mudou o texto: o achado de antes some na hora, sem esperar a busca nova.
  await field.fill('campeonato de xadrez')
  await expect(alike).toBeHidden({ timeout: 250 })

  // Achado pelas palavras, não se repete.
  await field.fill('alergia')
  await expect(page.getByRole('option', { name: /Tenho alergia/ })).toHaveCount(1)
  await expect(alike).toBeHidden()

  await field.fill('o que não posso comer')
  await alike.getByRole('option').click()
  await page.getByRole('button', { name: 'Tenho alergia a camarão' }).click()
  await page.getByRole('button', { name: 'Esquecer' }).click()
  await page.getByRole('alertdialog').getByRole('button', { name: 'Esquecer' }).click()
  await expect(page.getByRole('list', { name: 'Memória' })).toBeHidden()
})

test('aniversário: volta todo ano na agenda', async ({ page }) => {
  await login(page)
  await page.goto('/agenda?novo=1')
  await page.getByLabel('O quê').fill('Aniversário de teste')
  await page.getByLabel('Repete').selectOption({ label: 'Todo ano, como um aniversário' })
  await page.getByRole('button', { name: 'Salvar' }).click()
  await expect(page.getByRole('button', { name: /Aniversário de teste/ })).toContainText('todo ano')
  const next = await page.request.post('/api/agenda/ver', { data: { start: saoPauloDate(-360), days: 10 } })
  expect((await next.json()).data.events.map((e: { title: string }) => e.title)).toContain('Aniversário de teste')
})

test('foco: mostra o tempo em qualquer tela e termina com um toque', async ({ page }) => {
  await login(page)
  const name = 'Foco de teste'

  await page.keyboard.press('ControlOrMeta+k')
  await page.getByRole('combobox', { name: 'Procurar ou pedir' }).fill('pomodoro')
  await page.getByRole('option', { name: 'Começar um foco' }).click()
  await expect(page.getByRole('heading', { name: 'Começar um foco' })).toBeVisible()
  await page.getByLabel('Em quê').fill(name)
  await page.getByLabel('Minutos').fill('25')
  if (await page.getByLabel('Conta em').isVisible()) await page.getByLabel('Conta em').selectOption({ label: 'Nenhum hábito' })
  await page.getByRole('button', { name: 'Começar', exact: true }).click()

  const card = page.getByRole('region', { name: 'Foco' })
  await expect(card).toContainText(name)
  await expect(card.getByRole('timer')).toHaveText(/^2[45]:\d\d$/)
  await expect(page).toHaveTitle(/^2[45]:\d\d · Foco de teste$/)
  // Continua lá depois de recarregar, e em outra tela o tempo segue no título.
  await page.reload()
  await expect(card).toContainText(name)
  await open(page, 'Tarefas')
  await expect(page).toHaveTitle(/· Foco de teste$/)

  await page.goto('/hoje')
  await card.getByRole('button', { name: 'Terminar', exact: true }).click()
  await expect(card).toBeHidden()
  await expect(page).toHaveTitle(/^Jarvis/)
})

// Por último: deixa um salário cadastrado, que mudaria a previsão dos outros testes.
test('salário: do bruto ao líquido, com horas extras e o valor real', async ({ page }) => {
  await login(page)
  await open(page, 'Dinheiro')
  await page.getByRole('link', { name: /^Salário/ }).click()
  await page.getByLabel('Salário bruto (R$)').fill('8.000,00')
  await page.getByLabel('Horas por semana').selectOption('40')
  await page.getByLabel('Quantos %').fill('5')
  await page.getByRole('button', { name: 'Salvar' }).click()

  const count = page.getByRole('list', { name: 'A conta' })
  await expect(count.getByRole('listitem').filter({ hasText: 'INSS' })).toContainText('-R$ 921,51')
  await expect(count.getByRole('listitem').filter({ hasText: 'Líquido estimado' })).toContainText('R$ 5.750,64')

  // As horas a mais entram na conta; o valor real fica ao lado da estimativa.
  await page.getByLabel('Horas esperadas').fill('160')
  await page.getByLabel('Horas feitas').fill('170:30')
  await page.getByRole('button', { name: 'Salvar o mês' }).click()
  await expect(count).toContainText('Hora extra, 10h30 com 50%')
  await expect(count).toContainText('R$ 630,00')
  await expect(page.getByLabel('Horas feitas')).toHaveValue('170:30')
  await page.getByLabel('Valor real (R$)').fill('6.100,00')
  await page.getByRole('button', { name: 'Salvar o mês' }).click()
  await expect(page.getByText('Caiu na conta')).toBeVisible()
  await expect(page.getByRole('list', { name: 'Valores reais' })).toContainText('R$ 6.100,00')

  // A previsão de Dinheiro só muda com um toque.
  await page.getByLabel('Dia que cai').fill('5')
  await page.getByRole('button', { name: 'Criar a receita fixa' }).click()
  await expect(page.getByRole('region', { name: 'Em Dinheiro' })).toHaveCount(0)
  await page.getByRole('button', { name: 'Editar' }).click()
  await page.getByLabel('Salário bruto (R$)').fill('9.000,00')
  await page.getByRole('dialog').getByRole('button', { name: 'Salvar' }).click()
  await expect(page.getByRole('dialog')).toBeHidden()
  await page.getByRole('button', { name: /^Usar R\$ .* na previsão$/ }).click()
  await expect(page.getByRole('region', { name: 'Em Dinheiro' })).toHaveCount(0)
})

test('receita: o salário é configurado no cadastro e continua sendo uma só', async ({ page }) => {
  await login(page)
  await open(page, 'Dinheiro')
  const sheet = page.getByRole('dialog')
  const fromReceita = async (gross: string, net: string) => {
    await page.getByRole('button', { name: 'Lançar' }).click()
    await sheet.getByRole('radio', { name: 'Receita' }).click()
    await sheet.getByRole('button', { name: 'Configurar' }).click()
    await sheet.getByLabel('Salário bruto (R$)').fill(gross)
    await sheet.getByLabel('Horas por semana').selectOption('40')
    await sheet.getByLabel('Quantos %').fill('5')
    await sheet.getByLabel('Dia do mês').fill('5')
    await expect(sheet.getByText(net)).toBeVisible() // o líquido, antes de salvar
    await sheet.getByRole('button', { name: 'Salvar' }).click()
    await expect(sheet).toBeHidden()
  }
  const incomes = async () => {
    const next = saoPauloDate(-32).slice(0, 7) // no mês que vem ela já vale, qualquer que seja o dia
    const answer = await page.request.post('/api/planejamento/panorama', { data: { month: next } })
    return (await answer.json()).data.bills.filter((b: { kind: string }) => b.kind === 'income').map((b: { amount_cents: number }) => b.amount_cents)
  }
  await fromReceita('8.000,00', 'R$ 5.750,64')
  expect(await incomes()).toEqual([575064])
  await fromReceita('2.000,00', 'R$ 1.744,31')
  expect(await incomes()).toEqual([174431])

  // Na conta fixa, o mesmo formulário abre com o que está guardado; desmarcado, vale o valor digitado.
  await page.getByRole('button', { name: 'Nova conta fixa' }).click()
  await sheet.getByLabel('Tipo').selectOption('income')
  await sheet.getByLabel('É meu salário: calcular do bruto').click()
  await expect(sheet.getByLabel('Salário bruto (R$)')).toHaveValue('2000,00')
  await expect(sheet.getByText(/Você já tem a receita “Salário”/)).toBeVisible()
  await sheet.getByLabel('É meu salário: calcular do bruto').click()
  await expect(sheet.getByLabel('Valor (R$)')).toBeVisible()
})

test('cópia de segurança: pede a senha duas vezes e baixa um arquivo cifrado', async ({ page }) => {
  await login(page)
  await open(page, 'Cópia de segurança')

  const prepare = page.getByRole('button', { name: 'Preparar a cópia' })
  await page.getByLabel('Senha da cópia').fill('uma frase bem comprida')
  await page.getByLabel('Repita a senha').fill('uma frase bem diferente')
  await expect(page.getByRole('alert')).toHaveText('As senhas não são iguais.')
  await expect(prepare).toBeDisabled()
  await page.getByLabel('Repita a senha').fill('uma frase bem comprida')
  await prepare.click()
  await expect(page.getByRole('status')).toContainText('A cópia está pronta')

  const download = page.waitForEvent('download')
  await page.getByRole('button', { name: 'Salvar o arquivo' }).click()
  const file = await download
  expect(file.suggestedFilename()).toMatch(/^jarvis-\d{4}-\d{2}-\d{2}-\d{6}\.jarvis$/)
  const content = await readFile(await file.path())
  expect(content.subarray(0, 6).toString()).toBe('JARVIS')
  expect(content.includes('SQLite format')).toBe(false)
  await expect(page.getByRole('status')).toContainText('Entregue')
})

/** Um PDF de verdade, desenhado pelo próprio navegador do teste. */
async function pdfOf(page: Page, name: string, html: string) {
  const blank = await page.context().newPage()
  await blank.setContent(html)
  const buffer = await blank.pdf()
  await blank.close()
  return { name, mimeType: 'application/pdf', buffer }
}

test('PDF: o holerite preenche o salário, com a conta conferida', async ({ page }) => {
  await login(page)
  const file = await pdfOf(
    page,
    'holerite.pdf',
    `<h3>Demonstrativo de Pagamento de Salário 11/2026</h3><p>Salário base 6.500,00</p>
     <table><tr><td>Salário mensal</td><td>6.500,00</td></tr><tr><td>INSS</td><td>718,42</td></tr><tr><td>IRRF</td><td>561,20</td></tr>
     <tr><td>Previdência privada</td><td>325,00</td></tr></table><p>Total 6.500,00</p><p>Descontos 1.604,62</p><p>Líquido a receber 4.895,38</p>`,
  )
  await page.getByLabel('Arquivo para o Jarvis').setInputFiles(file)
  await expect(page).toHaveURL(/\/salario$/)
  const sheet = page.getByRole('dialog')
  await expect(sheet.getByText('As linhas somam o líquido do holerite.')).toBeVisible()
  await expect(sheet.getByLabel('Salário bruto (R$)')).toHaveValue('6500,00')
  await expect(sheet.getByLabel('Horas por semana')).toHaveValue('40')
  await expect(sheet.getByLabel('Quantos %')).toHaveValue('5')
  await expect(sheet.getByLabel('Mês do holerite')).toHaveValue('2026-11')
  await expect(sheet.getByLabel(/Anotar que caíram R\$ 4\.895,38/)).toBeChecked()
  await sheet.getByRole('button', { name: 'Guardar o salário' }).click()
  await expect(sheet).toBeHidden()
  await expect(page.getByLabel('Valor real (R$)')).toHaveValue('4895,38')
})

test('PDF: a fatura com senha abre, e o total escrito nela é conferido', async ({ page }) => {
  await login(page)
  await page.goto('/faturas')
  await page.getByLabel('Arquivo da fatura').setInputFiles(join(import.meta.dirname, 'fatura-com-senha.pdf'))
  await page.getByLabel('Senha do PDF').fill('00000')
  await page.getByRole('button', { name: 'Abrir', exact: true }).click()
  await expect(page.getByRole('alert')).toHaveText('A senha deste PDF não é essa.')
  await page.getByLabel('Senha do PDF').fill('12345')
  await page.getByRole('button', { name: 'Abrir', exact: true }).click()
  const sheet = page.getByRole('dialog')
  await expect(sheet.getByText('Confere com o total escrito na fatura.')).toBeVisible()
  await expect(sheet.getByLabel('Vencimento', { exact: true })).toHaveValue('2027-01-20')
  await sheet.getByLabel('Cartão').fill('Cartão do PDF')
  await sheet.getByRole('button', { name: 'Gravar a fatura' }).click()
  await expect(sheet).toBeHidden()
  await expect(page.getByText('Quitanda do Teste')).toBeVisible()
  await page.getByRole('button', { name: 'Apagar esta fatura' }).click()
  await page.getByRole('alertdialog').getByRole('button', { name: /Apagar/ }).click()
  await expect(page.getByText('Quitanda do Teste')).toBeHidden()
})

test('PDF: o comprovante vira o rascunho de um lançamento', async ({ page }) => {
  await login(page)
  const file = await pdfOf(page, 'pix.pdf', '<h2>Comprovante de Pix</h2><p>Valor R$ 47,80</p><p>Padaria do Sol</p><p>ID da transação: E0001</p>')
  await page.getByLabel('Arquivo para o Jarvis').setInputFiles(file)
  await expect(page).toHaveURL(/\/financas$/)
  const sheet = page.getByRole('dialog')
  await expect(sheet.getByLabel('Valor (R$)')).toHaveValue('47,80')
  await expect(sheet.getByAltText('Comprovante enviado')).toBeVisible()
})

test('metas: junta dinheiro, põe um passo que vira tarefa e conclui', async ({ page }) => {
  const title = `Viagem ${Date.now()}`
  await login(page)
  await page.goto('/metas')
  await page.getByRole('button', { name: 'Nova meta' }).click()
  const sheet = page.getByRole('dialog')
  await sheet.getByLabel('Nome').fill(title)
  await sheet.getByLabel('Quanto juntar (R$)').fill('1.000')
  await sheet.getByLabel('Já tenho (R$)').fill('200')
  await sheet.getByRole('button', { name: 'Salvar' }).click()
  await expect(sheet).toBeHidden()

  const card = page.getByRole('button', { name: new RegExp(title) })
  await expect(card).toContainText('R$ 200,00 de R$ 1.000,00')
  await card.click()
  await sheet.getByLabel('Quanto somou (R$)').fill('300')
  await sheet.getByRole('button', { name: 'Anotar', exact: true }).click()
  await expect(sheet.getByText('R$ 500,00 de R$ 1.000,00')).toBeVisible()

  await sheet.getByLabel('Novo passo').fill(`Passagem ${title}`)
  await sheet.getByRole('button', { name: 'Pôr', exact: true }).click()
  await sheet.getByRole('checkbox', { name: `Concluir “Passagem ${title}”` }).click()
  await expect(sheet.getByRole('checkbox', { name: `Reabrir “Passagem ${title}”` })).toBeVisible()

  await sheet.getByText('O que você anotou').click()
  await sheet.getByRole('button', { name: 'Apagar R$ 300,00' }).click()
  await expect(sheet.getByText('R$ 200,00 de R$ 1.000,00')).toBeVisible()
  await sheet.getByRole('button', { name: 'Dar por concluída' }).click()
  await expect(sheet).toBeHidden()
  await expect(card).toBeHidden()
  await page.getByText(/^Concluídas/).click()
  await card.click()
  await sheet.getByRole('button', { name: 'Apagar', exact: true }).click()
  await page.getByRole('alertdialog').getByRole('button', { name: /Apagar/ }).click()
  await expect(card).toBeHidden()
})

test('evolução: uma tarefa concluída entra no gráfico, por semana e por mês, e as setas andam no tempo', async ({ page }) => {
  const title = `Trocar a lâmpada ${Date.now()}`
  await login(page)
  await open(page, 'Tarefas')
  await page.getByLabel('Nova tarefa').fill(title)
  await page.keyboard.press('Enter')
  await page.getByRole('checkbox', { name: `Concluir “${title}”` }).click()
  await expect(page.getByRole('checkbox', { name: `Concluir “${title}”` })).toBeHidden()

  await page.goto('/evolucao')
  await expect(page.getByRole('heading', { name: 'Evolução', level: 1 })).toBeVisible()
  const chart = page.getByRole('figure', { name: 'Tarefas concluídas' })
  await expect(chart.getByText(/^\d+ tarefas?$/).first()).toBeVisible()
  await expect(chart.getByText(/ainda em andamento/)).toBeVisible()

  // Antes do primeiro registro não há valor: a tela diz isso, em vez de mostrar zero.
  await chart.getByRole('slider').focus()
  await page.keyboard.press('Home')
  await expect(chart.getByText('sem registro')).toBeVisible()
  await expect(chart.getByRole('slider')).toHaveAttribute('aria-valuetext', /sem registro/)

  await page.getByRole('radio', { name: '12 meses' }).click()
  await page.keyboard.press('Tab')
  await chart.getByText('Ver os números').click()
  await expect(chart.getByRole('rowheader', { name: / de 20\d\d$/ }).first()).toBeVisible()
})

test('atividade: o que mudou aparece, e sair de todos os aparelhos pede a senha de novo', async ({ page }) => {
  const title = `Regar a planta ${Date.now()}`
  await login(page)
  await open(page, 'Tarefas')
  await page.getByLabel('Nova tarefa').fill(title)
  await page.keyboard.press('Enter')
  await expect(page.getByRole('checkbox', { name: `Concluir “${title}”` })).toBeEnabled()
  await page.goto('/atividade')
  await expect(page.getByRole('heading', { name: 'Atividade', level: 1 })).toBeVisible()
  await expect(page.getByRole('listitem').filter({ hasText: title })).toHaveCount(1)
  await page.getByRole('button', { name: 'Sair de todos os aparelhos' }).click()
  await page.getByRole('alertdialog').getByRole('button', { name: 'Sair de todos os aparelhos' }).click()
  await expect(page).toHaveURL(/\/login$/)
})
