import type { ProfileData } from './profileTypes'

export interface ProfileSnapshot {
  kind: 'linkedin' | 'cv'
  fileName: string
  data: ProfileData
  importedAt: string
}

export interface MarketTerm {
  term: string
  jobCount: number
  share: number
  onLinkedIn: boolean
  onCv: boolean
}

export interface Inconsistency {
  level: 'warning' | 'info'
  area: 'experience' | 'education' | 'skills' | 'headline'
  message: string
  linkedinValue: string
  cvValue: string
}

export interface LinkedInAnalysis {
  profileReady: boolean
  linkedinSnapshot: ProfileSnapshot | null
  cvSnapshot: ProfileSnapshot | null
  jobsAnalyzed: number
  marketTerms: MarketTerm[]
  inconsistencies: Inconsistency[]
  warnings: string[]
}

export interface ExperienceRewrite {
  company: string
  title: string
  description: string
}

export interface LinkedInSuggestions {
  headline: string
  about: string
  experiences: ExperienceRewrite[]
  skillsToAdd: string[]
  removedClaims: string[]
  generatedAt: string
  basedOnLinkedIn: boolean
}
