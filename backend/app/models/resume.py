from __future__ import annotations

from datetime import datetime
from typing import Literal, Optional
from uuid import uuid4

from pydantic import BaseModel, Field

from app.models.job import utcNow


class ResumeExperience(BaseModel):
    title: str = ""
    company: str = ""
    location: str = ""
    period: str = ""
    bullets: list[str] = Field(default_factory=list)


class ResumeEducation(BaseModel):
    degree: str = ""
    school: str = ""
    period: str = ""


class ResumeDocument(BaseModel):
    fullName: str = ""
    headline: str = ""
    contacts: list[str] = Field(default_factory=list)
    summary: str = ""
    skills: list[str] = Field(default_factory=list)
    experiences: list[ResumeExperience] = Field(default_factory=list)
    education: list[ResumeEducation] = Field(default_factory=list)
    certifications: list[str] = Field(default_factory=list)
    languages: list[str] = Field(default_factory=list)


class ReadabilityCheck(BaseModel):
    ok: bool
    issues: list[str] = Field(default_factory=list)
    extractedText: str = ""


KeywordStatus = Literal["has", "alias", "missing"]


class KeywordCheck(BaseModel):
    term: str
    status: KeywordStatus
    foundAs: str = ""


class AtsResult(BaseModel):
    score: int
    verdict: Literal["pass", "blocked"]
    reason: str
    keywords: list[KeywordCheck] = Field(default_factory=list)
    formatIssues: list[str] = Field(default_factory=list)


class AiJobKeywords(BaseModel):
    keywords: list[str]


class AiAlias(BaseModel):
    term: str
    foundAs: str


class AiAliases(BaseModel):
    aliases: list[AiAlias]


class ManagerResult(BaseModel):
    firstNoticed: str
    missed: str
    verdict: Literal["call", "noCall"]
    reason: str


class ReaderResult(BaseModel):
    firstImpression: str
    problems: list[str]
    score: int = Field(ge=0, le=10)


class ReaderVerdict(ReaderResult):
    role: str


class AiProblemList(BaseModel):
    problems: list[str]


class AiResumeRewrite(BaseModel):
    headline: str
    summary: str
    experienceBullets: list[list[str]]
    skills: list[str]


class InterviewQuestion(BaseModel):
    question: str
    tip: str


class AiInterviewQuestions(BaseModel):
    questions: list[InterviewQuestion]


ReviewStep = Literal[
    "queued", "keywords", "manager", "readers", "problems", "rewrite", "recheck", "questions", "done", "failed"
]


class ResumeReview(BaseModel):
    id: str = Field(default_factory=lambda: uuid4().hex[:12])
    jobId: Optional[str] = None
    jobTitle: str = ""
    company: str = ""
    jobText: str = ""
    resumeText: str = ""
    step: ReviewStep = "queued"
    progress: int = 0
    error: str = ""
    ats: Optional[AtsResult] = None
    manager: Optional[ManagerResult] = None
    readers: list[ReaderVerdict] = Field(default_factory=list)
    problems: list[str] = Field(default_factory=list)
    rewritten: Optional[ResumeDocument] = None
    removedClaims: list[str] = Field(default_factory=list)
    atsAfter: Optional[AtsResult] = None
    managerAfter: Optional[ManagerResult] = None
    questions: list[InterviewQuestion] = Field(default_factory=list)
    createdAt: datetime = Field(default_factory=utcNow)
    finishedAt: Optional[datetime] = None


class ReviewSummary(BaseModel):
    id: str
    jobId: Optional[str]
    jobTitle: str
    company: str
    step: ReviewStep
    atsBefore: Optional[int] = None
    atsAfter: Optional[int] = None
    createdAt: datetime


class ReviewRequest(BaseModel):
    jobId: Optional[str] = None
    jobTitle: str = ""
    company: str = ""
    jobText: str = ""
