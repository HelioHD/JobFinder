from __future__ import annotations

from datetime import datetime
from typing import Literal, Optional
from uuid import uuid4

from pydantic import BaseModel, Field

from app.models.job import utcNow

DraftStatus = Literal["pending", "sending", "sent", "appliedElsewhere"]
AttachmentKind = Literal["review", "original", "base", "none"]
LetterLanguage = Literal["pt", "en"]


class EmailDraft(BaseModel):
    id: str = Field(default_factory=lambda: uuid4().hex[:12])
    jobId: Optional[str] = None
    jobTitle: str = ""
    company: str = ""
    jobUrl: str = ""
    source: str = ""
    to: str = ""
    foundEmails: list[str] = Field(default_factory=list)
    subject: str = ""
    body: str = ""
    language: LetterLanguage = "pt"
    attachment: AttachmentKind = "base"
    reviewId: Optional[str] = None
    usedAi: bool = False
    removedClaims: list[str] = Field(default_factory=list)
    status: DraftStatus = "pending"
    error: str = ""
    applicationId: Optional[str] = None
    createdAt: datetime = Field(default_factory=utcNow)
    updatedAt: datetime = Field(default_factory=utcNow)
    sentAt: Optional[datetime] = None


class AttachmentOption(BaseModel):
    kind: AttachmentKind
    label: str
    reviewId: Optional[str] = None


class EmailDraftView(EmailDraft):
    attachmentOptions: list[AttachmentOption] = Field(default_factory=list)
    problems: list[str] = Field(default_factory=list)


class DraftCreate(BaseModel):
    jobId: str


class DraftUpdate(BaseModel):
    to: Optional[str] = None
    subject: Optional[str] = None
    body: Optional[str] = None
    attachment: Optional[AttachmentKind] = None
    reviewId: Optional[str] = None


class OutboxStatus(BaseModel):
    emailConfigured: bool
    sender: str
    sentToday: int
    dailyLimit: int
    pending: int


class JobWithEmail(BaseModel):
    jobId: str
    title: str
    company: str
    source: str
    postedAt: Optional[datetime] = None
    emails: list[str]
    draftId: Optional[str] = None
    draftStatus: Optional[DraftStatus] = None
    applicationStatus: Optional[str] = None


class AiCoverLetter(BaseModel):
    opening: str
    fit: str
