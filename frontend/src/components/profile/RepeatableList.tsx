import type { ReactNode } from 'react'
import { Plus, Trash2 } from 'lucide-react'
import { Button } from '../ui/Button'

interface Props<T> {
  items: T[]
  onChange: (next: T[]) => void
  emptyItem: T
  addLabel: string
  emptyText: string
  renderItem: (item: T, update: (patch: Partial<T>) => void) => ReactNode
}

export function RepeatableList<T extends object>({
  items,
  onChange,
  emptyItem,
  addLabel,
  emptyText,
  renderItem,
}: Props<T>) {
  const updateAt = (index: number, patch: Partial<T>) =>
    onChange(items.map((item, i) => (i === index ? { ...item, ...patch } : item)))
  const removeAt = (index: number) => onChange(items.filter((_, i) => i !== index))

  return (
    <div className="flex flex-col gap-3">
      {items.length === 0 && <p className="text-sm text-muted">{emptyText}</p>}
      {items.map((item, index) => (
        <div key={index} className="relative rounded-xl border border-line-soft bg-bg/40 p-4 pr-12">
          {renderItem(item, (patch) => updateAt(index, patch))}
          <button
            type="button"
            onClick={() => removeAt(index)}
            className="absolute right-3 top-3 rounded-full p-1.5 text-muted transition-colors hover:bg-raised hover:text-danger"
            aria-label="Remover"
          >
            <Trash2 className="h-4 w-4" strokeWidth={1.6} />
          </button>
        </div>
      ))}
      <div>
        <Button
          type="button"
          variant="ghost"
          size="sm"
          leftIcon={<Plus className="h-3.5 w-3.5" />}
          onClick={() => onChange([...items, { ...emptyItem }])}
        >
          {addLabel}
        </Button>
      </div>
    </div>
  )
}
