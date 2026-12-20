import type { ReactNode } from 'react'
import { cn } from '../../lib/cn'

type Variant = 'default' | 'remote' | 'onsite' | 'success' | 'warning' | 'danger' | 'info'

const variants: Record<Variant, string> = {
  default: 'bg-raised text-ink-soft border-line',
  remote: 'bg-success/10 text-success border-success/30',
  onsite: 'bg-warning/10 text-warning border-warning/30',
  success: 'bg-success/10 text-success border-success/30',
  warning: 'bg-warning/10 text-warning border-warning/30',
  danger: 'bg-danger/10 text-danger border-danger/30',
  info: 'bg-brand-soft text-accent border-accent/30',
}

export function Badge({
  children,
  variant = 'default',
  className,
}: {
  children: ReactNode
  variant?: Variant
  className?: string
}) {
  return (
    <span
      className={cn(
        'inline-flex items-center gap-1 rounded-[6px] border px-2 py-0.5 font-mono text-[11.5px] tracking-[0.04em]',
        variants[variant],
        className,
      )}
    >
      {children}
    </span>
  )
}
