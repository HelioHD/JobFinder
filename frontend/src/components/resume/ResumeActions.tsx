import { useState } from 'react'
import { AlertTriangle, CheckCircle2, Download, ScanText } from 'lucide-react'
import { ApiError, resumeApi } from '../../api/client'
import type { ReadabilityCheck, ResumeDocument } from '../../api/resumeTypes'
import { Button } from '../ui/Button'

export function ResumeActions({ resume, disabled }: { resume: ResumeDocument; disabled?: boolean }) {
  const [busy, setBusy] = useState<'pdf' | 'docx' | 'check' | null>(null)
  const [check, setCheck] = useState<ReadabilityCheck | null>(null)
  const [error, setError] = useState<string | null>(null)

  const run = async (kind: 'pdf' | 'docx' | 'check') => {
    setBusy(kind)
    setError(null)
    try {
      if (kind === 'check') setCheck(await resumeApi.check(resume))
      else await resumeApi.download(resume, kind)
    } catch (err) {
      setError(err instanceof ApiError ? err.message : String(err))
    } finally {
      setBusy(null)
    }
  }

  return (
    <div className="flex flex-col gap-3">
      <div className="flex flex-wrap gap-2">
        <Button onClick={() => run('pdf')} loading={busy === 'pdf'} disabled={disabled} leftIcon={<Download size={16} />}>
          Baixar PDF
        </Button>
        <Button
          variant="secondary"
          onClick={() => run('docx')}
          loading={busy === 'docx'}
          disabled={disabled}
          leftIcon={<Download size={16} />}
        >
          Baixar Word
        </Button>
        <Button
          variant="ghost"
          onClick={() => run('check')}
          loading={busy === 'check'}
          disabled={disabled}
          leftIcon={<ScanText size={16} />}
        >
          Testar leitura do robô
        </Button>
      </div>
      {error && <p className="text-sm text-danger">{error}</p>}
      {check && (
        <div className="rounded-[10px] border border-line bg-raised px-4 py-3 text-sm">
          {check.ok ? (
            <p className="flex items-center gap-2 text-success">
              <CheckCircle2 size={16} /> O PDF e o Word foram lidos de volta como um filtro leria: nome, contatos,
              seções e empresas, na ordem certa.
            </p>
          ) : (
            <ul className="flex flex-col gap-1">
              {check.issues.map((issue) => (
                <li key={issue} className="flex items-start gap-2 text-warning">
                  <AlertTriangle size={15} className="mt-0.5 shrink-0" /> {issue}
                </li>
              ))}
            </ul>
          )}
          <details className="mt-2">
            <summary className="cursor-pointer font-mono text-xs text-muted">Ver o texto que o robô extraiu</summary>
            <pre className="mt-2 max-h-72 overflow-auto whitespace-pre-wrap font-mono text-xs text-ink-soft">
              {check.extractedText}
            </pre>
          </details>
        </div>
      )}
    </div>
  )
}
