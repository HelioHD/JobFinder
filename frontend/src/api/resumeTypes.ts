export interface ResumeExperience {
  title: string
  company: string
  location: string
  period: string
  bullets: string[]
}

export interface ResumeEducation {
  degree: string
  school: string
  period: string
}

export interface ResumeDocument {
  fullName: string
  headline: string
  contacts: string[]
  summary: string
  skills: string[]
  experiences: ResumeExperience[]
  education: ResumeEducation[]
  certifications: string[]
  languages: string[]
}

export interface ReadabilityCheck {
  ok: boolean
  issues: string[]
  extractedText: string
}

export interface KeywordCheck {
  term: string
  status: 'has' | 'alias' | 'missing'
  foundAs: string
}

export interface AtsResult {
  score: number
  verdict: 'pass' | 'blocked'
  reason: string
  keywords: KeywordCheck[]
  formatIssues: string[]
}

export interface ManagerResult {
  firstNoticed: string
  missed: string
  verdict: 'call' | 'noCall'
  reason: string
}

export interface ReaderVerdict {
  role: string
  firstImpression: string
  problems: string[]
  score: number
}

export interface InterviewQuestion {
  question: string
  tip: string
}

export type ReviewStep =
  | 'queued'
  | 'keywords'
  | 'manager'
  | 'readers'
  | 'problems'
  | 'rewrite'
  | 'recheck'
  | 'questions'
  | 'done'
  | 'failed'

export interface ResumeReview {
  id: string
  jobId: string | null
  jobTitle: string
  company: string
  jobText: string
  resumeText: string
  step: ReviewStep
  progress: number
  error: string
  ats: AtsResult | null
  manager: ManagerResult | null
  readers: ReaderVerdict[]
  problems: string[]
  rewritten: ResumeDocument | null
  removedClaims: string[]
  atsAfter: AtsResult | null
  managerAfter: ManagerResult | null
  questions: InterviewQuestion[]
  createdAt: string
  finishedAt: string | null
}

export interface ReviewSummary {
  id: string
  jobId: string | null
  jobTitle: string
  company: string
  step: ReviewStep
  atsBefore: number | null
  atsAfter: number | null
  createdAt: string
}

export interface ReviewRequest {
  jobId?: string
  jobTitle?: string
  company?: string
  jobText?: string
}

export const STEP_LABELS: Record<ReviewStep, string> = {
  queued: 'Na fila',
  keywords: 'Avaliador 1: filtro automático',
  manager: 'Avaliadora 2: gestora da vaga',
  readers: 'Avaliadores 3 a 7',
  problems: 'Juntando os problemas',
  rewrite: 'Escrevendo a versão nova',
  recheck: 'Passando a versão nova pela banca',
  questions: 'Perguntas de entrevista',
  done: 'Pronta',
  failed: 'Falhou',
}

export const PLACEHOLDER = '[PREENCHER'
