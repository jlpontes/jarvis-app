import { describe, expect, it } from 'vitest'
import { PAGES } from '@/features/palette/commands'
import { MORE, sectionOf } from './nav'

describe('navegação', () => {
  it('toda tela pertence a uma parte do menu', () => {
    expect(sectionOf('/dia')).toBe('day')
    expect(sectionOf('/salario')).toBe('money')
    expect(sectionOf('/conversa')).toBe('talk')
    expect(sectionOf('/rotina/ajustes')).toBe('more')
  })

  it('nenhuma tela da paleta fica sem caminho pelo menu', () => {
    const inMore = new Set(MORE.flatMap((group) => group.pages.map((p) => p.to)))
    const lost = PAGES.filter((p) => sectionOf(p.to) === 'more' && !inMore.has(p.to)).map((p) => p.to)
    expect(lost).toEqual(['/rotina/ajustes']) // fica dentro de Rotina
  })
})
