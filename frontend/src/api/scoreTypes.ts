import type { Job } from './types'

export type Verdict = 'strong' | 'good' | 'weak' | 'no'

export interface AiAssessment {
  score: number
  verdict: Verdict
  summary: string
  matches: string[]
  gaps: string[]
  dealBreakersFound: string[]
}

export interface JobScore {
  jobId: string
  profileHash: string
  quickScore: number
  quickReasons: string[]
  ai: AiAssessment | null
  descriptionMissing: boolean
  aiError: string | null
  scoredAt: string
}

export interface RankedJob {
  job: Job
  score: JobScore
  finalScore: number
}

export interface RankedJobsResponse {
  total: number
  scoredByAi: number
  profileReady: boolean
  items: RankedJob[]
}

export interface ScoringStatus {
  running: boolean
  total: number
  done: number
  failed: number
  enriched: number
  currentTitle: string
  startedAt: string | null
  finishedAt: string | null
  lastError: string
}

export const VERDICT_LABELS: Record<Verdict, string> = {
  strong: 'Candidate-se',
  good: 'Vale tentar',
  weak: 'Fraca',
  no: 'Não combina',
}
