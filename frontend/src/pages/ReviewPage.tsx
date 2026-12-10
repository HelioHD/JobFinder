import { useCallback, useEffect, useRef, useState } from 'react'
import { Link, useParams } from 'react-router-dom'
import { AlertTriangle, ArrowLeft, Check, ClipboardCheck, Copy, Info, Save, Send, X } from 'lucide-react'
import { ApiError, resumeApi } from '../api/client'
import type { AtsResult, KeywordCheck, ManagerResult, ResumeDocument, ResumeReview } from '../api/resumeTypes'
import { STEP_LABELS } from '../api/resumeTypes'
import { ResumeActions } from '../components/resume/ResumeActions'
import { ResumeEditor } from '../components/resume/ResumeEditor'
import { ResumePreview, countPlaceholders } from '../components/resume/ResumePreview'
import { Button } from '../components/ui/Button'
import { Card, CardBody, CardHeader } from '../components/ui/Card'
import { STATUS_LABELS } from '../api/applicationTypes'
import { useApplications } from '../state/ApplicationsContext'

const KEYWORD_LABELS: Record<KeywordCheck['status'], string> = {
  has: 'Tem',
  alias: 'Tem com outro nome',
  missing: 'Não tem',
}

function Heading({ eyebrow, title }: { eyebrow: string; title: string }) {
  return (
    <div>
      <p className="font-mono text-[10.5px] uppercase tracking-[0.12em] text-accent">{eyebrow}</p>
      <h2 className="mt-1 text-lg font-semibold tracking-[-0.02em] text-ink">{title}</h2>
    </div>
  )
}

function Verdict({ good, children }: { good: boolean; children: string }) {
  return (
    <span
      className={
        good
          ? 'inline-flex items-center gap-1 rounded-full border border-success/40 bg-success/10 px-3 py-1 font-mono text-xs font-medium uppercase tracking-[0.08em] text-success'
          : 'inline-flex items-center gap-1 rounded-full border border-danger/40 bg-danger/10 px-3 py-1 font-mono text-xs font-medium uppercase tracking-[0.08em] text-danger'
      }
    >
      {good ? <Check size={13} /> : <X size={13} />} {children}
    </span>
  )
}

function AtsBlock({ ats }: { ats: AtsResult }) {
  return (
    <div className="flex flex-col gap-4">
      <div className="flex flex-wrap items-center gap-4">
        <span className="font-mono text-4xl font-semibold text-ink">{ats.score}</span>
        <span className="text-sm text-muted">/100 de compatibilidade</span>
        <Verdict good={ats.verdict === 'pass'}>{ats.verdict === 'pass' ? 'Passa' : 'Barrado'}</Verdict>
      </div>
      <p className="text-sm text-ink">{ats.reason}</p>
      <div className="overflow-hidden rounded-[10px] border border-line">
        <table className="w-full text-sm">
          <thead className="bg-raised text-left font-mono text-[10.5px] uppercase tracking-[0.1em] text-muted">
            <tr>
              <th className="px-3 py-2 font-medium">Palavra-chave da vaga</th>
              <th className="px-3 py-2 font-medium">No currículo</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-line-soft">
            {ats.keywords.map((keyword) => (
              <tr key={keyword.term}>
                <td className="px-3 py-1.5 text-ink">{keyword.term}</td>
                <td className="px-3 py-1.5">
                  <span
                    className={
                      keyword.status === 'has'
                        ? 'text-success'
                        : keyword.status === 'alias'
                          ? 'text-accent'
                          : 'text-danger'
                    }
                  >
                    {KEYWORD_LABELS[keyword.status]}
                  </span>
                  {keyword.foundAs && <span className="text-ink-soft"> (“{keyword.foundAs}”)</span>}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <div>
        <p className="font-mono text-[10.5px] uppercase tracking-[0.12em] text-muted">O que o robô não consegue ler</p>
        {ats.formatIssues.length === 0 ? (
          <p className="mt-1 flex items-center gap-2 text-sm text-success">
            <Check size={15} /> Nenhum problema de formato encontrado.
          </p>
        ) : (
          <ul className="mt-1 flex flex-col gap-1">
            {ats.formatIssues.map((issue) => (
              <li key={issue} className="flex items-start gap-2 text-sm text-warning">
                <AlertTriangle size={15} className="mt-0.5 shrink-0" /> {issue}
              </li>
            ))}
          </ul>
        )}
      </div>
    </div>
  )
}

function ManagerBlock({ manager }: { manager: ManagerResult }) {
  return (
    <div className="flex flex-col gap-3 text-sm">
      <Verdict good={manager.verdict === 'call'}>{manager.verdict === 'call' ? 'Chamaria' : 'Não chamaria'}</Verdict>
      <p className="text-ink">{manager.reason}</p>
      <dl className="grid gap-x-4 gap-y-1 sm:grid-cols-[auto_1fr]">
        <dt className="text-muted">Pegou primeiro</dt>
        <dd className="text-ink-soft">{manager.firstNoticed}</dd>
        <dt className="text-muted">Passou batido</dt>
        <dd className="text-ink-soft">{manager.missed}</dd>
      </dl>
    </div>
  )
}

export function ReviewPage() {
  const { reviewId = '' } = useParams()
  const [review, setReview] = useState<ResumeReview | null>(null)
  const [draft, setDraft] = useState<ResumeDocument | null>(null)
  const [saving, setSaving] = useState(false)
  const [savedAt, setSavedAt] = useState<string | null>(null)
  const [copied, setCopied] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const poller = useRef<number | null>(null)
  const { applications, track } = useApplications()
  const [tracking, setTracking] = useState(false)

  const load = useCallback(async () => {
    try {
      const current = await resumeApi.review(reviewId)
      setReview(current)
      if (current.rewritten) setDraft((existing) => existing ?? current.rewritten)
      if ((current.step === 'done' || current.step === 'failed') && poller.current) {
        window.clearInterval(poller.current)
        poller.current = null
      }
    } catch (err) {
      setError(err instanceof ApiError ? err.message : String(err))
    }
  }, [reviewId])

  useEffect(() => {
    load()
    poller.current = window.setInterval(load, 3000)
    return () => {
      if (poller.current) window.clearInterval(poller.current)
    }
  }, [load])

  const copyPrompt = async () => {
    const { prompt } = await resumeApi.prompt(reviewId)
    await navigator.clipboard.writeText(prompt)
    setCopied(true)
    window.setTimeout(() => setCopied(false), 2000)
  }

  const save = async () => {
    if (!draft) return
    setSaving(true)
    try {
      await resumeApi.saveRewritten(reviewId, draft)
      setSavedAt(new Date().toLocaleTimeString('pt-BR', { timeStyle: 'short' }))
    } finally {
      setSaving(false)
    }
  }

  const linkedApplication = applications.find(
    (item) => item.reviewId === reviewId || (review?.jobId && item.jobId === review.jobId),
  )

  const markApplied = async () => {
    if (!review) return
    setTracking(true)
    try {
      if (draft) await resumeApi.saveRewritten(reviewId, draft)
      await track(
        review.jobId
          ? { jobId: review.jobId, status: 'applied', reviewId }
          : { jobTitle: review.jobTitle || 'Vaga colada', company: review.company, status: 'applied', reviewId },
      )
    } finally {
      setTracking(false)
    }
  }

  const running = review && review.step !== 'done' && review.step !== 'failed'
  const stillMissing = review?.atsAfter?.keywords.filter((keyword) => keyword.status === 'missing') ?? []
  const placeholders = draft ? countPlaceholders(draft) : 0

  return (
    <div className="flex flex-col gap-6">
      <header className="flex flex-wrap items-start justify-between gap-4">
        <div>
          <Link to="/resume" className="inline-flex items-center gap-1 font-mono text-xs uppercase tracking-[0.12em] text-accent">
            <ArrowLeft size={13} /> 09 · Currículo
          </Link>
          <h1 className="mt-2 text-[30px] font-semibold leading-tight tracking-[-0.03em] text-ink">
            Banca: {review?.jobTitle || 'vaga colada'}
          </h1>
          {review?.company && <p className="mt-1 text-sm text-ink-soft">{review.company}</p>}
        </div>
        {review && (
          <Button variant="secondary" onClick={copyPrompt} leftIcon={copied ? <Check size={16} /> : <Copy size={16} />}>
            {copied ? 'Prompt copiado' : 'Copiar prompt pronto'}
          </Button>
        )}
      </header>

      {error && (
        <Card className="border-danger/40">
          <CardBody className="text-sm text-danger">{error}</CardBody>
        </Card>
      )}

      {review?.step === 'failed' && (
        <Card className="border-danger/40">
          <CardBody className="text-sm text-danger">A banca parou no meio: {review.error}</CardBody>
        </Card>
      )}

      {running && (
        <Card>
          <CardBody className="flex flex-col gap-2">
            <div className="flex items-center justify-between text-sm">
              <span className="text-ink">{STEP_LABELS[review.step]}…</span>
              <span className="font-mono text-xs text-muted">{review.progress}%</span>
            </div>
            <div className="h-2 overflow-hidden rounded-full bg-raised">
              <div className="h-full rounded-full bg-accent transition-[width]" style={{ width: `${review.progress}%` }} />
            </div>
            <p className="text-xs text-muted">Os resultados aparecem aqui conforme cada avaliador termina.</p>
          </CardBody>
        </Card>
      )}

      {review?.ats && (
        <Card>
          <CardHeader>
            <Heading eyebrow="Avaliador 1" title="O filtro automático" />
          </CardHeader>
          <CardBody>
            <AtsBlock ats={review.ats} />
          </CardBody>
        </Card>
      )}

      {review?.manager && (
        <Card>
          <CardHeader>
            <Heading eyebrow="Avaliadora 2" title="A gestora da vaga (30 segundos)" />
          </CardHeader>
          <CardBody>
            <ManagerBlock manager={review.manager} />
          </CardBody>
        </Card>
      )}

      {review && review.readers.length > 0 && (
        <div className="flex flex-col gap-3">
          <Heading eyebrow="Avaliadores 3 a 7" title="Cinco leitores, cada um com seu olhar" />
          <div className="grid gap-3 md:grid-cols-2 xl:grid-cols-3">
            {review.readers.map((reader) => (
              <Card key={reader.role}>
                <CardBody className="flex flex-col gap-2">
                  <div className="flex items-center justify-between gap-2">
                    <span className="text-sm font-semibold text-ink">{reader.role}</span>
                    <span className="font-mono text-sm text-ink-soft">{reader.score}/10</span>
                  </div>
                  <p className="text-sm italic text-ink-soft">“{reader.firstImpression}”</p>
                  <ul className="flex list-disc flex-col gap-1 pl-4 text-sm text-ink">
                    {reader.problems.map((problem) => (
                      <li key={problem}>{problem}</li>
                    ))}
                  </ul>
                </CardBody>
              </Card>
            ))}
          </div>
        </div>
      )}

      {review && review.problems.length > 0 && (
        <Card>
          <CardHeader>
            <Heading eyebrow="Depois da banca" title="Problemas, do mais grave ao menos grave" />
          </CardHeader>
          <CardBody>
            <ol className="flex list-decimal flex-col gap-1.5 pl-5 text-sm text-ink">
              {review.problems.map((problem) => (
                <li key={problem}>{problem}</li>
              ))}
            </ol>
          </CardBody>
        </Card>
      )}

      {review?.atsAfter && review.ats && review.managerAfter && review.manager && (
        <Card>
          <CardHeader>
            <Heading eyebrow="Versão nova na banca" title="Antes → depois" />
          </CardHeader>
          <CardBody className="flex flex-col gap-3 text-sm">
            <div className="flex flex-wrap items-center gap-3">
              <span className="w-32 text-muted">Filtro automático</span>
              <span className="font-mono text-ink">
                {review.ats.score} → {review.atsAfter.score}
              </span>
              <Verdict good={review.atsAfter.verdict === 'pass'}>
                {review.atsAfter.verdict === 'pass' ? 'Passa' : 'Barrado'}
              </Verdict>
            </div>
            <div className="flex flex-wrap items-center gap-3">
              <span className="w-32 text-muted">Gestora</span>
              <span className="text-ink">
                {review.manager.verdict === 'call' ? 'Chamaria' : 'Não chamaria'} →{' '}
              </span>
              <Verdict good={review.managerAfter.verdict === 'call'}>
                {review.managerAfter.verdict === 'call' ? 'Chamaria' : 'Não chamaria'}
              </Verdict>
            </div>
            <p className="text-ink-soft">{review.managerAfter.reason}</p>
            {review.atsAfter.verdict === 'blocked' && stillMissing.length > 0 && (
              <p className="flex items-start gap-2 rounded-[10px] border border-warning/40 bg-warning/10 px-3 py-2 text-warning">
                <AlertTriangle size={15} className="mt-0.5 shrink-0" />
                Ainda faltam {stillMissing.map((keyword) => keyword.term).join(', ')}. São competências que não estão
                no seu currículo, e reescrever não resolve isso. Se for verdade que você não tem, essa vaga provavelmente
                não é pra você agora.
              </p>
            )}
          </CardBody>
        </Card>
      )}

      {draft && (
        <Card>
          <CardHeader className="flex flex-wrap items-center justify-between gap-3">
            <div>
              <Heading eyebrow="Versão nova" title="Currículo corrigido para esta vaga" />
              <p className="mt-0.5 text-sm text-ink-soft">
                Rascunho da IA local, só com fatos do seu currículo. Revise, complete os campos em amarelo e baixe.
              </p>
            </div>
            <div className="flex flex-wrap gap-2">
              <Button variant="secondary" onClick={save} loading={saving} leftIcon={<Save size={16} />}>
                {savedAt ? `Salvo ${savedAt}` : 'Salvar edição'}
              </Button>
              {linkedApplication && linkedApplication.reviewId === reviewId ? (
                <Link
                  to="/applications"
                  className="inline-flex h-10 items-center gap-2 rounded-full border border-accent/40 bg-brand-soft px-4 text-sm font-medium text-accent"
                >
                  <ClipboardCheck size={16} /> {STATUS_LABELS[linkedApplication.status]} com esta versão
                </Link>
              ) : (
                <Button onClick={markApplied} loading={tracking} leftIcon={<Send size={16} />}>
                  Candidatei com esta versão
                </Button>
              )}
            </div>
          </CardHeader>
          <CardBody className="flex flex-col gap-5">
            {placeholders > 0 && (
              <p className="flex items-start gap-2 text-sm text-warning">
                <AlertTriangle size={15} className="mt-0.5 shrink-0" />
                {placeholders} campo(s) [PREENCHER] para completar com dados reais (ou apagar) antes de enviar.
              </p>
            )}
            {review && review.removedClaims.length > 0 && (
              <details className="text-sm text-ink-soft">
                <summary className="flex cursor-pointer items-center gap-2">
                  <Info size={15} className="shrink-0 text-accent" /> {review.removedClaims.length} trecho(s) que a IA
                  inventou foram tirados
                </summary>
                <ul className="mt-2 list-disc pl-8">
                  {review.removedClaims.map((claim) => (
                    <li key={claim}>{claim}</li>
                  ))}
                </ul>
              </details>
            )}
            <ResumeActions resume={draft} />
            <div className="grid gap-6 xl:grid-cols-[minmax(0,1fr)_minmax(0,1.15fr)]">
              <ResumeEditor key={review?.id} resume={draft} onChange={setDraft} />
              <div className="rounded-[14px] bg-raised p-4">
                <ResumePreview resume={draft} />
              </div>
            </div>
          </CardBody>
        </Card>
      )}

      {review && review.questions.length > 0 && (
        <Card>
          <CardHeader>
            <Heading eyebrow="Para a entrevista" title="5 perguntas que vão te fazer" />
          </CardHeader>
          <CardBody>
            <ol className="flex list-decimal flex-col gap-3 pl-5 text-sm">
              {review.questions.map((item) => (
                <li key={item.question}>
                  <p className="font-medium text-ink">{item.question}</p>
                  <p className="mt-0.5 text-ink-soft">{item.tip}</p>
                </li>
              ))}
            </ol>
          </CardBody>
        </Card>
      )}

      {review && !running && (
        <details className="text-sm text-ink-soft">
          <summary className="cursor-pointer">Texto da vaga e do currículo usados</summary>
          <div className="mt-2 grid gap-4 md:grid-cols-2">
            <pre className="max-h-80 overflow-auto whitespace-pre-wrap rounded-[10px] border border-line bg-raised p-3 font-mono text-xs">
              {review.jobText}
            </pre>
            <pre className="max-h-80 overflow-auto whitespace-pre-wrap rounded-[10px] border border-line bg-raised p-3 font-mono text-xs">
              {review.resumeText}
            </pre>
          </div>
        </details>
      )}
    </div>
  )
}
