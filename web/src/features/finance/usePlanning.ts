import { useQuery } from '@tanstack/react-query'
import { call, type ActionArgs } from '@/api/client'
import { useFinanceMutation } from './useFinance'

// Sob "financas": um lançamento novo muda orçamentos e contas, e vice-versa.
export function useOverview(month: string) {
  return useQuery({
    queryKey: ['financas', 'panorama', month],
    queryFn: async () => (await call('/api/planejamento/panorama', { month })).data,
  })
}

export function useOpenBills() {
  return useQuery({
    queryKey: ['financas', 'em_aberto'],
    queryFn: async () => (await call('/api/planejamento/em_aberto', {})).data,
  })
}

type PlanningPath =
  | '/api/planejamento/pagar_conta'
  | '/api/planejamento/ligar_pagamento'
  | '/api/planejamento/desfazer_pagamento'
  | '/api/planejamento/nova_conta'
  | '/api/planejamento/editar_conta'
  | '/api/planejamento/mudar_conta'
  | '/api/planejamento/encerrar_conta'
  | '/api/planejamento/definir_orcamento'
  | '/api/planejamento/atualizar_liberdade'

export function usePlanning<P extends PlanningPath>(path: P) {
  return useFinanceMutation((args: ActionArgs<P>) => call(path, args))
}
