import { useState } from 'react'
import { Link } from 'react-router-dom'
import { Bookmark, ClipboardCheck, Send } from 'lucide-react'
import { STATUS_LABELS } from '../api/applicationTypes'
import type { Job } from '../api/types'
import { useApplications } from '../state/ApplicationsContext'
import { Button } from './ui/Button'

export function TrackButton({ job }: { job: Job }) {
  const { byJob, track } = useApplications()
  const [busy, setBusy] = useState<'saved' | 'applied' | null>(null)
  const application = byJob.get(job.id)

  if (application) {
    return (
      <Link
        to="/applications"
        className="inline-flex h-8 items-center gap-1.5 rounded-full border border-accent/40 bg-brand-soft px-3 text-xs font-medium text-accent hover:border-accent"
      >
        <ClipboardCheck className="h-3.5 w-3.5" /> {STATUS_LABELS[application.status]}
      </Link>
    )
  }

  const add = async (status: 'saved' | 'applied') => {
    setBusy(status)
    try {
      await track({
        jobId: job.id,
        jobTitle: job.title,
        company: job.company,
        url: job.url,
        location: job.location,
        source: job.source,
        status,
      })
    } finally {
      setBusy(null)
    }
  }

  return (
    <>
      <Button
        variant="ghost"
        size="sm"
        leftIcon={<Bookmark className="h-3.5 w-3.5" />}
        loading={busy === 'saved'}
        disabled={busy !== null}
        onClick={() => add('saved')}
      >
        Salvar
      </Button>
      <Button
        variant="ghost"
        size="sm"
        leftIcon={<Send className="h-3.5 w-3.5" />}
        loading={busy === 'applied'}
        disabled={busy !== null}
        onClick={() => add('applied')}
      >
        Candidatei
      </Button>
    </>
  )
}
