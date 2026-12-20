import type { Job } from './types'
import type { Verdict } from './scoreTypes'

export type ActionKind = 'followUp' | 'upcoming' | 'drafts' | 'savedIdle' | 'sources'

export interface DashboardJob {
  job: Job
  score: number | null
  verdict: Verdict | null
  summary: string
}

export interface DashboardAction {
  kind: ActionKind
  title: string
  detail: string
  link: string
}

export interface SetupStep {
  key: string
  label: string
  detail: string
  link: string
}

export interface DashboardStats {
  newJobs: number
  activeApplications: number
  appliedThisWeek: number
  pendingDrafts: number
  sentToday: number
  sourcesWithProblems: number
}

export interface TodayDashboard {
  generatedAt: string
  windowHours: number
  profileReady: boolean
  lastScrapeAt: string | null
  stats: DashboardStats
  newJobs: DashboardJob[]
  actions: DashboardAction[]
  setup: SetupStep[]
}

export interface DigestSettings {
  enabled: boolean
  hour: number
  recipient: string
  searchBefore: boolean
  skipWhenEmpty: boolean
  lastSentAt: string | null
  lastResult: string
}

export type DigestSettingsUpdate = Partial<Omit<DigestSettings, 'lastSentAt' | 'lastResult'>>

export interface DigestRunResult {
  sent: boolean
  recipient: string
  newJobs: number
  actions: number
  searched: boolean
  message: string
}
