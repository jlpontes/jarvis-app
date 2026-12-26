import { keepPreviousData, useQuery } from '@tanstack/react-query'
import { call } from '@/api/client'

/** Sob "financas": um lançamento ou um limite novo muda o fechamento. */
export function useMonth(month: string) {
  return useQuery({
    queryKey: ['financas', 'mes', month],
    queryFn: async () => (await call('/api/mes/resumo', { month })).data,
    placeholderData: keepPreviousData,
  })
}
