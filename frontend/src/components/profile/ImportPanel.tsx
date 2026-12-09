import { useEffect, useRef, useState } from 'react'
import { FileArchive, FileText } from 'lucide-react'
import { ApiError, profileApi } from '../../api/client'
import type { MergeMode, ProfileImportResult } from '../../api/profileTypes'
import { Button } from '../ui/Button'
import { Card, CardBody, CardHeader } from '../ui/Card'

interface Props {
  onApply: (result: ProfileImportResult, mode: MergeMode) => void
}

type Pending = 'linkedin' | 'pdf' | null

const count = (n: number, singular: string, plural: string) => n > 0 && `${n} ${n === 1 ? singular : plural}`

export function ImportPanel({ onApply }: Props) {
  const [aiAvailable, setAiAvailable] = useState<boolean | null>(null)
  const [pending, setPending] = useState<Pending>(null)
  const [error, setError] = useState<string | null>(null)
  const [result, setResult] = useState<ProfileImportResult | null>(null)
  const zipInput = useRef<HTMLInputElement>(null)
  const pdfInput = useRef<HTMLInputElement>(null)

  useEffect(() => {
    profileApi
      .aiStatus()
      .then((status) => setAiAvailable(status.available))
      .catch(() => setAiAvailable(false))
  }, [])

  const runImport = async (kind: Exclude<Pending, null>, file: File | undefined) => {
    if (!file) return
    setPending(kind)
    setError(null)
    setResult(null)
    try {
      setResult(kind === 'linkedin' ? await profileApi.importLinkedIn(file) : await profileApi.importPdf(file))
    } catch (err) {
      setError(err instanceof ApiError ? err.message : 'Falha ao importar o arquivo.')
    } finally {
      setPending(null)
    }
  }

  const apply = (mode: MergeMode) => {
    if (!result) return
    onApply(result, mode)
    setResult(null)
  }

  const draft = result?.draft
  const found = draft
    ? [
        draft.fullName && 'nome',
        draft.headline && 'título',
        draft.email && 'e-mail',
        draft.phone && 'telefone',
        draft.location && 'local',
        draft.summary && 'resumo',
        count(draft.skills.length, 'competência', 'competências'),
        count(draft.experiences.length, 'experiência', 'experiências'),
        count(draft.education.length, 'formação', 'formações'),
        count(draft.certifications.length, 'certificação', 'certificações'),
        count(draft.languages.length, 'idioma', 'idiomas'),
      ].filter(Boolean)
    : []

  return (
    <Card>
      <CardHeader className="flex items-center justify-between gap-4">
        <div>
          <h2 className="text-base font-semibold text-ink">Importar</h2>
          <p className="mt-0.5 text-sm text-ink-soft">
            Preenche o perfil a partir do LinkedIn ou do seu currículo. Nada é salvo antes de você revisar.
          </p>
        </div>
        <span className="flex items-center gap-2 whitespace-nowrap font-mono text-[11px] uppercase tracking-[0.08em] text-muted">
          <span
            className={
              'h-2 w-2 rounded-full ' +
              (aiAvailable === null ? 'bg-muted' : aiAvailable ? 'bg-success' : 'bg-danger')
            }
          />
          {aiAvailable === null ? 'IA local…' : aiAvailable ? 'IA local pronta' : 'IA local fora do ar'}
        </span>
      </CardHeader>
      <CardBody className="flex flex-col gap-4">
        <div className="flex flex-wrap gap-3">
          <Button
            variant="secondary"
            leftIcon={<FileArchive className="h-4 w-4" strokeWidth={1.6} />}
            loading={pending === 'linkedin'}
            disabled={pending !== null}
            onClick={() => zipInput.current?.click()}
          >
            ZIP de exportação do LinkedIn
          </Button>
          <Button
            variant="secondary"
            leftIcon={<FileText className="h-4 w-4" strokeWidth={1.6} />}
            loading={pending === 'pdf'}
            disabled={pending !== null}
            onClick={() => pdfInput.current?.click()}
          >
            Currículo ou perfil em PDF
          </Button>
          <input
            ref={zipInput}
            type="file"
            accept=".zip,application/zip"
            hidden
            onChange={(event) => {
              runImport('linkedin', event.target.files?.[0])
              event.target.value = ''
            }}
          />
          <input
            ref={pdfInput}
            type="file"
            accept=".pdf,application/pdf"
            hidden
            onChange={(event) => {
              runImport('pdf', event.target.files?.[0])
              event.target.value = ''
            }}
          />
        </div>

        <p className="text-xs text-muted">
          ZIP: LinkedIn › Configurações › Privacidade de dados › Obter uma cópia dos seus dados. PDF: qualquer
          currículo com texto selecionável, ou o "Salvar como PDF" do seu perfil no LinkedIn.
        </p>

        {pending === 'pdf' && (
          <p className="text-sm text-ink-soft">Lendo o PDF com a IA local. Leva em torno de um minuto.</p>
        )}

        {error && (
          <p className="rounded-lg border border-danger/30 bg-danger/10 px-3 py-2 text-sm text-danger">{error}</p>
        )}

        {result && (
          <div className="flex flex-col gap-3 rounded-xl border border-accent/30 bg-brand-soft/40 p-4">
            <p className="text-sm text-ink">
              <span className="font-mono text-xs uppercase tracking-[0.08em] text-accent">{result.fileName}</span>
              <br />
              {found.length ? `Encontrei: ${found.join(', ')}.` : 'Não encontrei nenhum dado aproveitável.'}
            </p>
            {result.warnings.map((warning) => (
              <p key={warning} className="text-xs text-warning">
                {warning}
              </p>
            ))}
            {found.length > 0 && (
              <div className="flex flex-wrap gap-2">
                <Button size="sm" onClick={() => apply('fillEmpty')}>
                  Preencher só o que está vazio
                </Button>
                <Button size="sm" variant="secondary" onClick={() => apply('replace')}>
                  Substituir pelo importado
                </Button>
                <Button size="sm" variant="ghost" onClick={() => setResult(null)}>
                  Descartar
                </Button>
              </div>
            )}
          </div>
        )}
      </CardBody>
    </Card>
  )
}
