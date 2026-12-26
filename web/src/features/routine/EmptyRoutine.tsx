import { Link } from 'react-router'
import { EmptyState } from '@/components/StatusViews'

export function EmptyRoutine({ mode }: { mode: string }) {
  return (
    <EmptyState title={`O modo ${mode} ainda está vazio.`}>
      <Link to="/comecar" className="font-medium text-primary underline-offset-4 hover:underline">
        Monte sua rotina em um minuto
      </Link>
    </EmptyState>
  )
}
