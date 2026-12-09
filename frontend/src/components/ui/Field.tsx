import type { ReactNode } from 'react'
import { cn } from '../../lib/cn'

interface Props {
  label: string
  hint?: string
  error?: string
  required?: boolean
  className?: string
  children: ReactNode
}

export function Field({ label, hint, error, required, className, children }: Props) {
  return (
    <label className={cn('flex flex-col gap-1.5', className)}>
      <span className="font-mono text-[10.5px] font-medium uppercase tracking-[0.12em] text-muted">
        {label}
        {required && <span className="ml-1 text-danger">*</span>}
      </span>
      {children}
      {hint && !error && <span className="text-xs text-muted">{hint}</span>}
      {error && <span className="text-xs text-danger">{error}</span>}
    </label>
  )
}
