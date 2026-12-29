import { describe, expect, it, vi } from 'vitest'
import type { Turn, Working } from '@/api/client'
import { openQuestions, recoverAnswer } from './open'

const working = (turn_id: number, text: string): Working => ({ turn_id, text, steps: [], stopping: false })
const turn = (id: number, user_text: string): Turn => ({ id, user_text, reply: 'Pronto.', actions: [], proposals: [], created_at: '2026-12-29T12:00:00Z' })

const wait = () => Promise.resolve()

describe('openQuestions', () => {
  it('junta a pergunta desta tela com o andamento dela', () => {
    expect(openQuestions(['oi', 'e amanhã?'], [working(7, 'oi')], [])).toEqual([
      { key: 'minha-0', text: 'oi', working: working(7, 'oi') },
      { key: 'minha-1', text: 'e amanhã?', working: undefined },
    ])
  })

  it('mostra a de outro aparelho, e só uma vez cada', () => {
    const open = openQuestions(['oi'], [working(7, 'oi'), working(8, 'oi')], [])
    expect(open.map((q) => q.working?.turn_id)).toEqual([8, 7])
  })

  it('some assim que a resposta entra na conversa', () => {
    expect(openQuestions([], [working(7, 'oi')], [7])).toEqual([])
  })
})

describe('recoverAnswer', () => {
  it('espera o Jarvis terminar e acha a resposta', async () => {
    const steps = [[working(7, 'oi')], [working(7, 'oi')], []]
    const found = await recoverAnswer('oi', 6, { working: async () => steps.shift()!, turns: async () => [turn(3, 'oi'), turn(7, 'oi')], wait })
    expect(found?.id).toBe(7)
    expect(steps).toEqual([])
  })

  it('não confunde com a mesma pergunta feita antes', async () => {
    expect(await recoverAnswer('oi', 6, { working: async () => [], turns: async () => [turn(3, 'oi')], wait })).toBeNull()
  })

  it('desiste depois de três tentativas sem rede', async () => {
    const offline = vi.fn<() => Promise<Working[]>>(() => Promise.reject(new Error('sem rede')))
    expect(await recoverAnswer('oi', 6, { working: offline, turns: async () => [], wait })).toBeNull()
    expect(offline).toHaveBeenCalledTimes(3)
  })
})
