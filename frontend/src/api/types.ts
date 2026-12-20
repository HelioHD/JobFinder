export type JobType =
  | 'full_time'
  | 'part_time'
  | 'freelance'
  | 'contract'
  | 'internship'
  | 'temporary'
  | 'unknown'

export type LocationMode =
  | 'on_site_region'
  | 'hybrid_region'
  | 'remote_brazil'
  | 'remote_worldwide'
  | 'any'

export type Seniority =
  | 'intern'
  | 'junior'
  | 'mid'
  | 'senior'
  | 'lead'
  | 'unknown'

export type JobSource =
  | 'arbeitnow'
  | 'infojobs'
  | 'remotive'
  | 'linkedin'
  | 'google_jobs'
  | 'vagas_com'
  | 'trampos'
  | 'weworkremotely'
  | 'indeed'
  | 'gupy'

export interface JobListing {
  source: JobSource
  url: string
}

export interface Job {
  id: string
  source: JobSource
  title: string
  company: string
  location: string
  isRemote: boolean
  jobTypes: JobType[]
  seniority: Seniority
  description: string
  descriptionHtml: string
  url: string
  tags: string[]
  salaryText: string | null
  postedAt: string | null
  scrapedAt: string
  alsoOn: JobListing[]
}

export type KeywordMatch = 'any' | 'all'
export type KeywordScope = 'title_only' | 'title_or_short' | 'everywhere'

export interface JobFilter {
  keywords: string[]
  keywordMatch: KeywordMatch
  keywordScope: KeywordScope
  excludeKeywords: string[]
  jobTypes: JobType[]
  locationMode: LocationMode
  region: string | null
  seniorities: Seniority[]
  minSalary: number | null
  postedWithinDays: number | null
  sources: JobSource[]
  sortBy: 'recent' | 'relevance'
  limit: number
}

export interface ScrapeResult {
  totalFound: number
  newJobs: number
  sourcesUsed: JobSource[]
  jobs: Job[]
  errors: string[]
}

export interface SourceInfo {
  id: JobSource
  name: string
  description: string
  enabled: boolean
}

export interface JobsListResponse {
  total: number
  limit: number
  offset: number
  items: Job[]
}

export type AlertFrequency = 'hourly' | 'every_4h' | 'daily' | 'weekly'

export interface SavedFilter {
  id: string
  name: string
  filter: JobFilter
  alertEnabled: boolean
  alertFrequency: AlertFrequency
  recipientEmail: string | null
  onlyNew: boolean
  lastRunAt: string | null
  lastEmailAt: string | null
  lastRunStatus: string | null
  totalEmailsSent: number
  createdAt: string
  updatedAt: string
}

export interface SavedFilterCreate {
  name: string
  filter: JobFilter
  alertEnabled: boolean
  alertFrequency: AlertFrequency
  recipientEmail?: string | null
  onlyNew: boolean
}

export interface SavedFilterUpdate {
  name?: string
  filter?: JobFilter
  alertEnabled?: boolean
  alertFrequency?: AlertFrequency
  recipientEmail?: string | null
  onlyNew?: boolean
}

export interface FilterRunResult {
  filterId: string
  filterName: string
  totalFound: number
  newJobsForFilter: number
  emailed: boolean
  emailRecipient: string | null
  errors: string[]
  ranAt: string
}

export interface ScheduledJob {
  id: string
  name: string
  nextRunTime: string | null
}

export interface SettingsStatus {
  email: {
    configured: boolean
    user: string
    maskedPassword: string
    defaultRecipient: string
    smtpHost: string
    smtpPort: number
  }
  scheduler: {
    running: boolean
    scheduledJobs: ScheduledJob[]
  }
}

export interface HealthStatus {
  status: string
  version: string
  emailConfigured: boolean
  schedulerRunning: boolean
  registeredSources: string[]
}

export const DEFAULT_FILTER: JobFilter = {
  keywords: [],
  keywordMatch: 'any',
  keywordScope: 'title_or_short',
  excludeKeywords: [],
  jobTypes: [],
  locationMode: 'any',
  region: null,
  seniorities: [],
  minSalary: null,
  postedWithinDays: null,
  sources: [],
  sortBy: 'recent',
  limit: 50,
}

export const KEYWORD_MATCH_LABELS: Record<KeywordMatch, string> = {
  any: 'Qualquer uma das palavras',
  all: 'Todas as palavras',
}

export const KEYWORD_SCOPE_LABELS: Record<KeywordScope, string> = {
  title_only: 'Só no título e tags (estrito)',
  title_or_short: 'Título, tags e início da descrição',
  everywhere: 'Em qualquer parte da vaga (mais permissivo)',
}

export const JOB_TYPE_LABELS: Record<JobType, string> = {
  full_time: 'Full-time',
  part_time: 'Part-time',
  freelance: 'Freelancer',
  contract: 'Contrato / PJ',
  internship: 'Estágio',
  temporary: 'Temporário',
  unknown: 'Não informado',
}

export const LOCATION_MODE_LABELS: Record<LocationMode, string> = {
  any: 'Qualquer (sem filtro)',
  on_site_region: 'Presencial em região',
  hybrid_region: 'Híbrido em região',
  remote_brazil: 'Remoto (Brasil)',
  remote_worldwide: 'Remoto (Mundo)',
}

export const SENIORITY_LABELS: Record<Seniority, string> = {
  intern: 'Estagiário',
  junior: 'Júnior',
  mid: 'Pleno',
  senior: 'Sênior',
  lead: 'Lead / Staff',
  unknown: 'Não informado',
}

export const SOURCE_LABELS: Record<JobSource, string> = {
  arbeitnow: 'Arbeitnow',
  infojobs: 'InfoJobs',
  remotive: 'Remotive',
  linkedin: 'LinkedIn',
  google_jobs: 'Google Jobs',
  vagas_com: 'Vagas.com',
  trampos: 'Trampos.co',
  weworkremotely: 'We Work Remotely',
  indeed: 'Indeed Brasil',
  gupy: 'Gupy',
}

export const ALERT_FREQ_LABELS: Record<AlertFrequency, string> = {
  hourly: 'A cada hora',
  every_4h: 'A cada 4 horas',
  daily: 'Diariamente (manhã)',
  weekly: 'Semanalmente (segunda)',
}

export type SourceHealthStatus = 'ok' | 'empty' | 'failing' | 'never' | 'disabled'

export interface SourceRun {
  startedAt: string
  durationMs: number
  ok: boolean
  jobCount: number
  error: string | null
}

export interface SourceHealth {
  source: JobSource
  name: string
  enabled: boolean
  status: SourceHealthStatus
  lastRunAt: string | null
  lastSuccessAt: string | null
  lastJobCount: number | null
  lastError: string | null
  lastErrorAt: string | null
  consecutiveFailures: number
  runs: number
  successRate: number | null
  averageJobs: number | null
  averageDurationMs: number | null
  recent: SourceRun[]
}
