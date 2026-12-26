import { useState } from 'react'

const KEY = 'jarvis.dia-fechado'

/** O dia já foi fechado neste aparelho? Guardado por data: amanhã começa aberto. */
export function useDayClosed(today: string): [boolean, (closed: boolean) => void] {
  const [day, setDay] = useState(() => localStorage.getItem(KEY))
  const setClosed = (closed: boolean) => {
    if (closed) localStorage.setItem(KEY, today)
    else localStorage.removeItem(KEY)
    setDay(closed ? today : null)
  }
  return [day === today, setClosed]
}
