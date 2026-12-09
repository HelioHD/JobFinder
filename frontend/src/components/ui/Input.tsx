import type { InputHTMLAttributes } from 'react'
import { cn } from '../../lib/cn'

export function Input({ className, ...rest }: InputHTMLAttributes<HTMLInputElement>) {
  return (
    <input
      {...rest}
      className={cn(
        'h-10 w-full rounded-[10px] border border-line bg-surface px-3 text-sm text-ink placeholder:text-muted',
        'focus:border-accent focus:outline-none focus:ring-2 focus:ring-focus/30',
        'disabled:cursor-not-allowed disabled:opacity-50',
        className,
      )}
    />
  )
}
