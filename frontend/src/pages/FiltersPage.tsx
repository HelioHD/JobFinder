import { useEffect, useState } from 'react'
import {
  AlertCircle,
  Bell,
  BellOff,
  Bookmark,
  CheckCircle2,
  Clock,
  Mail,
  Pencil,
  Play,
  RefreshCcw,
  Trash2,
} from 'lucide-react'
import { api, ApiError } from '../api/client'
import {
  ALERT_FREQ_LABELS,
  type FilterRunResult,
  type SavedFilter,
} from '../api/types'
import { Card, CardBody, CardHeader } from '../components/ui/Card'
import { Button } from '../components/ui/Button'
import { Badge } from '../components/ui/Badge'
import { SaveFilterModal } from '../components/SaveFilterModal'

type Toast = { kind: 'ok' | 'err' | 'info'; msg: string }

function formatRelative(iso: string | null): string {
  if (!iso) return 'nunca'
  const date = new Date(iso)
  const diff = Date.now() - date.getTime()
  const sec = Math.floor(diff / 1000)
  if (sec < 60) return 'agora'
  const min = Math.floor(sec / 60)
  if (min < 60) return `${min}min atrás`
  const hr = Math.floor(min / 60)
  if (hr < 24) return `${hr}h atrás`
  const days = Math.floor(hr / 24)
  if (days < 30) return `${days}d atrás`
  return date.toLocaleDateString('pt-BR')
}

export function FiltersPage() {
  const [filters, setFilters] = useState<SavedFilter[]>([])
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState<string | null>(null)
  const [toast, setToast] = useState<Toast | null>(null)
  const [running, setRunning] = useState<string | null>(null)
  const [editing, setEditing] = useState<SavedFilter | null>(null)

  const showToast = (kind: Toast['kind'], msg: string) => {
    setToast({ kind, msg })
    setTimeout(() => setToast(null), 6000)
  }

  const refresh = async () => {
    setLoading(true)
    try {
      const data = await api.listFilters()
      setFilters(data)
      setError(null)
    } catch (e) {
      const msg = e instanceof ApiError ? `${e.status}: ${e.message}` : (e as Error).message
      setError(msg)
    } finally {
      setLoading(false)
    }
  }

  useEffect(() => {
    refresh()
  }, [])

  const handleToggle = async (sf: SavedFilter) => {
    try {
      const updated = await api.updateFilter(sf.id, { alertEnabled: !sf.alertEnabled })
      setFilters((arr) => arr.map((f) => (f.id === sf.id ? updated : f)))
      showToast('ok', `Alerta ${updated.alertEnabled ? 'ativado' : 'pausado'}`)
    } catch (e) {
      showToast('err', (e as Error).message)
    }
  }

  const handleRunNow = async (sf: SavedFilter) => {
    setRunning(sf.id)
    try {
      const res: FilterRunResult = await api.runFilterNow(sf.id)
      const parts: string[] = []
      parts.push(`${res.totalFound} vaga${res.totalFound === 1 ? '' : 's'}`)
      parts.push(`${res.newJobsForFilter} nova${res.newJobsForFilter === 1 ? '' : 's'}`)
      if (res.emailed) parts.push(`e-mail enviado pra ${res.emailRecipient}`)
      else if (res.errors.length) parts.push(`erro: ${res.errors[0]}`)
      else parts.push('sem e-mail')
      showToast(res.errors.length ? 'err' : 'ok', `${sf.name}: ${parts.join(' · ')}`)
      await refresh()
    } catch (e) {
      showToast('err', (e as Error).message)
    } finally {
      setRunning(null)
    }
  }

  const handleResetSent = async (sf: SavedFilter) => {
    if (!window.confirm(`Resetar histórico de envios de "${sf.name}"? O próximo run vai considerar todas as vagas como novas.`)) return
    try {
      await api.resetFilterSent(sf.id)
      showToast('ok', `Histórico de "${sf.name}" resetado.`)
    } catch (e) {
      showToast('err', (e as Error).message)
    }
  }

  const handleDelete = async (sf: SavedFilter) => {
    if (!window.confirm(`Apagar o filtro "${sf.name}"? Essa ação não pode ser desfeita.`)) return
    try {
      await api.deleteFilter(sf.id)
      setFilters((arr) => arr.filter((f) => f.id !== sf.id))
      showToast('ok', `Filtro "${sf.name}" removido`)
    } catch (e) {
      showToast('err', (e as Error).message)
    }
  }

  return (
    <div className="space-y-6">
      <header className="flex items-start justify-between gap-4">
        <div>
          <p className="font-mono text-xs uppercase tracking-[0.12em] text-accent">03 · Alertas</p>
          <h1 className="mt-2 text-[30px] font-semibold leading-tight tracking-[-0.03em] text-ink">Filtros salvos</h1>
          <p className="mt-1 text-sm text-ink-soft">
            Suas buscas favoritas com alertas automáticos por e-mail.
          </p>
        </div>
        <Button
          variant="ghost"
          size="sm"
          leftIcon={<RefreshCcw className="h-4 w-4" />}
          onClick={refresh}
          loading={loading}
        >
          Atualizar
        </Button>
      </header>

      {toast && (
        <div
          className={`flex items-start gap-3 rounded-lg border p-4 text-sm ${
            toast.kind === 'ok'
              ? 'border-success/30 bg-success/10 text-success'
              : toast.kind === 'err'
              ? 'border-danger/30 bg-danger/10 text-danger'
              : 'border-line bg-surface text-ink'
          }`}
        >
          {toast.kind === 'ok' ? (
            <CheckCircle2 className="mt-0.5 h-4 w-4 flex-shrink-0" />
          ) : (
            <AlertCircle className="mt-0.5 h-4 w-4 flex-shrink-0" />
          )}
          <span>{toast.msg}</span>
        </div>
      )}

      {error && (
        <div className="rounded-lg border border-danger/30 bg-danger/10 p-4 text-sm text-danger">
          {error}
        </div>
      )}

      {!loading && filters.length === 0 && !error && (
        <div className="rounded-xl border border-dashed border-line px-8 py-16 text-center">
          <Bookmark className="mx-auto h-8 w-8 text-muted" />
          <p className="mt-4 text-base font-medium text-ink-soft">Nenhum filtro salvo ainda</p>
          <p className="mt-1 text-sm text-muted">
            Vá em "Buscar" → configure seus filtros → clique em "Salvar como alerta".
          </p>
        </div>
      )}

      {filters.map((sf) => (
        <Card key={sf.id}>
          <CardHeader className="flex flex-wrap items-start justify-between gap-3">
            <div className="flex-1">
              <div className="flex items-center gap-2">
                <h3 className="text-base font-semibold text-ink">{sf.name}</h3>
                {sf.alertEnabled ? (
                  <Badge variant="info">
                    <Bell className="h-3 w-3" />
                    {ALERT_FREQ_LABELS[sf.alertFrequency]}
                  </Badge>
                ) : (
                  <Badge variant="default">
                    <BellOff className="h-3 w-3" />
                    pausado
                  </Badge>
                )}
              </div>
              <p className="mt-1 text-xs text-muted">
                <Mail className="mr-1 inline h-3 w-3" />
                {sf.recipientEmail || 'destinatário padrão (.env)'} ·{' '}
                <Clock className="mr-1 inline h-3 w-3" />
                último run: {formatRelative(sf.lastRunAt)} · {sf.totalEmailsSent} e-mail
                {sf.totalEmailsSent === 1 ? '' : 's'} enviado{sf.totalEmailsSent === 1 ? '' : 's'}
              </p>
            </div>
            <div className="flex flex-wrap items-center gap-2">
              <Button
                size="sm"
                variant="ghost"
                onClick={() => handleToggle(sf)}
                leftIcon={sf.alertEnabled ? <BellOff className="h-3.5 w-3.5" /> : <Bell className="h-3.5 w-3.5" />}
              >
                {sf.alertEnabled ? 'Pausar' : 'Ativar'}
              </Button>
              <Button
                size="sm"
                variant="secondary"
                onClick={() => handleRunNow(sf)}
                loading={running === sf.id}
                leftIcon={<Play className="h-3.5 w-3.5" />}
              >
                Rodar agora
              </Button>
              <Button
                size="sm"
                variant="ghost"
                onClick={() => setEditing(sf)}
                leftIcon={<Pencil className="h-3.5 w-3.5" />}
              >
                Editar
              </Button>
              <Button
                size="sm"
                variant="ghost"
                onClick={() => handleResetSent(sf)}
                leftIcon={<RefreshCcw className="h-3.5 w-3.5" />}
              >
                Resetar
              </Button>
              <Button
                size="sm"
                variant="danger"
                onClick={() => handleDelete(sf)}
                leftIcon={<Trash2 className="h-3.5 w-3.5" />}
              >
                Apagar
              </Button>
            </div>
          </CardHeader>
          <CardBody className="space-y-2">
            <div className="flex flex-wrap gap-2">
              {sf.filter.keywords.length > 0 && (
                <Badge variant="info">keywords: {sf.filter.keywords.join(', ')}</Badge>
              )}
              {sf.filter.excludeKeywords.length > 0 && (
                <Badge variant="warning">exclui: {sf.filter.excludeKeywords.join(', ')}</Badge>
              )}
              {sf.filter.locationMode !== 'any' && (
                <Badge variant="default">
                  {sf.filter.locationMode}
                  {sf.filter.region ? ` · ${sf.filter.region}` : ''}
                </Badge>
              )}
              {sf.filter.postedWithinDays && (
                <Badge variant="default">últimos {sf.filter.postedWithinDays}d</Badge>
              )}
              {sf.filter.sources.length > 0 && (
                <Badge variant="default">fontes: {sf.filter.sources.join(', ')}</Badge>
              )}
              <Badge variant="default">limite: {sf.filter.limit}</Badge>
            </div>
            {sf.lastRunStatus && (
              <p className="text-xs text-muted">
                <span className="text-muted">Status:</span> {sf.lastRunStatus}
              </p>
            )}
          </CardBody>
        </Card>
      ))}

      <SaveFilterModal
        open={!!editing}
        onClose={() => setEditing(null)}
        filter={editing?.filter ?? ({} as never)}
        editing={editing}
        onSaved={(sf) => {
          setFilters((arr) => arr.map((f) => (f.id === sf.id ? sf : f)))
          showToast('ok', `Filtro "${sf.name}" atualizado`)
        }}
      />
    </div>
  )
}
