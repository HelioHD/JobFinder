import { useEffect, useState } from 'react'
import { Activity, AlertCircle, Play, RefreshCcw } from 'lucide-react'
import { api, ApiError } from '../api/client'
import type { SourceHealth, SourceHealthStatus, SourceRun } from '../api/types'
import { Card, CardBody } from '../components/ui/Card'
import { Button } from '../components/ui/Button'
import { Input } from '../components/ui/Input'
import { Badge } from '../components/ui/Badge'
import { cn } from '../lib/cn'

const STATUS_LABELS: Record<SourceHealthStatus, string> = {
  ok: 'funcionando',
  empty: 'sem vagas',
  failing: 'falhando',
  never: 'sem dados',
  disabled: 'desligada',
}

const STATUS_VARIANTS: Record<SourceHealthStatus, 'success' | 'warning' | 'danger' | 'default'> = {
  ok: 'success',
  empty: 'warning',
  failing: 'danger',
  never: 'default',
  disabled: 'default',
}

const STATUS_HINTS: Partial<Record<SourceHealthStatus, string>> = {
  empty: 'A última busca terminou sem erro, mas sem nenhuma vaga. Pode ser o filtro ou o site ter mudado: teste com um termo amplo.',
  failing: 'A última busca deu erro. Se repetir, o site provavelmente mudou ou está bloqueando.',
  never: 'Ainda não rodou nenhuma busca desde que o painel existe.',
}

const STATUS_ORDER: SourceHealthStatus[] = ['failing', 'empty', 'never', 'ok', 'disabled']

function formatRelative(iso: string | null): string {
  if (!iso) return 'nunca'
  const date = new Date(iso)
  const minutes = Math.floor((Date.now() - date.getTime()) / 60000)
  if (minutes < 1) return 'agora'
  if (minutes < 60) return `${minutes}min atrás`
  const hours = Math.floor(minutes / 60)
  if (hours < 24) return `${hours}h atrás`
  const days = Math.floor(hours / 24)
  if (days < 30) return `${days}d atrás`
  return date.toLocaleDateString('pt-BR')
}

function formatDuration(ms: number | null): string {
  if (ms === null) return '—'
  return ms < 1000 ? `${ms} ms` : `${(ms / 1000).toFixed(1)} s`
}

function runTone(run: SourceRun): string {
  if (!run.ok) return 'bg-danger'
  return run.jobCount === 0 ? 'bg-warning' : 'bg-success'
}

function RunStrip({ runs }: { runs: SourceRun[] }) {
  if (!runs.length) return <span className="text-xs text-muted">—</span>
  return (
    <div className="flex items-end gap-1" aria-label="Últimas buscas, da mais antiga pra mais recente">
      {[...runs].reverse().map((run) => (
        <span
          key={run.startedAt}
          title={`${new Date(run.startedAt).toLocaleString('pt-BR')} · ${run.ok ? `${run.jobCount} vagas` : run.error ?? 'erro'}`}
          className={cn('h-4 w-2 rounded-[2px]', runTone(run))}
        />
      ))}
    </div>
  )
}

function Metric({ label, value }: { label: string; value: string }) {
  return (
    <div>
      <p className="font-mono text-[11px] uppercase tracking-[0.08em] text-muted">{label}</p>
      <p className="mt-0.5 text-sm text-ink">{value}</p>
    </div>
  )
}

function SourceRow({
  health,
  checking,
  onCheck,
}: {
  health: SourceHealth
  checking: boolean
  onCheck: () => void
}) {
  const hint = STATUS_HINTS[health.status]
  return (
    <Card>
      <CardBody className="space-y-4">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div className="flex items-center gap-3">
            <h2 className="text-base font-semibold text-ink">{health.name}</h2>
            <Badge variant={STATUS_VARIANTS[health.status]}>{STATUS_LABELS[health.status]}</Badge>
            {health.consecutiveFailures > 1 && (
              <span className="text-xs text-danger">{health.consecutiveFailures} falhas seguidas</span>
            )}
          </div>
          <div className="flex items-center gap-4">
            <RunStrip runs={health.recent} />
            <Button
              variant="ghost"
              size="sm"
              leftIcon={<Play className="h-4 w-4" />}
              onClick={onCheck}
              loading={checking}
              disabled={!health.enabled}
            >
              Testar agora
            </Button>
          </div>
        </div>

        <div className="grid grid-cols-2 gap-4 sm:grid-cols-3 lg:grid-cols-6">
          <Metric label="Última busca" value={formatRelative(health.lastRunAt)} />
          <Metric label="Último sucesso" value={formatRelative(health.lastSuccessAt)} />
          <Metric label="Vagas na última" value={health.lastJobCount === null ? '—' : String(health.lastJobCount)} />
          <Metric label="Média de vagas" value={health.averageJobs === null ? '—' : String(health.averageJobs)} />
          <Metric
            label={`Sucesso (${health.runs} buscas)`}
            value={health.successRate === null ? '—' : `${Math.round(health.successRate * 100)}%`}
          />
          <Metric label="Tempo médio" value={formatDuration(health.averageDurationMs)} />
        </div>

        {hint && <p className="text-xs text-ink-soft">{hint}</p>}

        {health.lastError && (
          <div className="rounded-lg border border-danger/30 bg-danger/10 p-3 text-xs text-danger">
            <span className="font-mono">{formatRelative(health.lastErrorAt)}</span> · {health.lastError}
          </div>
        )}
      </CardBody>
    </Card>
  )
}

export function SourcesPage() {
  const [sources, setSources] = useState<SourceHealth[]>([])
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState<string | null>(null)
  const [keyword, setKeyword] = useState('analista')
  const [checking, setChecking] = useState<Set<string>>(new Set())

  const refresh = async () => {
    setLoading(true)
    try {
      setSources(await api.sourcesHealth())
      setError(null)
    } catch (e) {
      setError(e instanceof ApiError ? `${e.status}: ${e.message}` : (e as Error).message)
    } finally {
      setLoading(false)
    }
  }

  useEffect(() => {
    refresh()
  }, [])

  const check = async (source: string) => {
    setChecking((current) => new Set(current).add(source))
    try {
      const updated = await api.checkSource(source, keyword.trim() || 'analista')
      setSources((current) => current.map((item) => (item.source === updated.source ? updated : item)))
    } catch (e) {
      setError(e instanceof ApiError ? `${e.status}: ${e.message}` : (e as Error).message)
    } finally {
      setChecking((current) => {
        const next = new Set(current)
        next.delete(source)
        return next
      })
    }
  }

  const sorted = [...sources].sort(
    (a, b) => STATUS_ORDER.indexOf(a.status) - STATUS_ORDER.indexOf(b.status) || a.name.localeCompare(b.name),
  )
  const active = sources.filter((item) => item.enabled)
  const checkAll = () => active.forEach((item) => check(item.source))
  const problems = active.filter((item) => item.status === 'failing' || item.status === 'empty').length

  return (
    <div className="space-y-6">
      <header className="flex flex-wrap items-start justify-between gap-4">
        <div>
          <p className="font-mono text-xs uppercase tracking-[0.12em] text-accent">11 · Fontes</p>
          <h1 className="mt-2 text-[30px] font-semibold leading-tight tracking-[-0.03em] text-ink">
            Saúde das fontes
          </h1>
          <p className="mt-1 text-sm text-ink-soft">
            Cada busca (manual ou de alerta) fica registrada aqui. Quando um site muda, a fonte aparece em vermelho ou
            amarelo antes de você notar que sumiram vagas.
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

      {error && (
        <div className="flex items-start gap-3 rounded-lg border border-danger/30 bg-danger/10 p-4 text-sm text-danger">
          <AlertCircle className="mt-0.5 h-4 w-4 flex-shrink-0" />
          <span>{error}</span>
        </div>
      )}

      <Card>
        <CardBody className="flex flex-wrap items-center justify-between gap-4">
          <div className="flex items-center gap-3 text-sm text-ink-soft">
            <Activity className="h-4 w-4 text-accent" />
            {sources.length === 0
              ? 'Carregando…'
              : problems === 0
                ? `${active.length} fontes ativas, nenhuma com problema na última busca.`
                : `${problems} de ${active.length} fontes ativas com problema na última busca.`}
          </div>
          <div className="flex items-center gap-2">
            <Input
              value={keyword}
              onChange={(event) => setKeyword(event.target.value)}
              placeholder="termo de teste"
              className="w-40"
              aria-label="Termo usado no teste"
            />
            <Button
              size="sm"
              className="whitespace-nowrap"
              leftIcon={<Play className="h-4 w-4" />}
              onClick={checkAll}
              loading={checking.size > 0}
            >
              Testar todas
            </Button>
          </div>
        </CardBody>
      </Card>

      <div className="space-y-3">
        {sorted.map((health) => (
          <SourceRow
            key={health.source}
            health={health}
            checking={checking.has(health.source)}
            onCheck={() => check(health.source)}
          />
        ))}
      </div>
    </div>
  )
}
