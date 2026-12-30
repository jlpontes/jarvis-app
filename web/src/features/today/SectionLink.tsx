import { ChevronRight } from 'lucide-react'
import { Link } from 'react-router'

/** Título de um bloco que também leva à tela dele. */
export function SectionLink({ to, children }: { to: string; children: string }) {
  return (
    <Link to={to} className="section-title mb-0.5 -mt-1.5 inline-flex h-11 items-center gap-1 rounded-md hover:text-foreground">
      {children}
      <ChevronRight className="size-4" aria-hidden />
    </Link>
  )
}
