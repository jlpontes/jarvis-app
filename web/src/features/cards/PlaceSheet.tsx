import { useState, type FormEvent } from 'react'
import type { MerchantTotal } from '@/api/client'
import { FormSheet } from '@/components/FormSheet'
import { Button } from '@/components/ui/button'
import { Input } from '@/components/ui/input'
import { Label } from '@/components/ui/label'
import { useCategories } from '@/features/finance/useFinance'
import { useClassify } from './useCards'

type Props = { place: MerchantTotal | null; onClose: () => void }

/** Ensina ao Jarvis o que é um lugar. Vale para as faturas que já vieram e para as próximas. */
export function PlaceSheet({ place, onClose }: Props) {
  return (
    <FormSheet open={place !== null} onClose={onClose} title={place?.name ?? ''} description="Vale para todas as faturas, inclusive as próximas.">
      {place && <PlaceForm key={place.merchant} place={place} onClose={onClose} />}
    </FormSheet>
  )
}

function PlaceForm({ place, onClose }: { place: MerchantTotal; onClose: () => void }) {
  const counts = place.kind === 'purchase'
  const [category, setCategory] = useState(counts ? place.category : '')
  const categories = useCategories()
  const classify = useClassify()
  const send = (value: string | null) => classify.mutate({ merchant: place.merchant, category: value }, { onSuccess: onClose })
  return (
    <form
      onSubmit={(event: FormEvent) => {
        event.preventDefault()
        send(category.trim())
      }}
      className="flex flex-col gap-5"
    >
      <div className="flex flex-col gap-2">
        <Label htmlFor="place-category">Categoria</Label>
        <Input
          id="place-category"
          list="place-categories"
          autoComplete="off"
          value={category}
          maxLength={40}
          required
          onChange={(e) => setCategory(e.target.value)}
          className="h-11"
        />
        <datalist id="place-categories">
          {categories.data?.map((name) => <option key={name} value={name}>{name}</option>)}
        </datalist>
      </div>
      <div className="flex flex-col-reverse gap-2 sm:flex-row sm:justify-between">
        {place.kind !== 'aside' && (
          <Button type="button" variant="outline" className="h-11 sm:h-10" disabled={classify.isPending} onClick={() => send(null)}>
            Não é gasto meu
          </Button>
        )}
        <Button type="submit" className="h-11 sm:ml-auto sm:h-10 sm:px-6" disabled={classify.isPending || !category.trim()}>
          {counts ? 'Salvar' : 'Contar como gasto'}
        </Button>
      </div>
    </form>
  )
}
