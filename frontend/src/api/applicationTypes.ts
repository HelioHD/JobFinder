export type ApplicationStatus =
  | 'saved'
  | 'applied'
  | 'interview'
  | 'test'
  | 'offer'
  | 'hired'
  | 'rejected'
  | 'withdrawn'

export interface StatusChange {
  status: ApplicationStatus
  at: string
  note: string
}

export interface Application {
  id: string
  jobId: string | null
  jobTitle: string
  company: string
  url: string
  source: string
  location: string
  status: ApplicationStatus
  appliedAt: string | null
  nextStep: string
  nextStepDate: string | null
  contactName: string
  contactEmail: string
  salary: string
  notes: string
  reviewId: string | null
  history: StatusChange[]
  createdAt: string
  updatedAt: string
  daysSinceUpdate: number
  followUpDue: boolean
  followUpReason: string
}

export interface ApplicationCreate {
  jobId?: string
  jobTitle?: string
  company?: string
  url?: string
  location?: string
  source?: string
  status?: ApplicationStatus
  reviewId?: string
  notes?: string
}

export interface ApplicationUpdate {
  status?: ApplicationStatus
  statusNote?: string
  nextStep?: string
  nextStepDate?: string
  clearNextStepDate?: boolean
  contactName?: string
  contactEmail?: string
  salary?: string
  notes?: string
  reviewId?: string
}

export interface ApplicationStats {
  byStatus: Record<string, number>
  active: number
  appliedThisWeek: number
  followUpsDue: number
  responseRate: number | null
}

export const STATUS_LABELS: Record<ApplicationStatus, string> = {
  saved: 'Salva',
  applied: 'Candidatei',
  interview: 'Entrevista',
  test: 'Teste / case',
  offer: 'Proposta',
  hired: 'Contratado',
  rejected: 'Não passou',
  withdrawn: 'Desisti',
}

export const CLOSED_STATUSES: ApplicationStatus[] = ['hired', 'rejected', 'withdrawn']
