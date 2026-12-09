export type CourseType = 'certification' | 'course' | 'postgrad' | 'college'

export type CourseSource = 'udemy' | 'curated' | 'web_search'

export interface Course {
  id: string
  source: CourseSource
  courseType: CourseType
  provider: string
  title: string
  description: string
  url: string
  themeTags: string[]
  price: number | null
  currency: string
  hasCertificate: boolean | null
  durationText: string | null
  rating: number | null
  scrapedAt: string
}

export type CourseKeywordMatch = 'any' | 'all'
export type CourseKeywordScope = 'title_only' | 'title_or_short' | 'everywhere'
export type CourseSortBy = 'relevance' | 'price_asc' | 'price_desc' | 'rating_desc'

export interface CourseFilter {
  keywords: string[]
  keywordMatch: CourseKeywordMatch
  keywordScope: CourseKeywordScope
  courseTypes: CourseType[]
  maxPrice: number | null
  requireCertificate: boolean
  sources: CourseSource[]
  sortBy: CourseSortBy
  limit: number
}

export interface CourseScrapeResult {
  totalFound: number
  newCourses: number
  sourcesUsed: CourseSource[]
  courses: Course[]
  errors: string[]
}

export interface CourseSourceInfo {
  id: CourseSource
  name: string
  description: string
  enabled: boolean
}

export interface CoursesListResponse {
  total: number
  limit: number
  offset: number
  items: Course[]
}

export const DEFAULT_COURSE_FILTER: CourseFilter = {
  keywords: [],
  keywordMatch: 'any',
  keywordScope: 'title_or_short',
  courseTypes: [],
  maxPrice: 0,
  requireCertificate: true,
  sources: [],
  sortBy: 'relevance',
  limit: 50,
}

export const COURSE_TYPE_LABELS: Record<CourseType, string> = {
  certification: 'Certificação',
  course: 'Curso',
  postgrad: 'Pós-graduação',
  college: 'Faculdade',
}

export const COURSE_SOURCE_LABELS: Record<CourseSource, string> = {
  udemy: 'Udemy',
  curated: 'Curado (certificações/pós)',
  web_search: 'Busca no Google',
}

export const COURSE_SORT_LABELS: Record<CourseSortBy, string> = {
  relevance: 'Relevância',
  price_asc: 'Menor preço',
  price_desc: 'Maior preço',
  rating_desc: 'Melhor avaliação',
}
