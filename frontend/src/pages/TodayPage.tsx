import { useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import {
  AlertCircle,
  ArrowRight,
  BellRing,
  CalendarClock,
  CheckCircle2,
  Inbox,
  ListChecks,
  RefreshCcw,
  Search,
  Activity,
  Bookmark,
} from 'lucide-react'
import { dashboardApi, ApiError } from '../api/client'
import type { ActionKind, DashboardJob, TodayDashboard } from '../api/dashboardTypes'
import { VERDICT_LABELS } from '../api/scoreTypes'
import { SOURCE_LABELS } from '../api/types'
import { Card, CardBody, CardHeader } from '../components/ui/Card'
import { Button } from '../components/ui/Button'
import { Badge } from '../components/ui/Badge'
import { Select } from '../components/ui/Select'
import { TrackButton } from '../components/TrackButton'

const ACTION_ICONS: Record<ActionKind, typeof Inbox> = {
  followUp: BellRing,
  upcoming: CalendarClock,
  drafts: Inbox,
  savedIdle: Bookmark,
  sources: Activity,
}

const WINDOWS = [
  { hours: 24, label: 'últimas 24h' },
  { hours: 72, label: 'últimos 3 dias' },
  { hours: 168, label: 'últimos 7 dias' },
]

function greeting(): string {
  const hour = new Date().getHours()
  if (hour < 12) return 'Bom dia'
  if (hour < 18) return 'Boa tarde'
  return 'Boa noite'
}

function formatRelative(iso: string | null): string {
  if (!iso) return 'nunca'
  const minutes = Math.floor((Date.now() - new Date(iso).getTime()) / 60000)
  if (minutes < 60) return `há ${Math.max(minutes, 1)} min`
  const hours = Math.floor(minutes / 60)
  if (hours < 24) return `há ${hours}h`
  return `há ${Math.floor(hours / 24)} dias`
}

function Stat({ label, value, tone, to }: { label: string; value: number; tone?: 'warning'; to: string }) {
  return (
    <Link to={to} className="block">
      <Card className="transition-colors hover:border-muted">
        <CardBody className="flex flex-col gap-1">
          <span className="font-mono text-[10.5px] uppercase tracking-[0.12em] text-muted">{label}</span>
          <span className={`font-mono text-2xl font-semibold ${tone === 'warning' ? 'text-warning' : 'text-ink'}`}>
            {value}
          </span>
        </CardBody>
      </Card>
    </Link>
  )
}

function scoreVariant(score: number): 'success' | 'info' | 'default' {
  if (score >= 70) return 'success'
  if (score >= 50) return 'info'
  return 'default'
}

function JobRow({ item }: { item: DashboardJob }) {
  const { job } = item
  return (
    <li className="flex flex-wrap items-start justify-between gap-3 border-b border-line py-3 last:border-b-0">
      <div className="min-w-0 flex-1">
        <div className="flex flex-wrap items-center gap-2">
          {item.score !== null && <Badge variant={scoreVariant(item.score)}>nota {item.score}</Badge>}
          {item.verdict && <Badge>{VERDICT_LABELS[item.verdict]}</Badge>}
          {job.isRemote && <Badge variant="remote">remoto</Badge>}
        </div>
        <a
          href={job.url}
          target="_blank"
          rel="noreferrer"
          className="mt-1.5 block font-medium text-ink underline-offset-2 hover:underline"
        >
          {job.title}
        </a>
        <p className="text-xs text-ink-soft">
          {job.company}
          {job.location && ` · ${job.location}`} · via {SOURCE_LABELS[job.source] ?? job.source}
        </p>
        {item.summary && <p className="mt-1 line-clamp-2 text-xs text-muted">{item.summary}</p>}
      </div>
      <TrackButton job={job} />
    </li>
  )
}

export function TodayPage() {
  const [data, setData] = useState<TodayDashboard | null>(null)
  const [windowHours, setWindowHours] = useState(24)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState<string | null>(null)

  const refresh = async (hours = windowHours) => {
    setLoading(true)
    try {
      setData(await dashboardApi.today(hours))
      setError(null)
    } catch (e) {
      setError(e instanceof ApiError ? `${e.status}: ${e.message}` : (e as Error).message)
    } finally {
      setLoading(false)
    }
  }

  useEffect(() => {
    refresh(windowHours)
  }, [windowHours])

  const windowLabel = WINDOWS.find((option) => option.hours === windowHours)?.label ?? ''

  return (
    <div className="space-y-6">
      <header className="flex flex-wrap items-start justify-between gap-4">
        <div>
          <p className="font-mono text-xs uppercase tracking-[0.12em] text-accent">00 · Hoje</p>
          <h1 className="mt-2 text-[30px] font-semibold leading-tight tracking-[-0.03em] text-ink">{greeting()}</h1>
          <p className="mt-1 text-sm text-ink-soft">
            O que chegou, o que pede ação e o que falta configurar. Última busca:{' '}
            {formatRelative(data?.lastScrapeAt ?? null)}.
          </p>
        </div>
        <div className="flex items-center gap-2">
          <Select
            value={windowHours}
            onChange={(event) => setWindowHours(Number(event.target.value))}
            className="w-44"
            aria-label="Período das vagas novas"
          >
            {WINDOWS.map((option) => (
              <option key={option.hours} value={option.hours}>
                {option.label}
              </option>
            ))}
          </Select>
          <Button
            variant="ghost"
            size="sm"
            leftIcon={<RefreshCcw className="h-4 w-4" />}
            onClick={() => refresh()}
            loading={loading}
          >
            Atualizar
          </Button>
        </div>
      </header>

      {error && (
        <div className="flex items-start gap-3 rounded-lg border border-danger/30 bg-danger/10 p-4 text-sm text-danger">
          <AlertCircle className="mt-0.5 h-4 w-4 flex-shrink-0" />
          <span>{error}</span>
        </div>
      )}

      {data && (
        <>
          <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
            <Stat label="Vagas novas" value={data.stats.newJobs} to="/jobs" />
            <Stat label="Candidaturas ativas" value={data.stats.activeApplications} to="/applications" />
            <Stat label="Enviadas na semana" value={data.stats.appliedThisWeek} to="/applications" />
            <Stat
              label="E-mails na fila"
              value={data.stats.pendingDrafts}
              tone={data.stats.pendingDrafts ? 'warning' : undefined}
              to="/outbox"
            />
          </div>

          <div className="grid gap-6 lg:grid-cols-[minmax(0,1fr)_minmax(0,1.4fr)]">
            <div className="space-y-6">
              <Card>
                <CardHeader>
                  <h2 className="flex items-center gap-2 text-base font-semibold text-ink">
                    <ListChecks className="h-4 w-4 text-accent" />
                    Pede ação
                  </h2>
                </CardHeader>
                <CardBody>
                  {data.actions.length === 0 ? (
                    <p className="flex items-center gap-2 text-sm text-ink-soft">
                      <CheckCircle2 className="h-4 w-4 text-success" />
                      Nada pendente agora.
                    </p>
                  ) : (
                    <ul className="space-y-3">
                      {data.actions.map((action, index) => {
                        const Icon = ACTION_ICONS[action.kind]
                        return (
                          <li key={`${action.kind}-${index}`}>
                            <Link to={action.link} className="group flex items-start gap-3">
                              <Icon className="mt-0.5 h-4 w-4 flex-shrink-0 text-warning" />
                              <span className="min-w-0 flex-1">
                                <span className="block text-sm text-ink group-hover:underline">{action.title}</span>
                                {action.detail && <span className="block text-xs text-muted">{action.detail}</span>}
                              </span>
                              <ArrowRight className="mt-0.5 h-4 w-4 flex-shrink-0 text-muted group-hover:text-ink" />
                            </Link>
                          </li>
                        )
                      })}
                    </ul>
                  )}
                </CardBody>
              </Card>

              {data.setup.length > 0 && (
                <Card>
                  <CardHeader>
                    <h2 className="text-base font-semibold text-ink">Falta configurar</h2>
                    <p className="mt-0.5 text-xs text-muted">Cada item deixa o resto do app mais útil.</p>
                  </CardHeader>
                  <CardBody>
                    <ol className="space-y-3">
                      {data.setup.map((step, index) => (
                        <li key={step.key}>
                          <Link to={step.link} className="group flex items-start gap-3">
                            <span className="font-mono text-xs text-accent">{String(index + 1).padStart(2, '0')}</span>
                            <span className="min-w-0 flex-1">
                              <span className="block text-sm text-ink group-hover:underline">{step.label}</span>
                              <span className="block text-xs text-muted">{step.detail}</span>
                            </span>
                          </Link>
                        </li>
                      ))}
                    </ol>
                  </CardBody>
                </Card>
              )}
            </div>

            <Card>
              <CardHeader className="flex flex-wrap items-center justify-between gap-2">
                <div>
                  <h2 className="text-base font-semibold text-ink">
                    {data.profileReady ? 'Vagas novas que mais combinam com você' : 'Vagas novas'}
                  </h2>
                  <p className="mt-0.5 text-xs text-muted">
                    {data.profileReady
                      ? 'Ordenadas pela nota do seu perfil. Vagas que já estão no quadro ficam de fora.'
                      : 'Preencha o perfil pra elas virem com nota.'}
                  </p>
                </div>
                <Link to="/matches" className="text-xs text-accent underline-offset-2 hover:underline">
                  Ver ranking completo
                </Link>
              </CardHeader>
              <CardBody>
                {data.newJobs.length === 0 ? (
                  <div className="flex flex-col items-start gap-3 text-sm text-ink-soft">
                    <p>Nenhuma vaga nova em {windowLabel}.</p>
                    <Link to="/search">
                      <Button size="sm" leftIcon={<Search className="h-4 w-4" />}>
                        Fazer uma busca
                      </Button>
                    </Link>
                  </div>
                ) : (
                  <ul>
                    {data.newJobs.map((item) => (
                      <JobRow key={item.job.id} item={item} />
                    ))}
                  </ul>
                )}
              </CardBody>
            </Card>
          </div>
        </>
      )}
    </div>
  )
}
