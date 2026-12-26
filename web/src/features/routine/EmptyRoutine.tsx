import { Link } from 'react-router'
import { EmptyState } from '@/components/StatusViews'

export function EmptyRoutine({ mode }: { mode: string }) {
  return (
    <EmptyState title={`O modo ${mode} ainda está vazio.`}>
      <Link to="/rotina/ajustes" className="font-medium text-primary underline-offset-4 hover:underline">
        Monte sua rotina nos Ajustes
      </Link>
    </EmptyState>
  )
}
