import type { SelectHTMLAttributes } from 'react'
import { cn } from '../../lib/cn'

export function Select({ className, children, ...rest }: SelectHTMLAttributes<HTMLSelectElement>) {
  return (
    <select
      {...rest}
      className={cn(
        'h-10 w-full appearance-none rounded-[10px] border border-line bg-surface px-3 pr-9 text-sm text-ink',
        "bg-[length:1rem] bg-[right_0.5rem_center] bg-no-repeat bg-[url(\"data:image/svg+xml;utf8,<svg xmlns='http://www.w3.org/2000/svg' fill='none' viewBox='0 0 24 24' stroke='%23a1a1aa' stroke-width='2'><polyline points='6 9 12 15 18 9'/></svg>\")]",
        'focus:border-accent focus:outline-none focus:ring-2 focus:ring-focus/30',
        className,
      )}
    >
      {children}
    </select>
  )
}
