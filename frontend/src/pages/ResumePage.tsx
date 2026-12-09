import { useEffect, useState } from 'react'
import { Link, useNavigate } from 'react-router-dom'
import { Gavel, Trash2 } from 'lucide-react'
import { ApiError, resumeApi } from '../api/client'
import type { ResumeDocument, ReviewSummary } from '../api/resumeTypes'
import { STEP_LABELS } from '../api/resumeTypes'
import { ResumeActions } from '../components/resume/ResumeActions'
import { ResumePreview } from '../components/resume/ResumePreview'
import { Badge } from '../components/ui/Badge'
import { Button } from '../components/ui/Button'
import { Card, CardBody, CardHeader } from '../components/ui/Card'
import { Field } from '../components/ui/Field'
import { Input } from '../components/ui/Input'
import { Textarea } from '../components/ui/Textarea'

function formatDate(iso: string) {
  return new Date(iso).toLocaleString('pt-BR', { dateStyle: 'short', timeStyle: 'short' })
}

function ScoreChange({ before, after }: { before: number | null; after: number | null }) {
  if (before === null) return <span className="font-mono text-xs text-muted">—</span>
  return (
    <span className="font-mono text-xs text-ink-soft">
      filtro {before}
      {after !== null && <> → {after}</>}
    </span>
  )
}

export function ResumePage() {
  const navigate = useNavigate()
  const [base, setBase] = useState<ResumeDocument | null>(null)
  const [reviews, setReviews] = useState<ReviewSummary[]>([])
  const [jobTitle, setJobTitle] = useState('')
  const [company, setCompany] = useState('')
  const [jobText, setJobText] = useState('')
  const [starting, setStarting] = useState(false)
  const [error, setError] = useState<string | null>(null)

  useEffect(() => {
    Promise.all([resumeApi.base(), resumeApi.reviews()])
      .then(([resume, list]) => {
        setBase(resume)
        setReviews(list)
      })
      .catch((err) => setError(err instanceof ApiError ? err.message : String(err)))
  }, [])

  const start = async () => {
    setStarting(true)
    setError(null)
    try {
      const review = await resumeApi.startReview({ jobTitle, company, jobText })
      navigate(`/resume/review/${review.id}`)
    } catch (err) {
      setError(err instanceof ApiError ? err.message : String(err))
      setStarting(false)
    }
  }

  const remove = async (id: string) => {
    await resumeApi.deleteReview(id)
    setReviews((current) => current.filter((review) => review.id !== id))
  }

  const empty = base && !base.fullName && base.experiences.length === 0

  return (
    <div className="flex flex-col gap-6">
      <header>
        <p className="font-mono text-xs uppercase tracking-[0.12em] text-accent">07 · Currículo</p>
        <h1 className="mt-2 text-[30px] font-semibold leading-tight tracking-[-0.03em] text-ink">Currículo e banca</h1>
        <p className="mt-1 max-w-[65ch] text-sm text-ink-soft">
          Gera seu currículo num formato que os filtros automáticos de RH leem sem erro, e põe ele na frente de uma
          banca de sete avaliadores para cada vaga, com uma versão nova corrigida no fim.
        </p>
      </header>

      {error && (
        <Card className="border-danger/40">
          <CardBody className="text-sm text-danger">{error}</CardBody>
        </Card>
      )}

      <Card>
        <CardHeader>
          <h2 className="text-lg font-semibold tracking-[-0.02em] text-ink">Banca por vaga</h2>
          <p className="mt-0.5 text-sm text-ink-soft">
            Abra pela aba{' '}
            <Link to="/matches" className="text-accent underline-offset-2 hover:underline">
              Para você
            </Link>{' '}
            (botão “Banca do currículo” em cada vaga) ou cole aqui o anúncio de qualquer vaga. Leva de 2 a 5 minutos.
          </p>
        </CardHeader>
        <CardBody className="flex flex-col gap-4">
          <div className="grid gap-4 sm:grid-cols-2">
            <Field label="Cargo">
              <Input value={jobTitle} onChange={(e) => setJobTitle(e.target.value)} placeholder="Desenvolvedor Backend" />
            </Field>
            <Field label="Empresa">
              <Input value={company} onChange={(e) => setCompany(e.target.value)} />
            </Field>
          </div>
          <Field label="Anúncio da vaga" hint="Cole o texto inteiro: requisitos, atividades e diferenciais.">
            <Textarea rows={7} value={jobText} onChange={(e) => setJobText(e.target.value)} />
          </Field>
          <div>
            <Button
              onClick={start}
              loading={starting}
              disabled={jobText.trim().length < 150}
              leftIcon={<Gavel size={16} />}
            >
              Chamar a banca
            </Button>
          </div>
          {reviews.length > 0 && (
            <ul className="divide-y divide-line-soft border-t border-line pt-2">
              {reviews.map((review) => (
                <li key={review.id} className="flex flex-wrap items-center gap-3 py-2.5">
                  <Link to={`/resume/review/${review.id}`} className="min-w-0 flex-1 text-sm text-ink hover:text-accent">
                    <span className="font-medium">{review.jobTitle || 'Vaga colada'}</span>
                    {review.company && <span className="text-ink-soft"> · {review.company}</span>}
                  </Link>
                  <ScoreChange before={review.atsBefore} after={review.atsAfter} />
                  <Badge variant={review.step === 'done' ? 'success' : review.step === 'failed' ? 'warning' : 'info'}>
                    {STEP_LABELS[review.step]}
                  </Badge>
                  <span className="font-mono text-xs text-muted">{formatDate(review.createdAt)}</span>
                  <Button variant="ghost" size="sm" onClick={() => remove(review.id)} aria-label="Apagar análise">
                    <Trash2 size={14} />
                  </Button>
                </li>
              ))}
            </ul>
          )}
        </CardBody>
      </Card>

      <Card>
        <CardHeader>
          <h2 className="text-lg font-semibold tracking-[-0.02em] text-ink">Currículo base</h2>
          <p className="mt-0.5 text-sm text-ink-soft">
            Montado a partir de{' '}
            <Link to="/profile" className="text-accent underline-offset-2 hover:underline">
              Meu perfil
            </Link>
            : uma coluna, títulos padrão, sem tabela, ícone ou foto. Para mudar o conteúdo, edite o perfil.
          </p>
        </CardHeader>
        <CardBody className="flex flex-col gap-5">
          {empty ? (
            <p className="text-sm text-ink-soft">Seu perfil está vazio. Importe o currículo ou o LinkedIn em Meu perfil.</p>
          ) : (
            base && (
              <>
                <ResumeActions resume={base} />
                <div className="rounded-[14px] bg-raised p-6">
                  <ResumePreview resume={base} />
                </div>
              </>
            )
          )}
        </CardBody>
      </Card>
    </div>
  )
}
