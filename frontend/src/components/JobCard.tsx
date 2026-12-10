import type { ReactNode } from 'react'
import { Building2, MapPin, ExternalLink, Mail, Globe, Clock } from 'lucide-react'
import { JOB_TYPE_LABELS, SOURCE_LABELS, type Job } from '../api/types'
import { Badge } from './ui/Badge'
import { TrackButton } from './TrackButton'
import { PrepareButton } from './PrepareButton'
import { Button } from './ui/Button'

interface Props {
  job: Job
  onSendEmail?: (job: Job) => void
  aside?: ReactNode
  actions?: ReactNode
  children?: ReactNode
}

function timeAgo(iso: string | null): string {
  if (!iso) return ''
  const d = new Date(iso)
  if (isNaN(d.getTime())) return ''
  const diff = Date.now() - d.getTime()
  const min = Math.floor(diff / 60000)
  if (min < 1) return 'agora'
  if (min < 60) return `há ${min} min`
  const hr = Math.floor(min / 60)
  if (hr < 24) return `há ${hr}h`
  const dy = Math.floor(hr / 24)
  if (dy < 30) return `há ${dy}d`
  const mo = Math.floor(dy / 30)
  return `há ${mo}mo`
}

export function JobCard({ job, onSendEmail, aside, actions, children }: Props) {
  return (
    <article className="group relative rounded-[18px] border border-line bg-surface p-5 transition-colors hover:border-muted">
      <div className="flex items-start justify-between gap-4">
        <div className="min-w-0 flex-1">
          <div className="flex flex-wrap items-center gap-2">
            {job.isRemote ? (
              <Badge variant="remote">
                <Globe className="h-3 w-3" /> Remoto
              </Badge>
            ) : (
              <Badge variant="onsite">
                <MapPin className="h-3 w-3" /> Presencial
              </Badge>
            )}
            {job.jobTypes.map((t) => (
              <Badge key={t} variant="info">
                {JOB_TYPE_LABELS[t]}
              </Badge>
            ))}
            <Badge variant="default" className="ml-auto">
              {SOURCE_LABELS[job.source] ?? job.source}
            </Badge>
          </div>

          <h3 className="mt-3 text-lg font-semibold text-ink line-clamp-2">
            {job.title}
          </h3>

          <div className="mt-1.5 flex flex-wrap items-center gap-x-4 gap-y-1 text-sm text-ink-soft">
            <span className="inline-flex items-center gap-1.5">
              <Building2 className="h-3.5 w-3.5" />
              {job.company || 'Empresa não informada'}
            </span>
            {job.location && (
              <span className="inline-flex items-center gap-1.5">
                <MapPin className="h-3.5 w-3.5" />
                {job.location}
              </span>
            )}
            {job.postedAt && (
              <span className="inline-flex items-center gap-1.5">
                <Clock className="h-3.5 w-3.5" />
                {timeAgo(job.postedAt)}
              </span>
            )}
            {job.salaryText && (
              <span className="rounded bg-success/10 px-2 py-0.5 text-xs font-medium text-success">
                {job.salaryText}
              </span>
            )}
          </div>

          {job.description && (
            <p className="mt-3 text-sm text-ink-soft line-clamp-3">{job.description}</p>
          )}

          {job.tags.length > 0 && (
            <div className="mt-3 flex flex-wrap gap-1.5">
              {job.tags.slice(0, 8).map((t) => (
                <span
                  key={t}
                  className="rounded-md bg-raised px-2 py-0.5 text-xs text-ink-soft"
                >
                  {t}
                </span>
              ))}
            </div>
          )}
        </div>
        {aside}
      </div>

      {children}

      <div className="mt-4 flex flex-wrap items-center gap-2 border-t border-line pt-4">
        <Button
          variant="primary"
          size="sm"
          onClick={() => window.open(job.url, '_blank', 'noopener,noreferrer')}
          rightIcon={<ExternalLink className="h-3.5 w-3.5" />}
        >
          Ver vaga original
        </Button>
        {onSendEmail && (
          <Button
            variant="secondary"
            size="sm"
            onClick={() => onSendEmail(job)}
            leftIcon={<Mail className="h-3.5 w-3.5" />}
          >
            Enviar por e-mail
          </Button>
        )}
        <TrackButton job={job} />
        <PrepareButton job={job} />
        {actions}
        {job.alsoOn.length > 0 && (
          <span className="ml-auto flex flex-wrap items-center gap-2 font-mono text-[11.5px] text-muted">
            também no
            {job.alsoOn.map((listing) => (
              <a
                key={listing.url}
                href={listing.url}
                target="_blank"
                rel="noopener noreferrer"
                className="text-accent underline-offset-2 hover:underline"
              >
                {SOURCE_LABELS[listing.source] ?? listing.source}
              </a>
            ))}
          </span>
        )}
      </div>
    </article>
  )
}
