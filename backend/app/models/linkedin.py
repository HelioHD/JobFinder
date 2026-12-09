from __future__ import annotations

from datetime import datetime
from typing import Literal, Optional

from pydantic import BaseModel, Field

from app.models.job import utcNow
from app.models.profile import ProfileData

SnapshotKind = Literal["linkedin", "cv"]


class ProfileSnapshot(BaseModel):
    kind: SnapshotKind
    fileName: str
    data: ProfileData
    importedAt: datetime = Field(default_factory=utcNow)


class MarketTerm(BaseModel):
    term: str
    jobCount: int
    share: float
    onLinkedIn: bool
    onCv: bool


class Inconsistency(BaseModel):
    level: Literal["warning", "info"]
    area: Literal["experience", "education", "skills", "headline"]
    message: str
    linkedinValue: str = ""
    cvValue: str = ""


class LinkedInAnalysis(BaseModel):
    profileReady: bool
    linkedinSnapshot: Optional[ProfileSnapshot] = None
    cvSnapshot: Optional[ProfileSnapshot] = None
    jobsAnalyzed: int = 0
    marketTerms: list[MarketTerm] = Field(default_factory=list)
    inconsistencies: list[Inconsistency] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)


class ExperienceRewrite(BaseModel):
    company: str
    title: str
    description: str


class AiLinkedInText(BaseModel):
    headline: str
    about: str
    experiences: list[ExperienceRewrite]


class LinkedInSuggestions(AiLinkedInText):
    skillsToAdd: list[str] = Field(default_factory=list)
    removedClaims: list[str] = Field(default_factory=list)
    generatedAt: datetime = Field(default_factory=utcNow)
    basedOnLinkedIn: bool = False
