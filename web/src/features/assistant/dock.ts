import { createContext, useContext } from 'react'

/** O que a caixa de falar sabe fazer, para os atalhos funcionarem de qualquer tela. */
export type AskHandle = { focus: () => void; talk: () => void; busy: () => boolean }

/** `write` abre com o cursor na caixa; `talk` já abre ouvindo; `read` só mostra a conversa. */
export type Intent = 'read' | 'write' | 'talk'

export type Dock = {
  open: boolean
  show: (intent?: Intent) => void
  hide: () => void
  /** O que a pessoa está escrevendo. É um só: segue da primeira tela para a conversa. */
  draft: string
  setDraft: (draft: string | ((current: string) => string)) => void
  /** A caixa que está na tela agora. Só existe uma por vez. */
  register: (handle: AskHandle) => () => void
  /** A intenção de quem abriu, entregue uma vez só. */
  takeIntent: () => Intent
}

const none = () => {}
export const DockContext = createContext<Dock>({
  open: false,
  show: none,
  hide: none,
  draft: '',
  setDraft: none,
  register: () => none,
  takeIntent: () => 'read',
})

export const useDock = () => useContext(DockContext)
