import type {
  FilterRunResult,
  HealthStatus,
  JobFilter,
  JobsListResponse,
  SavedFilter,
  SavedFilterCreate,
  SavedFilterUpdate,
  ScrapeResult,
  SettingsStatus,
  SourceHealth,
  SourceInfo,
} from './types'
import type {
  CourseFilter,
  CourseScrapeResult,
  CourseSourceInfo,
  CoursesListResponse,
} from './courseTypes'
import type { CandidateProfile, ProfileImportResult } from './profileTypes'
import type { Application, ApplicationCreate, ApplicationStats, ApplicationUpdate } from './applicationTypes'
import type { LinkedInAnalysis, LinkedInSuggestions } from './linkedinTypes'
import type {
  ReadabilityCheck,
  ResumeDocument,
  ResumeReview,
  ReviewRequest,
  ReviewSummary,
} from './resumeTypes'
import type { RankedJob, RankedJobsResponse, ScoringStatus } from './scoreTypes'
import type { DraftUpdate, EmailDraft, JobWithEmail, OutboxStatus } from './outboxTypes'
import type { DigestRunResult, DigestSettings, DigestSettingsUpdate, TodayDashboard } from './dashboardTypes'

const BASE_URL = import.meta.env.VITE_API_BASE_URL ?? '/api'

class ApiError extends Error {
  status: number
  constructor(status: number, message: string) {
    super(message)
    this.status = status
  }
}

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const res = await fetch(`${BASE_URL}${path}`, {
    headers: {
      'Content-Type': 'application/json',
      ...(init?.headers ?? {}),
    },
    ...init,
  })
  if (!res.ok) {
    let detail = res.statusText
    try {
      const body = await res.json()
      detail = body?.detail ?? JSON.stringify(body)
    } catch {
      // Non-JSON error body: keep statusText.
    }
    throw new ApiError(res.status, detail)
  }
  return res.json() as Promise<T>
}

async function upload<T>(path: string, file: File): Promise<T> {
  const body = new FormData()
  body.append('file', file)
  const res = await fetch(`${BASE_URL}${path}`, { method: 'POST', body })
  if (!res.ok) {
    let detail = res.statusText
    try {
      detail = (await res.json())?.detail ?? detail
    } catch {
      // Non-JSON error body: keep statusText.
    }
    throw new ApiError(res.status, detail)
  }
  return res.json() as Promise<T>
}

export const api = {
  health: () => request<HealthStatus>('/health'),
  listSources: () => request<SourceInfo[]>('/sources'),
  sourcesHealth: () => request<SourceHealth[]>('/sources/health'),
  checkSource: (source: string, keyword: string) =>
    request<SourceHealth>(`/sources/${source}/check`, {
      method: 'POST',
      body: JSON.stringify({ keyword }),
    }),
  scrape: (filter: JobFilter) =>
    request<ScrapeResult>('/scrape', {
      method: 'POST',
      body: JSON.stringify(filter),
    }),
  searchExisting: (filter: JobFilter) =>
    request<ScrapeResult>('/jobs/search', {
      method: 'POST',
      body: JSON.stringify(filter),
    }),
  listJobs: (limit = 50, offset = 0) =>
    request<JobsListResponse>(`/jobs?limit=${limit}&offset=${offset}`),

  getSettings: () => request<SettingsStatus>('/settings'),
  testEmail: (to?: string) =>
    request<{ sent: boolean; to: string; at: string }>('/filters/test-email', {
      method: 'POST',
      body: JSON.stringify(to ? { to } : {}),
    }),

  listFilters: () => request<SavedFilter[]>('/filters'),
  getFilter: (id: string) => request<SavedFilter>(`/filters/${id}`),
  createFilter: (payload: SavedFilterCreate) =>
    request<SavedFilter>('/filters', {
      method: 'POST',
      body: JSON.stringify(payload),
    }),
  updateFilter: (id: string, payload: SavedFilterUpdate) =>
    request<SavedFilter>(`/filters/${id}`, {
      method: 'PATCH',
      body: JSON.stringify(payload),
    }),
  deleteFilter: (id: string) =>
    request<{ deleted: string }>(`/filters/${id}`, { method: 'DELETE' }),
  runFilterNow: (id: string) =>
    request<FilterRunResult>(`/filters/${id}/run-now`, { method: 'POST' }),
  resetFilterSent: (id: string) =>
    request<{ reset: string }>(`/filters/${id}/reset-sent`, { method: 'POST' }),
}

export const courseApi = {
  listSources: () => request<CourseSourceInfo[]>('/course-sources'),
  scrape: (filter: CourseFilter) =>
    request<CourseScrapeResult>('/courses/scrape', {
      method: 'POST',
      body: JSON.stringify(filter),
    }),
  searchExisting: (filter: CourseFilter) =>
    request<CourseScrapeResult>('/courses/search', {
      method: 'POST',
      body: JSON.stringify(filter),
    }),
  listCourses: (limit = 50, offset = 0) =>
    request<CoursesListResponse>(`/courses?limit=${limit}&offset=${offset}`),
}

export const profileApi = {
  get: () => request<CandidateProfile>('/profile'),
  save: (profile: CandidateProfile) =>
    request<CandidateProfile>('/profile', {
      method: 'PUT',
      body: JSON.stringify(profile),
    }),
  aiStatus: () => request<{ available: boolean }>('/profile/ai-status'),
  importLinkedIn: (file: File) => upload<ProfileImportResult>('/profile/import/linkedin', file),
  importPdf: (file: File) => upload<ProfileImportResult>('/profile/import/pdf', file),
}

export const scoreApi = {
  ranked: (limit = 50, offset = 0, minScore = 0, maxAgeDays = 30) =>
    request<RankedJobsResponse>(
      `/scores/ranked?limit=${limit}&offset=${offset}&minScore=${minScore}&maxAgeDays=${maxAgeDays}`,
    ),
  status: () => request<ScoringStatus>('/scores/status'),
  run: (limit: number, maxAgeDays: number) =>
    request<ScoringStatus>('/scores/run', {
      method: 'POST',
      body: JSON.stringify({ limit, maxAgeDays }),
    }),
  rescore: (jobId: string) => request<RankedJob>(`/scores/${jobId}/rescore`, { method: 'POST' }),
}

export { ApiError }

export const linkedinApi = {
  analysis: () => request<LinkedInAnalysis>('/linkedin/analysis'),
  suggestions: () => request<LinkedInSuggestions | null>('/linkedin/suggestions'),
  generate: () => request<LinkedInSuggestions>('/linkedin/suggestions', { method: 'POST' }),
}

async function downloadFile(path: string, body: unknown, fallbackName: string): Promise<void> {
  const res = await fetch(`${BASE_URL}${path}`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(body),
  })
  if (!res.ok) throw new ApiError(res.status, res.statusText)
  const disposition = res.headers.get('Content-Disposition') ?? ''
  const name = /filename="([^"]+)"/.exec(disposition)?.[1] ?? fallbackName
  const url = URL.createObjectURL(await res.blob())
  const link = document.createElement('a')
  link.href = url
  link.download = name
  link.click()
  URL.revokeObjectURL(url)
}

export const resumeApi = {
  base: () => request<ResumeDocument>('/resume/base'),
  download: (resume: ResumeDocument, format: 'pdf' | 'docx') =>
    downloadFile(`/resume/render?format=${format}`, resume, `curriculo.${format}`),
  check: (resume: ResumeDocument) =>
    request<ReadabilityCheck>('/resume/check', { method: 'POST', body: JSON.stringify(resume) }),
  reviews: () => request<ReviewSummary[]>('/reviews'),
  review: (id: string) => request<ResumeReview>(`/reviews/${id}`),
  startReview: (payload: ReviewRequest) =>
    request<ResumeReview>('/reviews', { method: 'POST', body: JSON.stringify(payload) }),
  saveRewritten: (id: string, resume: ResumeDocument) =>
    request<ResumeReview>(`/reviews/${id}/resume`, { method: 'PUT', body: JSON.stringify(resume) }),
  prompt: (id: string) => request<{ prompt: string }>(`/reviews/${id}/prompt`),
  deleteReview: (id: string) => request<{ deleted: string }>(`/reviews/${id}`, { method: 'DELETE' }),
}

export const applicationApi = {
  list: () => request<Application[]>('/applications'),
  stats: () => request<ApplicationStats>('/applications/stats'),
  create: (payload: ApplicationCreate) =>
    request<Application>('/applications', { method: 'POST', body: JSON.stringify(payload) }),
  update: (id: string, change: ApplicationUpdate) =>
    request<Application>(`/applications/${id}`, { method: 'PATCH', body: JSON.stringify(change) }),
  remove: (id: string) => request<{ deleted: string }>(`/applications/${id}`, { method: 'DELETE' }),
}

export const outboxApi = {
  status: () => request<OutboxStatus>('/outbox/status'),
  drafts: () => request<EmailDraft[]>('/outbox/drafts'),
  jobsWithEmail: () => request<JobWithEmail[]>('/outbox/jobs-with-email'),
  prepare: (jobId: string) =>
    request<EmailDraft>('/outbox/drafts', { method: 'POST', body: JSON.stringify({ jobId }) }),
  update: (id: string, change: DraftUpdate) =>
    request<EmailDraft>(`/outbox/drafts/${id}`, { method: 'PATCH', body: JSON.stringify(change) }),
  send: (id: string) => request<EmailDraft>(`/outbox/drafts/${id}/send`, { method: 'POST' }),
  appliedElsewhere: (id: string) =>
    request<EmailDraft>(`/outbox/drafts/${id}/applied-elsewhere`, { method: 'POST' }),
  discard: (id: string) => request<{ deleted: string }>(`/outbox/drafts/${id}`, { method: 'DELETE' }),
  attachmentUrl: (id: string) => `${BASE_URL}/outbox/drafts/${id}/attachment`,
}

export const dashboardApi = {
  today: (windowHours = 24) => request<TodayDashboard>(`/dashboard/today?windowHours=${windowHours}`),
  digest: () => request<DigestSettings>('/dashboard/digest'),
  updateDigest: (change: DigestSettingsUpdate) =>
    request<DigestSettings>('/dashboard/digest', {
      method: 'PUT',
      body: JSON.stringify(change),
    }),
  sendDigestNow: () => request<DigestRunResult>('/dashboard/digest/send-now', { method: 'POST' }),
}

export const exportUrls = {
  jobs: (maxAgeDays = 30) => `${BASE_URL}/export/jobs.csv?maxAgeDays=${maxAgeDays}`,
  applications: () => `${BASE_URL}/export/applications.csv`,
}
