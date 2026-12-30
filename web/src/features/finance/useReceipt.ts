import { useMutation } from '@tanstack/react-query'
import { readReceipt } from '@/api/client'
import { shrink, type Photo } from '@/lib/photo'

/** Lê um comprovante com a IA do próprio computador. A foto aparece antes da resposta; se veio de lado, é girada. */
export function useReceipt(onPhoto: (photo: Photo) => void) {
  return useMutation({
    mutationFn: async (file: File) => {
      for (let turns = 0; ; turns++) {
        const photo = await shrink(file, turns)
        onPhoto(photo)
        const receipt = await readReceipt(photo.blob)
        if (!receipt.sideways || turns === 3) return receipt
      }
    },
  })
}
