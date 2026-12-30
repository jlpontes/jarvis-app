import type { components, paths } from './schema'

type Schemas = components['schemas']
export type Health = Schemas['Health']
export type Task = Schemas['Task']
export type Priority = Schemas['Priority']
export type Transaction = Schemas['Transaction']
export type TransactionKind = Schemas['Kind']
export type MonthSummary = Schemas['MonthSummary']
export type Spending = Schemas['Found']
export type MonthReport = Schemas['MonthReport']
export type Agenda = Schemas['Agenda']
export type AgendaEvent = Schemas['Event']
export type Attendance = Schemas['Attendance']
export type Holiday = Schemas['Holiday']
export type Note = Schemas['Note']
export type Fact = Schemas['Fact']
export type NoteKind = Schemas['NoteKind']
export type Overview = Schemas['Overview']
export type Budget = Schemas['Budget']
export type Bill = Schemas['Bill']
export type Receipt = Schemas['Receipt']
export type Payslip = Schemas['Payslip']
export type DocumentKind = Schemas['DocumentKind']
export type Freedom = Schemas['Freedom']
export type NoticeSettings = Schemas['NoticeSettings']
export type Notice = Schemas['Notice']
export type DayPlan = Schemas['DayPlan']
export type DayItem = Schemas['DayItem']
export type Slot = Schemas['Slot']
export type Focus = Schemas['Focus']
export type Outlook = Schemas['Outlook']
export type Level = Schemas['Level']
export type Unit = Schemas['Unit']
export type Week = Schemas['Week']
export type Habit = Schemas['Habit']
export type Mode = Schemas['Mode']
export type ModeItem = Schemas['ModeItem']
export type RoutineRule = Schemas['Rule']
export type RoutineConfig = Schemas['RoutineConfig']
export type Rituals = Schemas['Rituals']
export type WeekReview = Schemas['WeekReview']
export type PastReview = Schemas['PastReview']
export type Training = Schemas['Training']
export type CardsOverview = Schemas['CardsOverview']
export type CardPreview = Schemas['CardPreview']
export type CardItem = Schemas['CardItem']
export type AccountLine = Schemas['AccountLine']
export type AccountPreview = Schemas['AccountPreview']
export type AccountImport = Schemas['AccountImport']
export type Statement = Schemas['Statement']
export type MerchantTotal = Schemas['MerchantTotal']
export type Insight = Schemas['Insight']
export type Portfolio = Schemas['Portfolio']
export type Investment = Schemas['Investment']
export type YieldItem = Schemas['YieldItem']
export type YieldReport = Schemas['YieldReport']
export type Payroll = Schemas['Payroll']
export type Paycheck = Schemas['Paycheck']
export type PayrollTerms = Schemas['Terms']
export type Series = Schemas['Series']
export type ChartPoint = Schemas['ChartPoint']
export type ChartUnit = Schemas['ChartUnit']
export type Period = Schemas['Period']
export type Goal = Schemas['Goal']
export type GoalMeasure = Schemas['Measure']
export type Hit = Schemas['Hit']
export type HitKind = Schemas['HitKind']
export type SetupStep = Schemas['Step']
export type Suggestion = Schemas['Suggestion']
export type Turn = Schemas['Turn']
export type Activity = Schemas['Activity']
export type Block = Schemas['Block']
export type Proposal = Schemas['Proposal']
export type ActionDone = Schemas['ActionDone']
export type Working = Schemas['Working']
export type AssistantState = Schemas['AssistantState']

/** Erro de chamada à API, com uma mensagem pronta para mostrar à pessoa. */
export class ApiError extends Error {
  readonly status: number | null

  constructor(message: string, status: number | null) {
    super(message)
    this.name = 'ApiError'
    this.status = status
  }

  /** O Jarvis não respondeu: sem rede, ou desligado. */
  get unreachable(): boolean {
    return this.status === null || GATEWAY_ERRORS.has(this.status)
  }
}

const UNREACHABLE = 'Não consegui falar com o Jarvis. O computador dele está ligado?'
// 502/503/504 vêm de um proxy (o do Vite em dev, ou outro na frente da API) quando a API está fora.
const GATEWAY_ERRORS = new Set([502, 503, 504])

type Fetch = typeof fetch

/** Chamado em toda resposta 401 (sessão expirou): o app volta para o login. */
let onUnauthorized: () => void = () => {}
export function setUnauthorizedHandler(handler: () => void): void {
  onUnauthorized = handler
}

async function request(
  path: string,
  init: RequestInit,
  fetchImpl: Fetch,
): Promise<{ status: number; body: unknown }> {
  let response: Response
  try {
    response = await fetchImpl(path, {
      ...init,
      credentials: 'same-origin',
      headers: { accept: 'application/json', ...(init.body && { 'content-type': init.body instanceof Blob ? init.body.type : 'application/json' }) },
    })
  } catch {
    throw new ApiError(UNREACHABLE, null)
  }
  if (GATEWAY_ERRORS.has(response.status)) {
    throw new ApiError(UNREACHABLE, response.status)
  }
  let body: unknown = null
  try {
    body = await response.json()
  } catch {
    // corpo vazio ou não-JSON: tratado abaixo pelo status
  }
  if (!response.ok) {
    // Senha errada no login também é 401, mas não é "sessão expirou".
    if (response.status === 401 && path !== '/api/login' && path !== '/api/me') onUnauthorized()
    throw new ApiError(messageOf(body) ?? `A API respondeu com erro ${response.status}.`, response.status)
  }
  return { status: response.status, body }
}

function messageOf(body: unknown): string | null {
  if (typeof body === 'object' && body !== null && 'message' in body) {
    const { message } = body as { message: unknown }
    if (typeof message === 'string' && message) return message
  }
  return null
}

export async function getHealth(fetchImpl: Fetch = fetch): Promise<Health> {
  const { body } = await request('/api/health', { method: 'GET' }, fetchImpl)
  return body as Health
}

// --- Ações dos módulos: POST /api/{modulo}/{acao}, tipado a partir do schema gerado. ---

/** Caminhos de ação, como "/api/tarefas/add" (os de sessão não têm a segunda barra). */
type ActionPath = {
  [P in Extract<keyof paths, `/api/${string}/${string}`>]: paths[P] extends { post: object } ? P : never
}[Extract<keyof paths, `/api/${string}/${string}`>]
type Op<P extends ActionPath> = paths[P]['post']
export type ActionArgs<P extends ActionPath> = Op<P> extends {
  requestBody: { content: { 'application/json': infer B } }
}
  ? B
  : never
type ActionResponse<P extends ActionPath> = Op<P>['responses'][200]['content']['application/json']
export type ActionData<P extends ActionPath> = NonNullable<ActionResponse<P>['data']>

export type ActionResult<P extends ActionPath> = { message: string; data: ActionData<P> }

/** Chama uma ação. Devolve `message` (para pessoas) e `data` (para o app). */
export async function call<P extends ActionPath>(
  path: P,
  args: ActionArgs<P>,
  fetchImpl: Fetch = fetch,
): Promise<ActionResult<P>> {
  const { body } = await request(path, { method: 'POST', body: JSON.stringify(args) }, fetchImpl)
  const response = body as ActionResponse<P>
  return { message: response.message, data: response.data as ActionData<P> }
}

// --- Assistente ---

export async function getAssistant(fetchImpl: Fetch = fetch): Promise<AssistantState> {
  const { body } = await request('/api/assistant', { method: 'GET' }, fetchImpl)
  return (body as { data: AssistantState }).data
}

/** Pergunta ao Jarvis. Pode levar alguns segundos: a IA roda no próprio computador. */
export async function ask(text: string, spoken = false, fetchImpl: Fetch = fetch): Promise<Turn> {
  const args: Schemas['AskArgs'] = { text, spoken }
  const { body } = await request('/api/assistant', { method: 'POST', body: JSON.stringify(args) }, fetchImpl)
  return (body as { data: Turn }).data
}

/** O que o Jarvis está respondendo agora, mesmo pedido de outro aparelho. */
export async function getWorking(fetchImpl: Fetch = fetch): Promise<Working[]> {
  const { body } = await request('/api/assistant/working', { method: 'GET' }, fetchImpl)
  return (body as { data: Working[] }).data
}

export async function stopAnswer(turn_id: number, fetchImpl: Fetch = fetch): Promise<void> {
  const args: Schemas['StopArgs'] = { turn_id }
  await request('/api/assistant/stop', { method: 'POST', body: JSON.stringify(args) }, fetchImpl)
}

export async function clearAssistant(fetchImpl: Fetch = fetch): Promise<void> {
  await request('/api/assistant/clear', { method: 'POST' }, fetchImpl)
}

// --- Cópia de segurança ---

/** O banco inteiro, cifrado com a senha que a pessoa escolheu. O servidor não guarda a senha. */
export async function getCopy(password: string, fetchImpl: Fetch = fetch): Promise<File> {
  const args: Schemas['CopyArgs'] = { password }
  let response: Response
  try {
    response = await fetchImpl('/api/copy', {
      method: 'POST',
      credentials: 'same-origin',
      headers: { 'content-type': 'application/json' },
      body: JSON.stringify(args),
    })
  } catch {
    throw new ApiError(UNREACHABLE, null)
  }
  if (!response.ok) {
    if (response.status === 401) onUnauthorized()
    const body: unknown = await response.json().catch(() => null)
    throw new ApiError(messageOf(body) ?? UNREACHABLE, response.status)
  }
  const name = /filename="([^"]+)"/.exec(response.headers.get('content-disposition') ?? '')?.[1] ?? 'copia.jarvis'
  return new File([await response.blob()], name, { type: 'application/octet-stream' })
}

// --- Voz ---

/** O microfone abriu: o servidor já vai carregando os modelos. */
export async function prepareVoice(fetchImpl: Fetch = fetch): Promise<void> {
  await request('/api/voice/prepare', { method: 'POST' }, fetchImpl)
}

/** Fala → texto, no próprio computador. Texto vazio = nenhuma fala no áudio. */
export async function transcribe(audio: Blob, fetchImpl: Fetch = fetch): Promise<string> {
  const { body } = await request('/api/voice/transcribe', { method: 'POST', body: audio }, fetchImpl)
  return (body as { data: Schemas['Transcript'] }).data.text
}

/** Um comprovante em foto → rascunho de lançamento. Nada é gravado. */
export async function readReceipt(image: Blob, fetchImpl: Fetch = fetch): Promise<Receipt> {
  const { body } = await request('/api/assistant/receipt', { method: 'POST', body: image }, fetchImpl)
  return (body as { data: Receipt }).data
}

/** Um holerite em PDF ou foto → rascunho do salário. Nada é gravado. */
export async function readPayslip(file: Blob, fetchImpl: Fetch = fetch): Promise<Payslip> {
  const { body } = await request('/api/assistant/payslip', { method: 'POST', body: file }, fetchImpl)
  return (body as { data: Payslip }).data
}

// --- Sessão ---

export async function login(password: string, fetchImpl: Fetch = fetch): Promise<void> {
  const args: Schemas['LoginArgs'] = { password }
  await request('/api/login', { method: 'POST', body: JSON.stringify(args) }, fetchImpl)
}

export async function logout(fetchImpl: Fetch = fetch): Promise<void> {
  await request('/api/logout', { method: 'POST' }, fetchImpl)
}

/** Encerra a sessão em todos os aparelhos, inclusive neste. */
export async function logoutAll(fetchImpl: Fetch = fetch): Promise<void> {
  await request('/api/logout/all', { method: 'POST' }, fetchImpl)
}

/** `true` se há sessão válida, `false` se a API respondeu 401. Outros erros sobem. */
export async function isLoggedIn(fetchImpl: Fetch = fetch): Promise<boolean> {
  try {
    await request('/api/me', { method: 'GET' }, fetchImpl)
    return true
  } catch (error) {
    if (error instanceof ApiError && error.status === 401) return false
    throw error
  }
}
