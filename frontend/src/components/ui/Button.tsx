import type { ButtonHTMLAttributes, ReactNode } from 'react'
import { cn } from '../../lib/cn'

type Variant = 'primary' | 'secondary' | 'ghost' | 'danger'
type Size = 'sm' | 'md' | 'lg'

interface Props extends ButtonHTMLAttributes<HTMLButtonElement> {
  variant?: Variant
  size?: Size
  leftIcon?: ReactNode
  rightIcon?: ReactNode
  loading?: boolean
}

const variantClasses: Record<Variant, string> = {
  primary:
    'bg-brand hover:bg-brand/90 text-on-brand disabled:bg-brand/40',
  secondary:
    'bg-surface hover:bg-raised text-ink border border-line disabled:opacity-50',
  ghost:
    'bg-transparent hover:bg-raised text-ink-soft hover:text-ink disabled:opacity-50',
  danger:
    'bg-danger/10 hover:bg-danger/20 text-danger border border-danger/40 disabled:opacity-50',
}

const sizeClasses: Record<Size, string> = {
  sm: 'h-8 px-4 text-xs',
  md: 'h-10 px-4 text-sm',
  lg: 'h-12 px-6 text-base',
}

const baseClasses = 'inline-flex items-center justify-center gap-2 rounded-full font-medium transition-[transform,background-color,color] hover:-translate-y-px disabled:hover:translate-y-0 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-focus focus-visible:ring-offset-2 focus-visible:ring-offset-bg'

export function DownloadLink({
  href,
  variant = 'secondary',
  size = 'md',
  icon,
  children,
}: {
  href: string
  variant?: Variant
  size?: Size
  icon?: ReactNode
  children: ReactNode
}) {
  return (
    <a href={href} download className={cn(baseClasses, variantClasses[variant], sizeClasses[size])}>
      {icon}
      {children}
    </a>
  )
}

export function Button({
  variant = 'primary',
  size = 'md',
  className,
  leftIcon,
  rightIcon,
  loading,
  disabled,
  children,
  ...rest
}: Props) {
  return (
    <button
      {...rest}
      disabled={disabled || loading}
      className={cn(
        baseClasses,
        'disabled:cursor-not-allowed',
        variantClasses[variant],
        sizeClasses[size],
        className,
      )}
    >
      {loading ? (
        <span className="inline-block h-4 w-4 animate-spin rounded-full border-2 border-current border-r-transparent" />
      ) : (
        leftIcon
      )}
      {children}
      {!loading && rightIcon}
    </button>
  )
}
