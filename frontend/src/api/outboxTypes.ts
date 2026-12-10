export type DraftStatus = 'pending' | 'sending' | 'sent' | 'appliedElsewhere'
export type AttachmentKind = 'review' | 'original' | 'base' | 'none'

export interface AttachmentOption {
  kind: AttachmentKind
  label: string
  reviewId: string | null
}

export interface EmailDraft {
  id: string
  jobId: string | null
  jobTitle: string
  company: string
  jobUrl: string
  source: string
  to: string
  foundEmails: string[]
  subject: string
  body: string
  language: 'pt' | 'en'
  attachment: AttachmentKind
  reviewId: string | null
  usedAi: boolean
  removedClaims: string[]
  status: DraftStatus
  error: string
  applicationId: string | null
  createdAt: string
  updatedAt: string
  sentAt: string | null
  attachmentOptions: AttachmentOption[]
  problems: string[]
}

export interface DraftUpdate {
  to?: string
  subject?: string
  body?: string
  attachment?: AttachmentKind
  reviewId?: string | null
}

export interface OutboxStatus {
  emailConfigured: boolean
  sender: string
  sentToday: number
  dailyLimit: number
  pending: number
}

export interface JobWithEmail {
  jobId: string
  title: string
  company: string
  source: string
  postedAt: string | null
  emails: string[]
  draftId: string | null
  draftStatus: DraftStatus | null
  applicationStatus: string | null
}
