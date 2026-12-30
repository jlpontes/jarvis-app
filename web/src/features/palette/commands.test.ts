import { describe, expect, it } from 'vitest'
import type { Hit } from '@/api/client'
import { ACTIONS, PAGES, hitLink, matchCommands, notAmong } from './commands'

const labels = (text: string) => matchCommands([...ACTIONS, ...PAGES], text).map((c) => c.label)

describe('matchCommands', () => {
  it('ignora acento e aceita só o começo das palavras', () => {
    expect(labels('financas')).toEqual(['Dinheiro'])
    expect(labels('rev sem')).toEqual(['Revisão da semana'])
  })
  it('põe quem casa no nome antes de quem casa num sinônimo', () => {
    expect(labels('agenda')).toEqual(['Agenda', 'Marcar compromisso'])
  })
  it('com duas letras, só pelo nome', () => {
    expect(labels('cd')).toEqual([])
    expect(labels('des')).toEqual(['Lançar gasto ou receita'])
  })
  it('não atrapalha uma frase para o Jarvis', () => {
    expect(labels('gastei 30 no almoço')).toEqual([])
    expect(labels('como está meu dia?')).toEqual([])
  })
  it('sem texto, mostra tudo', () => {
    expect(labels(' ')).toHaveLength(ACTIONS.length + PAGES.length)
  })
})

describe('notAmong', () => {
  const day = { id: null, kind: 'day', title: 'Dormi mal', date: '2026-11-20' } as Hit
  it('tira o que já apareceu pelas palavras', () => {
    const other = { ...day, date: '2026-11-21' }
    expect(notAmong([day, other], [{ ...day, title: '…mal' }])).toEqual([other])
    expect(notAmong([{ ...day, kind: 'week' }], [day])).toHaveLength(1)
  })
})

describe('hitLink', () => {
  const hit = { id: 7, title: 'Índice & busca', date: '2026-11-20' } as Hit
  it('abre cada achado no lugar dele', () => {
    expect(hitLink({ ...hit, kind: 'task' })).toBe('/tarefas?abrir=7')
    expect(hitLink({ ...hit, kind: 'money' })).toBe('/financas?mes=2026-11&abrir=7')
    expect(hitLink({ ...hit, kind: 'event', id: null })).toBe('/agenda?dia=2026-11-20')
    expect(hitLink({ ...hit, kind: 'day', id: null })).toBe('/revisao?semana=2026-11-20')
  })
  it('protege o que tem símbolo no texto', () => {
    const link = new URLSearchParams(hitLink({ ...hit, kind: 'note' }).split('?')[1])
    expect(link.get('texto')).toBe('Índice & busca')
  })
})
