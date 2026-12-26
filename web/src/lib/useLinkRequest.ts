import { useEffect, useEffectEvent } from 'react'
import { useSearchParams } from 'react-router'

/**
 * Um pedido que chega pelo endereço (`?abrir=12`, `?novo=1`). A tela atende uma vez e o endereço
 * volta ao normal: recarregar não abre de novo.
 */
export function useLinkRequest(handle: (params: URLSearchParams) => void): void {
  const [params, setParams] = useSearchParams()
  const onRequest = useEffectEvent(() => {
    handle(params)
    setParams({}, { replace: true })
  })
  const waiting = params.size > 0
  useEffect(() => {
    if (waiting) onRequest()
  }, [waiting])
}

const NUMBER = /^\d+$/

/** O número do item em `?abrir=`, ou null. */
export function askedId(params: URLSearchParams): number | null {
  const id = params.get('abrir') ?? ''
  return NUMBER.test(id) ? Number(id) : null
}
