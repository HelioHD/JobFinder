import type { TextareaHTMLAttributes } from 'react'
import { cn } from '../../lib/cn'

export function Textarea({ className, ...rest }: TextareaHTMLAttributes<HTMLTextAreaElement>) {
  return (
    <textarea
      {...rest}
      className={cn(
        'min-h-24 w-full rounded-[10px] border border-line bg-surface px-3 py-2 text-sm leading-relaxed text-ink placeholder:text-muted',
        'focus:border-accent focus:outline-none focus:ring-2 focus:ring-focus/30',
        className,
      )}
    />
  )
}
