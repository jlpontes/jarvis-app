import { useSyncExternalStore } from 'react'

/** Claro, escuro ou o do aparelho. Fica neste aparelho; public/theme.js aplica antes de a tela aparecer. */
export type Theme = 'system' | 'light' | 'dark'

const STORAGE = 'jarvis:tema'
/** O fundo de cada tema, como no index.html: pinta a barra do navegador. */
const BAR = { light: '#fbfaf8', dark: '#110f0d' }

const listeners = new Set<() => void>()
const subscribe = (listener: () => void) => {
  listeners.add(listener)
  return () => listeners.delete(listener)
}

function current(): Theme {
  const chosen = document.documentElement.dataset.theme
  return chosen === 'light' || chosen === 'dark' ? chosen : 'system'
}

/** Cada <meta theme-color> vale para um modo do aparelho; com tema escolhido, os dois ficam iguais. */
function paintBar(theme: Theme) {
  for (const meta of document.querySelectorAll<HTMLMetaElement>('meta[name="theme-color"]')) {
    const mode = meta.media.includes('dark') ? 'dark' : 'light'
    meta.content = BAR[theme === 'system' ? mode : theme]
  }
}

export function startTheme(): void {
  paintBar(current())
}

export function setTheme(theme: Theme): void {
  if (theme === 'system') delete document.documentElement.dataset.theme
  else document.documentElement.dataset.theme = theme
  try {
    if (theme === 'system') localStorage.removeItem(STORAGE)
    else localStorage.setItem(STORAGE, theme)
  } catch {
    // sem armazenamento, vale só até recarregar
  }
  paintBar(theme)
  listeners.forEach((listener) => listener())
}

export function useTheme(): Theme {
  return useSyncExternalStore(subscribe, current)
}
