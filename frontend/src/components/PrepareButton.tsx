import { useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { PenLine } from 'lucide-react'
import { ApiError, outboxApi } from '../api/client'
import type { Job } from '../api/types'
import { useApplications } from '../state/ApplicationsContext'
import { Button } from './ui/Button'

export function PrepareButton({ job }: { job: Job }) {
  const navigate = useNavigate()
  const { byJob } = useApplications()
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const application = byJob.get(job.id)

  if (application && application.status !== 'saved') return null

  const prepare = async () => {
    setBusy(true)
    setError(null)
    try {
      const draft = await outboxApi.prepare(job.id)
      navigate(`/outbox#draft-${draft.id}`)
    } catch (err) {
      setError(err instanceof ApiError ? err.message : String(err))
      setBusy(false)
    }
  }

  return (
    <>
      <Button
        variant="ghost"
        size="sm"
        leftIcon={<PenLine className="h-3.5 w-3.5" />}
        loading={busy}
        onClick={prepare}
        title="A IA escreve o e-mail de candidatura; nada sai sem você aprovar"
      >
        {busy ? 'Escrevendo…' : 'Preparar candidatura'}
      </Button>
      {error && <span className="basis-full text-xs text-danger">{error}</span>}
    </>
  )
}
