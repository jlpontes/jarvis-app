import { Monitor, Moon, Sun } from 'lucide-react'
import { setTheme, useTheme, type Theme } from '@/lib/theme'
import { cn } from '@/lib/utils'

const CHOICES: { value: Theme; label: string; icon: typeof Sun }[] = [
  { value: 'system', label: 'Aparelho', icon: Monitor },
  { value: 'light', label: 'Claro', icon: Sun },
  { value: 'dark', label: 'Escuro', icon: Moon },
]

/** A aparência deste aparelho. */
export function ThemeChoice({ compact = false }: { compact?: boolean }) {
  const theme = useTheme()
  return (
    <fieldset aria-label="Aparência" className="grid grid-cols-3 gap-1 rounded-[var(--radius)] bg-muted p-1">
      {CHOICES.map(({ value, label, icon: Icon }) => (
        <button
          key={value}
          type="button"
          aria-pressed={theme === value}
          aria-label={label}
          title={label}
          onClick={() => setTheme(value)}
          className={cn(
            'flex items-center justify-center gap-2 rounded-md text-sm text-muted-foreground transition-colors hover:text-foreground',
            compact ? 'h-9' : 'h-11',
            theme === value && 'bg-card font-medium text-foreground shadow-xs',
          )}
        >
          <Icon className="size-4" aria-hidden />
          {!compact && label}
        </button>
      ))}
    </fieldset>
  )
}
