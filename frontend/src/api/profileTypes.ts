import type { JobType, LocationMode, Seniority } from './types'

export interface Experience {
  title: string
  company: string
  location: string
  startDate: string
  endDate: string
  description: string
}

export interface Education {
  school: string
  degree: string
  field: string
  startDate: string
  endDate: string
}

export interface Certification {
  name: string
  issuer: string
  date: string
}

export interface Language {
  name: string
  level: string
}

export interface JobPreferences {
  desiredRoles: string[]
  seniorities: Seniority[]
  jobTypes: JobType[]
  locationModes: LocationMode[]
  region: string
  minSalary: number | null
  dealBreakers: string[]
}

export interface ProfileData {
  fullName: string
  headline: string
  email: string
  phone: string
  location: string
  linkedinUrl: string
  portfolioUrl: string
  summary: string
  skills: string[]
  experiences: Experience[]
  education: Education[]
  certifications: Certification[]
  languages: Language[]
}

export type ImportKind = 'linkedin_zip' | 'pdf'

export interface ImportRecord {
  kind: ImportKind
  fileName: string
  importedAt: string
}

export interface CandidateProfile extends ProfileData {
  preferences: JobPreferences
  cvText: string
  imports: ImportRecord[]
  updatedAt: string
}

export interface ProfileImportResult {
  kind: ImportKind
  fileName: string
  draft: ProfileData
  rawText: string
  usedAi: boolean
  warnings: string[]
}

export const EMPTY_EXPERIENCE: Experience = {
  title: '',
  company: '',
  location: '',
  startDate: '',
  endDate: '',
  description: '',
}

export const EMPTY_EDUCATION: Education = { school: '', degree: '', field: '', startDate: '', endDate: '' }
export const EMPTY_CERTIFICATION: Certification = { name: '', issuer: '', date: '' }
export const EMPTY_LANGUAGE: Language = { name: '', level: '' }

export const IMPORT_KIND_LABELS: Record<ImportKind, string> = {
  linkedin_zip: 'ZIP do LinkedIn',
  pdf: 'Currículo PDF',
}

const SCALAR_FIELDS = [
  'fullName',
  'headline',
  'email',
  'phone',
  'location',
  'linkedinUrl',
  'portfolioUrl',
  'summary',
] as const

const LIST_FIELDS = ['skills', 'experiences', 'education', 'certifications', 'languages'] as const

export type MergeMode = 'fillEmpty' | 'replace'

export function mergeDraft(profile: CandidateProfile, draft: ProfileData, mode: MergeMode): CandidateProfile {
  const next: CandidateProfile = { ...profile }
  for (const field of SCALAR_FIELDS) {
    const incoming = draft[field].trim()
    if (incoming && (mode === 'replace' || !next[field].trim())) next[field] = incoming
  }
  for (const field of LIST_FIELDS) {
    const incoming = draft[field] as unknown[]
    if (incoming.length && (mode === 'replace' || !(next[field] as unknown[]).length)) {
      ;(next[field] as unknown[]) = incoming
    }
  }
  return next
}
