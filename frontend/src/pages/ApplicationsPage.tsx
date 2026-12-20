import { useEffect, useMemo, useState } from 'react'
import { Link } from 'react-router-dom'
import { AlertTriangle, CalendarClock, Download, ExternalLink, FileText, Plus, Trash2 } from 'lucide-react'
import { ApiError, applicationApi, exportUrls } from '../api/client'
import type { Application, ApplicationStats, ApplicationStatus } from '../api/applicationTypes'
import { CLOSED_STATUSES, STATUS_LABELS } from '../api/applicationTypes'
import { Button, DownloadLink } from '../components/ui/Button'
import { Card, CardBody } from '../components/ui/Card'
import { Field } from '../components/ui/Field'
import { Input } from '../components/ui/Input'
import { Modal } from '../components/ui/Modal'
import { Select } from '../components/ui/Select'
import { Textarea } from '../components/ui/Textarea'
import { useApplications } from '../state/ApplicationsContext'

const COLUMNS: { key: string; title: string; statuses: ApplicationStatus[] }[] = [
  { key: 'saved', title: 'Salvas', statuses: ['saved'] },
  { key: 'applied', title: 'Candidatei', statuses: ['applied'] },
  { key: 'process', title: 'Em processo', statuses: ['interview', 'test'] },
  { key: 'offer', title: 'Proposta', statuses: ['offer'] },
  { key: 'closed', title: 'Encerradas', statuses: CLOSED_STATUSES },
]

const STATUS_ORDER: ApplicationStatus[] = [
  'saved',
  'applied',
  'interview',
  'test',
  'offer',
  'hired',
  'rejected',
  'withdrawn',
]

function formatDay(iso: string | null) {
  if (!iso) return ''
  const value = iso.length === 10 ? new Date(`${iso}T12:00:00`) : new Date(iso)
  return value.toLocaleDateString('pt-BR', { day: '2-digit', month: 'short' })
}

function daysAgo(iso: string | null) {
  if (!iso) return null
  return Math.floor((Date.now() - new Date(iso).getTime()) / 86400000)
}

function Stat({ label, value, tone }: { label: string; value: string | number; tone?: 'warning' }) {
  return (
    <Card>
      <CardBody className="flex flex-col gap-1">
        <span className="font-mono text-[10.5px] uppercase tracking-[0.12em] text-muted">{label}</span>
        <span
          className={
            tone === 'warning'
              ? 'font-mono text-2xl font-semibold text-warning'
              : 'font-mono text-2xl font-semibold text-ink'
          }
        >
          {value}
        </span>
      </CardBody>
    </Card>
  )
}

function ApplicationCard({ item, onOpen }: { item: Application; onOpen: () => void }) {
  const { update } = useApplications()
  const applied = daysAgo(item.appliedAt)
  return (
    <div className="flex flex-col gap-2 rounded-[14px] border border-line bg-surface p-3.5 transition-colors hover:border-muted">
      <button type="button" onClick={onOpen} className="text-left">
        <p className="text-sm font-semibold leading-snug text-ink">{item.jobTitle}</p>
        <p className="text-xs text-ink-soft">{[item.company, item.location].filter(Boolean).join(' · ')}</p>
      </button>
      {item.followUpDue && (
        <p className="flex items-start gap-1.5 text-xs text-warning">
          <AlertTriangle size={13} className="mt-px shrink-0" /> {item.followUpReason}
        </p>
      )}
      {item.nextStep && !item.followUpDue && (
        <p className="flex items-start gap-1.5 text-xs text-ink-soft">
          <CalendarClock size={13} className="mt-px shrink-0" />
          {item.nextStep}
          {item.nextStepDate && ` · ${formatDay(item.nextStepDate)}`}
        </p>
      )}
      <div className="flex flex-wrap items-center gap-2">
        <Select
          value={item.status}
          onChange={(e) => update(item.id, { status: e.target.value as ApplicationStatus })}
          className="h-8! w-36! px-2.5! text-xs!"
          aria-label="Situação"
        >
          {STATUS_ORDER.map((status) => (
            <option key={status} value={status}>
              {STATUS_LABELS[status]}
            </option>
          ))}
        </Select>
        {applied !== null && <span className="font-mono text-[11px] text-muted">enviada há {applied}d</span>}
        <span className="ml-auto flex items-center gap-1">
          {item.reviewId && (
            <Link
              to={`/resume/review/${item.reviewId}`}
              title="Currículo usado"
              className="p-1 text-muted hover:text-accent"
            >
              <FileText size={15} />
            </Link>
          )}
          {item.url && (
            <a
              href={item.url}
              target="_blank"
              rel="noopener noreferrer"
              title="Vaga original"
              className="p-1 text-muted hover:text-accent"
            >
              <ExternalLink size={15} />
            </a>
          )}
        </span>
      </div>
    </div>
  )
}

function DetailsModal({ item, onClose }: { item: Application; onClose: () => void }) {
  const { update, remove } = useApplications()
  const [draft, setDraft] = useState({
    nextStep: item.nextStep,
    nextStepDate: item.nextStepDate ?? '',
    contactName: item.contactName,
    contactEmail: item.contactEmail,
    salary: item.salary,
    notes: item.notes,
  })
  const [statusNote, setStatusNote] = useState('')
  const [saving, setSaving] = useState(false)

  const save = async () => {
    setSaving(true)
    try {
      await update(item.id, {
        ...draft,
        nextStepDate: draft.nextStepDate || undefined,
        clearNextStepDate: !draft.nextStepDate,
      })
      onClose()
    } finally {
      setSaving(false)
    }
  }

  const addNote = async () => {
    if (!statusNote.trim()) return
    await update(item.id, { status: item.status, statusNote })
    setStatusNote('')
  }

  const discard = async () => {
    if (window.confirm('Apagar esta candidatura do acompanhamento?')) {
      await remove(item.id)
      onClose()
    }
  }

  const set = (key: keyof typeof draft) => (value: string) => setDraft((current) => ({ ...current, [key]: value }))

  return (
    <Modal
      open
      onClose={onClose}
      title={item.jobTitle}
      description={[item.company, STATUS_LABELS[item.status]].filter(Boolean).join(' · ')}
      size="lg"
      footer={
        <div className="flex w-full items-center justify-between gap-2">
          <Button variant="danger" size="sm" onClick={discard} leftIcon={<Trash2 size={14} />}>
            Apagar
          </Button>
          <div className="flex gap-2">
            <Button variant="ghost" onClick={onClose}>
              Cancelar
            </Button>
            <Button onClick={save} loading={saving}>
              Salvar
            </Button>
          </div>
        </div>
      }
    >
      <div className="flex flex-col gap-4">
        <div className="grid gap-4 sm:grid-cols-[1fr_auto]">
          <Field label="Próximo passo">
            <Input
              value={draft.nextStep}
              onChange={(e) => set('nextStep')(e.target.value)}
              placeholder="Entrevista técnica, mandar follow-up…"
            />
          </Field>
          <Field label="Quando">
            <Input type="date" value={draft.nextStepDate} onChange={(e) => set('nextStepDate')(e.target.value)} />
          </Field>
        </div>
        <div className="grid gap-4 sm:grid-cols-2">
          <Field label="Contato">
            <Input value={draft.contactName} onChange={(e) => set('contactName')(e.target.value)} />
          </Field>
          <Field label="E-mail do contato">
            <Input value={draft.contactEmail} onChange={(e) => set('contactEmail')(e.target.value)} />
          </Field>
        </div>
        <Field label="Salário / proposta">
          <Input value={draft.salary} onChange={(e) => set('salary')(e.target.value)} />
        </Field>
        <Field label="Anotações">
          <Textarea rows={4} value={draft.notes} onChange={(e) => set('notes')(e.target.value)} />
        </Field>
        <div>
          <p className="font-mono text-[10.5px] uppercase tracking-[0.12em] text-muted">Histórico</p>
          <ol className="mt-2 flex flex-col gap-1.5 border-l border-line pl-4">
            {[...item.history].reverse().map((change, index) => (
              <li key={index} className="text-sm">
                <span className="text-ink">{STATUS_LABELS[change.status]}</span>
                <span className="font-mono text-xs text-muted">
                  {' '}
                  · {new Date(change.at).toLocaleString('pt-BR', { dateStyle: 'short', timeStyle: 'short' })}
                </span>
                {change.note && <p className="text-ink-soft">{change.note}</p>}
              </li>
            ))}
          </ol>
          <div className="mt-3 flex gap-2">
            <Input
              value={statusNote}
              onChange={(e) => setStatusNote(e.target.value)}
              placeholder="Registrar algo no histórico (ex.: recrutadora respondeu)"
            />
            <Button variant="secondary" onClick={addNote} disabled={!statusNote.trim()}>
              Registrar
            </Button>
          </div>
        </div>
      </div>
    </Modal>
  )
}

function AddModal({ onClose }: { onClose: () => void }) {
  const { track } = useApplications()
  const [form, setForm] = useState({ jobTitle: '', company: '', url: '', status: 'applied' as ApplicationStatus })
  const [error, setError] = useState<string | null>(null)

  const submit = async () => {
    try {
      await track({ ...form })
      onClose()
    } catch (err) {
      setError(err instanceof ApiError ? err.message : String(err))
    }
  }

  return (
    <Modal
      open
      onClose={onClose}
      title="Adicionar candidatura"
      description="Para vagas que não vieram pelo JobFinder (indicação, Gupy, site da empresa)."
      footer={
        <div className="flex justify-end gap-2">
          <Button variant="ghost" onClick={onClose}>
            Cancelar
          </Button>
          <Button onClick={submit} disabled={!form.jobTitle.trim()}>
            Adicionar
          </Button>
        </div>
      }
    >
      <div className="flex flex-col gap-4">
        <Field label="Cargo" required>
          <Input value={form.jobTitle} onChange={(e) => setForm({ ...form, jobTitle: e.target.value })} />
        </Field>
        <Field label="Empresa">
          <Input value={form.company} onChange={(e) => setForm({ ...form, company: e.target.value })} />
        </Field>
        <Field label="Link da vaga">
          <Input value={form.url} onChange={(e) => setForm({ ...form, url: e.target.value })} />
        </Field>
        <Field label="Situação">
          <Select
            value={form.status}
            onChange={(e) => setForm({ ...form, status: e.target.value as ApplicationStatus })}
          >
            {STATUS_ORDER.map((status) => (
              <option key={status} value={status}>
                {STATUS_LABELS[status]}
              </option>
            ))}
          </Select>
        </Field>
        {error && <p className="text-sm text-danger">{error}</p>}
      </div>
    </Modal>
  )
}

export function ApplicationsPage() {
  const { applications, loaded, reload } = useApplications()
  const [stats, setStats] = useState<ApplicationStats | null>(null)
  const [openId, setOpenId] = useState<string | null>(null)
  const [adding, setAdding] = useState(false)

  useEffect(() => {
    reload()
  }, [reload])

  useEffect(() => {
    applicationApi
      .stats()
      .then(setStats)
      .catch(() => setStats(null))
  }, [applications])

  const columns = useMemo(
    () =>
      COLUMNS.map((column) => ({
        ...column,
        items: applications
          .filter((item) => column.statuses.includes(item.status))
          .sort((a, b) => Number(b.followUpDue) - Number(a.followUpDue)),
      })),
    [applications],
  )
  const open = applications.find((item) => item.id === openId)
  const due = applications.filter((item) => item.followUpDue)

  return (
    <div className="flex flex-col gap-6">
      <header className="flex flex-wrap items-end justify-between gap-4">
        <div>
          <p className="font-mono text-xs uppercase tracking-[0.12em] text-accent">03 · Candidaturas</p>
          <h1 className="mt-2 text-[30px] font-semibold leading-tight tracking-[-0.03em] text-ink">
            Suas candidaturas
          </h1>
          <p className="mt-1 max-w-[65ch] text-sm text-ink-soft">
            Marque “Salvar” ou “Candidatei” em qualquer vaga do app, ou adicione as de fora. O app avisa quando passar
            uma semana sem resposta ou quando chegar a data do próximo passo.
          </p>
        </div>
        <div className="flex items-center gap-2">
          <DownloadLink href={exportUrls.applications()} icon={<Download size={16} />}>
            Exportar CSV
          </DownloadLink>
          <Button onClick={() => setAdding(true)} leftIcon={<Plus size={16} />}>
            Adicionar
          </Button>
        </div>
      </header>

      {stats && (
        <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
          <Stat label="Ativas" value={stats.active} />
          <Stat label="Enviadas na semana" value={stats.appliedThisWeek} />
          <Stat label="Pedem ação" value={stats.followUpsDue} tone={stats.followUpsDue ? 'warning' : undefined} />
          <Stat
            label="Taxa de resposta"
            value={stats.responseRate === null ? '—' : `${Math.round(stats.responseRate * 100)}%`}
          />
        </div>
      )}

      {due.length > 0 && (
        <Card className="border-warning/40">
          <CardBody className="flex flex-col gap-1.5">
            <p className="text-sm font-semibold text-warning">Pedem ação hoje</p>
            {due.map((item) => (
              <button
                type="button"
                key={item.id}
                onClick={() => setOpenId(item.id)}
                className="text-left text-sm text-ink hover:text-accent"
              >
                {item.jobTitle}
                {item.company && <span className="text-ink-soft"> · {item.company}</span>}
                <span className="text-ink-soft"> — {item.followUpReason}</span>
              </button>
            ))}
          </CardBody>
        </Card>
      )}

      {loaded && applications.length === 0 ? (
        <Card>
          <CardBody className="text-sm text-ink-soft">
            Nada por aqui ainda. Use os botões “Salvar” e “Candidatei” nas vagas de{' '}
            <Link to="/matches" className="text-accent underline-offset-2 hover:underline">
              Para você
            </Link>{' '}
            ou de{' '}
            <Link to="/jobs" className="text-accent underline-offset-2 hover:underline">
              Vagas coletadas
            </Link>
            .
          </CardBody>
        </Card>
      ) : (
        <div className="grid grid-cols-[repeat(5,minmax(180px,1fr))] gap-4 overflow-x-auto pb-2">
          {columns.map((column) => (
            <section key={column.key} className="flex min-w-0 flex-col gap-3">
              <h2 className="flex items-center justify-between font-mono text-[11px] uppercase tracking-[0.12em] text-muted">
                {column.title}
                <span className="rounded-full bg-raised px-2 py-0.5 text-ink-soft">{column.items.length}</span>
              </h2>
              {column.items.map((item) => (
                <ApplicationCard key={item.id} item={item} onOpen={() => setOpenId(item.id)} />
              ))}
            </section>
          ))}
        </div>
      )}

      {open && <DetailsModal key={open.id} item={open} onClose={() => setOpenId(null)} />}
      {adding && <AddModal onClose={() => setAdding(false)} />}
    </div>
  )
}
