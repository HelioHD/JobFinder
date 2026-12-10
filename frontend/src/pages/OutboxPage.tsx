import { useCallback, useEffect, useMemo, useState } from 'react'
import { Link, useLocation } from 'react-router-dom'
import { AlertTriangle, Copy, ExternalLink, FileText, Globe, Send, Trash2 } from 'lucide-react'
import { ApiError, outboxApi } from '../api/client'
import type { AttachmentKind, EmailDraft, JobWithEmail, OutboxStatus } from '../api/outboxTypes'
import { Badge } from '../components/ui/Badge'
import { Button } from '../components/ui/Button'
import { Card, CardBody } from '../components/ui/Card'
import { Field } from '../components/ui/Field'
import { Input } from '../components/ui/Input'
import { Select } from '../components/ui/Select'
import { Textarea } from '../components/ui/Textarea'
import { cn } from '../lib/cn'
import { useApplications } from '../state/ApplicationsContext'

const VALID_RECIPIENT = /^[^@\s,;]+@[^@\s,;]+\.[a-z]{2,}$/i

function errorText(error: unknown) {
  return error instanceof ApiError ? error.message : String(error)
}

function formatWhen(iso: string | null) {
  if (!iso) return ''
  return new Date(iso).toLocaleString('pt-BR', { dateStyle: 'short', timeStyle: 'short' })
}

function attachmentKey(kind: AttachmentKind, reviewId: string | null) {
  return `${kind}:${reviewId ?? ''}`
}

function localProblems(to: string, subject: string, body: string) {
  const problems: string[] = []
  if (!to.trim()) problems.push('Falta o destinatário.')
  else if (!VALID_RECIPIENT.test(to.trim()))
    problems.push('O destinatário não parece um e-mail válido (um endereço só).')
  if (body.includes('[PREENCHER') || subject.includes('[PREENCHER'))
    problems.push('Ainda tem [PREENCHER] no texto: troque pelo dado real ou apague a frase.')
  if (!subject.trim()) problems.push('Falta o assunto.')
  if (body.trim().length < 80) problems.push('O corpo do e-mail está curto demais.')
  return problems
}

interface StatProps {
  label: string
  value: string | number
  tone?: 'warning'
  small?: boolean
}

function Stat({ label, value, tone, small }: StatProps) {
  return (
    <Card>
      <CardBody className="flex flex-col gap-1">
        <span className="font-mono text-[10.5px] uppercase tracking-[0.12em] text-muted">{label}</span>
        <span
          title={String(value)}
          className={cn(
            'truncate font-mono font-semibold',
            small ? 'py-1 text-sm' : 'text-2xl',
            tone ? 'text-warning' : 'text-ink',
          )}
        >
          {value}
        </span>
      </CardBody>
    </Card>
  )
}

interface EditorProps {
  draft: EmailDraft
  status: OutboxStatus | null
  highlighted: boolean
  onChanged: (draft: EmailDraft) => void
  onGone: (id: string) => void
}

function DraftEditor({ draft, status, highlighted, onChanged, onGone }: EditorProps) {
  const { reload: reloadApplications } = useApplications()
  const [to, setTo] = useState(draft.to)
  const [subject, setSubject] = useState(draft.subject)
  const [body, setBody] = useState(draft.body)
  const [busy, setBusy] = useState<'save' | 'send' | 'site' | 'discard' | 'attachment' | null>(null)
  const [error, setError] = useState(draft.error)
  const [copied, setCopied] = useState(false)

  const dirty = to !== draft.to || subject !== draft.subject || body !== draft.body
  const problems = localProblems(to, subject, body)
  const limitReached = status ? status.sentToday >= status.dailyLimit : false
  const blockedReason = !status?.emailConfigured
    ? 'Configure o Gmail em Configurações para enviar.'
    : limitReached
      ? `Limite de ${status?.dailyLimit} envios por dia atingido.`
      : problems[0]

  const run = async (kind: NonNullable<typeof busy>, action: () => Promise<void>) => {
    setBusy(kind)
    setError('')
    try {
      await action()
    } catch (err) {
      setError(errorText(err))
    } finally {
      setBusy(null)
    }
  }

  const saveEdits = async () => {
    const saved = await outboxApi.update(draft.id, { to, subject, body })
    onChanged(saved)
    return saved
  }

  const send = () =>
    run('send', async () => {
      if (dirty) await saveEdits()
      const sent = await outboxApi.send(draft.id)
      onChanged(sent)
      await reloadApplications()
    })

  const appliedOnSite = () =>
    run('site', async () => {
      if (dirty) await saveEdits()
      onChanged(await outboxApi.appliedElsewhere(draft.id))
      await reloadApplications()
    })

  const discard = () => {
    if (!window.confirm('Descartar este rascunho?')) return
    run('discard', async () => {
      await outboxApi.discard(draft.id)
      onGone(draft.id)
    })
  }

  const changeAttachment = (value: string) => {
    const [kind, reviewId] = value.split(':') as [AttachmentKind, string]
    run('attachment', async () => {
      onChanged(await outboxApi.update(draft.id, { attachment: kind, reviewId: reviewId || null }))
    })
  }

  const copyText = async () => {
    await navigator.clipboard.writeText(body)
    setCopied(true)
    setTimeout(() => setCopied(false), 1500)
  }

  return (
    <Card id={`draft-${draft.id}`} className={highlighted ? 'border-accent' : undefined}>
      <CardBody className="flex flex-col gap-4">
        <div className="flex flex-wrap items-start justify-between gap-3">
          <div className="min-w-0">
            <p className="text-base font-semibold text-ink">{draft.jobTitle}</p>
            <p className="text-sm text-ink-soft">
              {[draft.company, draft.language === 'en' ? 'em inglês' : null].filter(Boolean).join(' · ')}
            </p>
          </div>
          <div className="flex items-center gap-2">
            {!draft.usedAi && <Badge variant="warning">sem IA: texto padrão</Badge>}
            {draft.jobUrl && (
              <a
                href={draft.jobUrl}
                target="_blank"
                rel="noopener noreferrer"
                className="inline-flex items-center gap-1 text-xs text-accent hover:underline"
              >
                Ver vaga <ExternalLink size={13} />
              </a>
            )}
          </div>
        </div>

        {draft.removedClaims.length > 0 && (
          <p className="flex items-start gap-2 rounded-[10px] border border-warning/30 bg-warning/10 px-3 py-2 text-xs text-warning">
            <AlertTriangle size={14} className="mt-px shrink-0" />
            <span>
              A IA citou coisas que não estão no seu currículo, e essas frases foram cortadas:{' '}
              {draft.removedClaims.join(', ')}. Se você tem essa experiência, escreva do seu jeito.
            </span>
          </p>
        )}

        <Field
          label="Para"
          hint={
            draft.foundEmails.length === 0
              ? 'O anúncio não traz e-mail. Se a vaga é por site, copie o texto e marque “Candidatei pelo site”.'
              : undefined
          }
        >
          <Input value={to} onChange={(e) => setTo(e.target.value)} placeholder="rh@empresa.com" />
        </Field>
        {draft.foundEmails.length > 1 && (
          <div className="-mt-2 flex flex-wrap gap-1.5">
            {draft.foundEmails.map((address) => (
              <button
                type="button"
                key={address}
                onClick={() => setTo(address)}
                className="rounded-md bg-raised px-2 py-0.5 font-mono text-xs text-ink-soft hover:text-accent"
              >
                {address}
              </button>
            ))}
          </div>
        )}
        <Field label="Assunto">
          <Input value={subject} onChange={(e) => setSubject(e.target.value)} />
        </Field>
        <Field label="Mensagem">
          <Textarea rows={14} value={body} onChange={(e) => setBody(e.target.value)} />
        </Field>
        <div className="grid gap-3 sm:grid-cols-[1fr_auto] sm:items-end">
          <Field label="Anexo">
            <Select
              value={attachmentKey(draft.attachment, draft.reviewId)}
              onChange={(e) => changeAttachment(e.target.value)}
              disabled={busy !== null}
            >
              {draft.attachmentOptions.map((option) => (
                <option
                  key={attachmentKey(option.kind, option.reviewId)}
                  value={attachmentKey(option.kind, option.reviewId)}
                >
                  {option.label}
                </option>
              ))}
            </Select>
          </Field>
          {draft.attachment !== 'none' && (
            <a
              href={outboxApi.attachmentUrl(draft.id)}
              target="_blank"
              rel="noopener noreferrer"
              className="inline-flex h-10 items-center gap-1.5 rounded-full border border-line px-4 text-sm text-ink-soft hover:text-ink"
            >
              <FileText size={15} /> Ver PDF
            </a>
          )}
        </div>

        {(error || (problems.length > 0 && to.trim())) && (
          <div className="flex flex-col gap-1 text-sm text-danger">
            {error && <p>{error}</p>}
            {!error && problems.map((problem) => <p key={problem}>{problem}</p>)}
          </div>
        )}

        <div className="flex flex-wrap items-center gap-2 border-t border-line pt-4">
          <Button
            onClick={send}
            loading={busy === 'send'}
            disabled={busy !== null || Boolean(blockedReason)}
            title={blockedReason || undefined}
            leftIcon={<Send size={15} />}
          >
            {to.trim() ? `Aprovar e enviar para ${to.trim()}` : 'Aprovar e enviar'}
          </Button>
          {dirty && (
            <Button
              variant="secondary"
              onClick={() => run('save', async () => void (await saveEdits()))}
              loading={busy === 'save'}
            >
              Salvar edição
            </Button>
          )}
          <Button variant="ghost" onClick={copyText} leftIcon={<Copy size={14} />}>
            {copied ? 'Copiado' : 'Copiar texto'}
          </Button>
          <Button variant="ghost" onClick={appliedOnSite} loading={busy === 'site'} leftIcon={<Globe size={14} />}>
            Candidatei pelo site
          </Button>
          <Button
            variant="ghost"
            className="ml-auto"
            onClick={discard}
            loading={busy === 'discard'}
            leftIcon={<Trash2 size={14} />}
          >
            Descartar
          </Button>
        </div>
      </CardBody>
    </Card>
  )
}

function JobsWithEmail({ jobs, onPrepared }: { jobs: JobWithEmail[]; onPrepared: (draft: EmailDraft) => void }) {
  const [busyId, setBusyId] = useState<string | null>(null)
  const [error, setError] = useState<string | null>(null)
  const open = jobs.filter((job) => !job.draftStatus && (!job.applicationStatus || job.applicationStatus === 'saved'))

  const prepare = async (jobId: string) => {
    setBusyId(jobId)
    setError(null)
    try {
      onPrepared(await outboxApi.prepare(jobId))
    } catch (err) {
      setError(errorText(err))
    } finally {
      setBusyId(null)
    }
  }

  return (
    <Card>
      <CardBody className="flex flex-col gap-3">
        <div>
          <p className="text-sm font-semibold text-ink">Vagas que pedem currículo por e-mail</p>
          <p className="text-xs text-ink-soft">
            Vagas dos últimos 60 dias com e-mail no anúncio. Muitos sites só mostram a descrição completa depois que a
            vaga é aberta, então use também o botão “Preparar candidatura” em qualquer vaga.
          </p>
        </div>
        {open.length === 0 ? (
          <p className="text-sm text-muted">Nenhuma vaga nova com e-mail no anúncio agora.</p>
        ) : (
          <ul className="flex flex-col divide-y divide-line">
            {open.map((job) => (
              <li key={job.jobId} className="flex flex-wrap items-center gap-3 py-2">
                <div className="min-w-0 flex-1">
                  <p className="truncate text-sm text-ink">{job.title}</p>
                  <p className="truncate font-mono text-xs text-muted">
                    {[job.company, job.emails[0]].filter(Boolean).join(' · ')}
                  </p>
                </div>
                <Button
                  size="sm"
                  variant="secondary"
                  loading={busyId === job.jobId}
                  disabled={busyId !== null}
                  onClick={() => prepare(job.jobId)}
                >
                  Preparar e-mail
                </Button>
              </li>
            ))}
          </ul>
        )}
        {busyId && (
          <p className="text-xs text-muted">A IA local está escrevendo o e-mail; leva de 20 segundos a 2 minutos.</p>
        )}
        {error && <p className="text-sm text-danger">{error}</p>}
      </CardBody>
    </Card>
  )
}

export function OutboxPage() {
  const location = useLocation()
  const highlightId = location.hash.replace('#draft-', '')
  const [drafts, setDrafts] = useState<EmailDraft[]>([])
  const [status, setStatus] = useState<OutboxStatus | null>(null)
  const [jobs, setJobs] = useState<JobWithEmail[]>([])
  const [loadError, setLoadError] = useState<string | null>(null)

  const refreshStatus = useCallback(() => {
    outboxApi
      .status()
      .then(setStatus)
      .catch(() => setStatus(null))
  }, [])

  useEffect(() => {
    Promise.all([outboxApi.drafts(), outboxApi.jobsWithEmail()])
      .then(([loadedDrafts, loadedJobs]) => {
        setDrafts(loadedDrafts)
        setJobs(loadedJobs)
      })
      .catch((err) => setLoadError(errorText(err)))
    refreshStatus()
  }, [refreshStatus])

  useEffect(() => {
    if (highlightId && drafts.length)
      document.getElementById(`draft-${highlightId}`)?.scrollIntoView({ block: 'start' })
  }, [highlightId, drafts.length])

  const upsert = (draft: EmailDraft) => {
    setDrafts((current) => [draft, ...current.filter((item) => item.id !== draft.id)])
    setJobs((current) =>
      current.map((job) =>
        job.jobId === draft.jobId ? { ...job, draftId: draft.id, draftStatus: draft.status } : job,
      ),
    )
    refreshStatus()
  }
  const removeDraft = (id: string) => {
    setDrafts((current) => current.filter((item) => item.id !== id))
    setJobs((current) =>
      current.map((job) => (job.draftId === id ? { ...job, draftId: null, draftStatus: null } : job)),
    )
    refreshStatus()
  }

  const pending = useMemo(
    () => drafts.filter((draft) => draft.status === 'pending' || draft.status === 'sending'),
    [drafts],
  )
  const done = useMemo(
    () => drafts.filter((draft) => draft.status === 'sent' || draft.status === 'appliedElsewhere'),
    [drafts],
  )

  return (
    <div className="flex flex-col gap-6">
      <header>
        <p className="font-mono text-xs uppercase tracking-[0.12em] text-accent">04 · Envios</p>
        <h1 className="mt-2 text-[30px] font-semibold leading-tight tracking-[-0.03em] text-ink">Fila de envios</h1>
        <p className="mt-1 max-w-[65ch] text-sm text-ink-soft">
          A IA prepara o e-mail de candidatura com o currículo em anexo, e nada sai sem você aprovar. Leia, ajuste o que
          quiser e envie. Ao enviar, a vaga vai sozinha para “Candidatei” no quadro de candidaturas.
        </p>
      </header>

      {status && !status.emailConfigured && (
        <Card className="border-warning/40">
          <CardBody className="text-sm text-warning">
            O Gmail não está configurado, então dá pra preparar e copiar os textos, mas não enviar. Veja em{' '}
            <Link to="/settings" className="underline">
              Configurações
            </Link>
            .
          </CardBody>
        </Card>
      )}

      {status && (
        <div className="grid gap-3 sm:grid-cols-3">
          <Stat
            label="Enviados hoje"
            value={`${status.sentToday} / ${status.dailyLimit}`}
            tone={status.sentToday >= status.dailyLimit ? 'warning' : undefined}
          />
          <Stat label="Esperando aprovação" value={status.pending} />
          <Stat label="Sai de" value={status.sender || '—'} small />
        </div>
      )}

      {loadError && <p className="text-sm text-danger">{loadError}</p>}

      <JobsWithEmail jobs={jobs} onPrepared={upsert} />

      <section className="flex flex-col gap-4">
        <h2 className="font-mono text-[11px] uppercase tracking-[0.12em] text-muted">Esperando sua aprovação</h2>
        {pending.length === 0 ? (
          <Card>
            <CardBody className="text-sm text-ink-soft">
              Nenhum rascunho. Use “Preparar candidatura” em uma vaga de{' '}
              <Link to="/matches" className="text-accent hover:underline">
                Para você
              </Link>{' '}
              ou nas vagas acima.
            </CardBody>
          </Card>
        ) : (
          pending.map((draft) => (
            <DraftEditor
              key={draft.id}
              draft={draft}
              status={status}
              highlighted={draft.id === highlightId}
              onChanged={upsert}
              onGone={removeDraft}
            />
          ))
        )}
      </section>

      {done.length > 0 && (
        <section className="flex flex-col gap-3">
          <h2 className="font-mono text-[11px] uppercase tracking-[0.12em] text-muted">Histórico</h2>
          <Card>
            <CardBody className="p-0!">
              <ul className="divide-y divide-line">
                {done.map((draft) => (
                  <li key={draft.id} className="flex flex-wrap items-center gap-x-4 gap-y-1 px-5 py-3 text-sm">
                    <span className="font-mono text-xs text-muted">{formatWhen(draft.sentAt)}</span>
                    <span className="min-w-0 flex-1 truncate text-ink">
                      {draft.jobTitle}
                      {draft.company && <span className="text-ink-soft"> · {draft.company}</span>}
                    </span>
                    {draft.status === 'sent' ? (
                      <Badge variant="success">e-mail para {draft.to}</Badge>
                    ) : (
                      <Badge>pelo site</Badge>
                    )}
                  </li>
                ))}
              </ul>
            </CardBody>
          </Card>
        </section>
      )}
    </div>
  )
}
