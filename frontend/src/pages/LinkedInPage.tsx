import { useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import { AlertTriangle, Check, Copy, Info, Sparkles } from 'lucide-react'
import { ApiError, linkedinApi } from '../api/client'
import type { Inconsistency, LinkedInAnalysis, LinkedInSuggestions, MarketTerm } from '../api/linkedinTypes'
import { Badge } from '../components/ui/Badge'
import { Button } from '../components/ui/Button'
import { Card, CardBody, CardHeader } from '../components/ui/Card'

const AREA_LABELS: Record<Inconsistency['area'], string> = {
  experience: 'Experiência',
  education: 'Formação',
  skills: 'Competências',
  headline: 'Título',
}

function formatDate(iso: string) {
  return new Date(iso).toLocaleString('pt-BR', { dateStyle: 'short', timeStyle: 'short' })
}

function SectionTitle({ children, hint }: { children: string; hint?: string }) {
  return (
    <div>
      <h2 className="text-lg font-semibold tracking-[-0.02em] text-ink">{children}</h2>
      {hint && <p className="mt-0.5 text-sm text-ink-soft">{hint}</p>}
    </div>
  )
}

function Presence({ present, label }: { present: boolean; label: string }) {
  return (
    <span
      className={
        present
          ? 'inline-flex w-20 items-center justify-center gap-1 rounded-[6px] border border-success/30 bg-success/10 py-0.5 font-mono text-[11px] text-success'
          : 'inline-flex w-20 items-center justify-center gap-1 rounded-[6px] border border-line bg-raised py-0.5 font-mono text-[11px] text-muted'
      }
    >
      {present ? <Check size={12} /> : '—'} {label}
    </span>
  )
}

function TermRow({ term, hasCv }: { term: MarketTerm; hasCv: boolean }) {
  const percent = Math.round(term.share * 100)
  return (
    <li className="flex items-center gap-3 py-2">
      <span className="w-44 truncate text-sm text-ink">{term.term}</span>
      <div className="relative h-2 flex-1 overflow-hidden rounded-full bg-raised">
        <div className="absolute inset-y-0 left-0 rounded-full bg-accent" style={{ width: `${percent}%` }} />
      </div>
      <span className="w-28 whitespace-nowrap text-right font-mono text-xs text-ink-soft">
        {term.jobCount} vagas · {percent}%
      </span>
      <Presence present={term.onLinkedIn} label="LinkedIn" />
      {hasCv && <Presence present={term.onCv} label="CV" />}
    </li>
  )
}

function CopyBlock({ label, text }: { label: string; text: string }) {
  const [copied, setCopied] = useState(false)
  const copy = async () => {
    await navigator.clipboard.writeText(text)
    setCopied(true)
    window.setTimeout(() => setCopied(false), 1500)
  }
  return (
    <div className="flex flex-col gap-2">
      <div className="flex items-center justify-between">
        <span className="font-mono text-[10.5px] font-medium uppercase tracking-[0.12em] text-muted">{label}</span>
        <Button size="sm" variant="ghost" onClick={copy} leftIcon={copied ? <Check size={14} /> : <Copy size={14} />}>
          {copied ? 'Copiado' : 'Copiar'}
        </Button>
      </div>
      <p className="whitespace-pre-line rounded-[10px] border border-line bg-raised px-4 py-3 text-sm leading-relaxed text-ink">
        {text || '—'}
      </p>
    </div>
  )
}

export function LinkedInPage() {
  const [analysis, setAnalysis] = useState<LinkedInAnalysis | null>(null)
  const [suggestions, setSuggestions] = useState<LinkedInSuggestions | null>(null)
  const [generating, setGenerating] = useState(false)
  const [error, setError] = useState<string | null>(null)

  useEffect(() => {
    Promise.all([linkedinApi.analysis(), linkedinApi.suggestions()])
      .then(([current, stored]) => {
        setAnalysis(current)
        setSuggestions(stored)
      })
      .catch((err) => setError(err instanceof ApiError ? err.message : String(err)))
  }, [])

  const generate = async () => {
    setGenerating(true)
    setError(null)
    try {
      setSuggestions(await linkedinApi.generate())
    } catch (err) {
      setError(err instanceof ApiError ? err.message : String(err))
    } finally {
      setGenerating(false)
    }
  }

  const hasCv = Boolean(analysis?.cvSnapshot)
  const missingOnLinkedIn = analysis?.marketTerms.filter((term) => !term.onLinkedIn).length ?? 0

  return (
    <div className="flex flex-col gap-6">
      <header>
        <p className="font-mono text-xs uppercase tracking-[0.12em] text-accent">07 · LinkedIn</p>
        <h1 className="mt-2 text-[30px] font-semibold leading-tight tracking-[-0.03em] text-ink">
          Análise do seu LinkedIn
        </h1>
        <p className="mt-1 max-w-[65ch] text-sm text-ink-soft">
          Compara seu LinkedIn com o que as vagas que você procura pedem e com o seu currículo, e sugere textos
          novos escritos pela IA local a partir dos seus dados.
        </p>
      </header>

      {error && (
        <Card className="border-danger/40">
          <CardBody className="text-sm text-danger">{error}</CardBody>
        </Card>
      )}

      {analysis && !analysis.profileReady && (
        <Card>
          <CardBody>
            <p className="text-sm text-ink">
              Primeiro importe seu LinkedIn e seu currículo em{' '}
              <Link to="/profile" className="text-accent underline-offset-2 hover:underline">
                Meu perfil
              </Link>
              . O ZIP de dados do LinkedIn ou o PDF "Salvar como PDF" do seu perfil servem.
            </p>
          </CardBody>
        </Card>
      )}

      {analysis?.profileReady && (
        <>
          <Card>
            <CardBody className="flex flex-wrap items-center gap-x-6 gap-y-2 text-sm text-ink-soft">
              <span>
                LinkedIn:{' '}
                {analysis.linkedinSnapshot ? (
                  <span className="text-ink">importado em {formatDate(analysis.linkedinSnapshot.importedAt)}</span>
                ) : (
                  <span className="text-warning">não importado</span>
                )}
              </span>
              <span>
                Currículo:{' '}
                {analysis.cvSnapshot ? (
                  <span className="text-ink">importado em {formatDate(analysis.cvSnapshot.importedAt)}</span>
                ) : (
                  <span className="text-warning">não importado</span>
                )}
              </span>
              <span>
                Vagas analisadas: <span className="font-mono text-ink">{analysis.jobsAnalyzed}</span>
              </span>
            </CardBody>
            {analysis.warnings.length > 0 && (
              <CardBody className="flex flex-col gap-1.5 border-t border-line">
                {analysis.warnings.map((warning) => (
                  <p key={warning} className="flex items-start gap-2 text-sm text-warning">
                    <AlertTriangle size={15} className="mt-0.5 shrink-0" /> {warning}
                  </p>
                ))}
              </CardBody>
            )}
          </Card>

          <Card>
            <CardHeader>
              <SectionTitle
                hint={`Termos que mais aparecem nas vagas parecidas com o que você procura. ${missingOnLinkedIn} deles não aparecem no seu LinkedIn.`}
              >
                O que o mercado pede
              </SectionTitle>
            </CardHeader>
            <CardBody>
              {analysis.marketTerms.length === 0 ? (
                <p className="text-sm text-ink-soft">Sem vagas suficientes no banco. Faça uma busca nova.</p>
              ) : (
                <ul className="divide-y divide-line-soft">
                  {analysis.marketTerms.map((term) => (
                    <TermRow key={term.term} term={term} hasCv={hasCv} />
                  ))}
                </ul>
              )}
            </CardBody>
          </Card>

          {analysis.linkedinSnapshot && hasCv && (
            <Card>
              <CardHeader>
                <SectionTitle hint="Recrutador costuma abrir os dois. Diferença de data ou cargo levanta dúvida.">
                  LinkedIn x currículo
                </SectionTitle>
              </CardHeader>
              <CardBody>
                {analysis.inconsistencies.length === 0 ? (
                  <p className="flex items-center gap-2 text-sm text-success">
                    <Check size={15} /> Nenhuma diferença encontrada.
                  </p>
                ) : (
                  <ul className="flex flex-col gap-3">
                    {analysis.inconsistencies.map((issue, index) => (
                      <li key={index} className="flex gap-3">
                        {issue.level === 'warning' ? (
                          <AlertTriangle size={16} className="mt-0.5 shrink-0 text-warning" />
                        ) : (
                          <Info size={16} className="mt-0.5 shrink-0 text-accent" />
                        )}
                        <div className="flex flex-col gap-1">
                          <p className="text-sm text-ink">
                            <Badge className="mr-2">{AREA_LABELS[issue.area]}</Badge>
                            {issue.message}
                          </p>
                          {(issue.linkedinValue || issue.cvValue) && (
                            <div className="grid gap-x-4 gap-y-0.5 font-mono text-xs text-ink-soft sm:grid-cols-[auto_1fr]">
                              {issue.linkedinValue && (
                                <>
                                  <span className="text-muted">LinkedIn</span>
                                  <span>{issue.linkedinValue}</span>
                                </>
                              )}
                              {issue.cvValue && (
                                <>
                                  <span className="text-muted">Currículo</span>
                                  <span>{issue.cvValue}</span>
                                </>
                              )}
                            </div>
                          )}
                        </div>
                      </li>
                    ))}
                  </ul>
                )}
              </CardBody>
            </Card>
          )}

          <Card>
            <CardHeader className="flex flex-wrap items-center justify-between gap-3">
              <SectionTitle hint="Rascunho da IA local a partir dos seus dados. Revise antes de colar no LinkedIn.">
                Textos sugeridos
              </SectionTitle>
              <Button onClick={generate} loading={generating} leftIcon={<Sparkles size={16} />}>
                {suggestions ? 'Gerar de novo' : 'Gerar sugestões'}
              </Button>
            </CardHeader>
            <CardBody className="flex flex-col gap-5">
              {generating && <p className="text-sm text-ink-soft">Escrevendo… costuma levar 15 a 30 segundos.</p>}
              {!suggestions && !generating && (
                <p className="text-sm text-ink-soft">Nenhuma sugestão gerada ainda.</p>
              )}
              {suggestions && (
                <>
                  <p className="font-mono text-xs text-muted">
                    Gerado em {formatDate(suggestions.generatedAt)}
                    {!suggestions.basedOnLinkedIn && ' · sem importação do LinkedIn, baseado no perfil do app'}
                  </p>
                  {suggestions.removedClaims.length > 0 && (
                    <p className="flex items-start gap-2 text-sm text-ink-soft">
                      <Info size={15} className="mt-0.5 shrink-0 text-accent" />
                      Frases com competências que não estão nos seus dados foram removidas:{' '}
                      {suggestions.removedClaims.join(', ')}.
                    </p>
                  )}
                  <CopyBlock label="Título (headline)" text={suggestions.headline} />
                  <CopyBlock label="Sobre" text={suggestions.about} />
                  {suggestions.experiences.map((experience) => (
                    <CopyBlock
                      key={`${experience.company}-${experience.title}`}
                      label={`${experience.title} · ${experience.company}`}
                      text={experience.description}
                    />
                  ))}
                  {suggestions.skillsToAdd.length > 0 && (
                    <div className="flex flex-col gap-2">
                      <span className="font-mono text-[10.5px] font-medium uppercase tracking-[0.12em] text-muted">
                        Competências pra adicionar
                      </span>
                      <div className="flex flex-wrap gap-2">
                        {suggestions.skillsToAdd.map((skill) => (
                          <Badge key={skill} variant="info">
                            {skill}
                          </Badge>
                        ))}
                      </div>
                    </div>
                  )}
                </>
              )}
            </CardBody>
          </Card>
        </>
      )}
    </div>
  )
}
