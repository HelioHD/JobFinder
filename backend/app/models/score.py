from __future__ import annotations

from datetime import datetime
from typing import Literal, Optional

from pydantic import BaseModel, Field

from app.models.job import Job, utcNow

Verdict = Literal["strong", "good", "weak", "no"]


class AiAssessment(BaseModel):
    score: int = Field(ge=0, le=100)
    verdict: Verdict
    summary: str
    matches: list[str]
    gaps: list[str]
    dealBreakersFound: list[str]


class JobScore(BaseModel):
    jobId: str
    profileHash: str
    quickScore: int
    quickReasons: list[str] = Field(default_factory=list)
    ai: Optional[AiAssessment] = None
    descriptionMissing: bool = False
    aiError: Optional[str] = None
    scoredAt: datetime = Field(default_factory=utcNow)

    @property
    def finalScore(self) -> int:
        return self.ai.score if self.ai else self.quickScore


class RankedJob(BaseModel):
    job: Job
    score: JobScore
    finalScore: int


class RankedJobsResponse(BaseModel):
    total: int
    scoredByAi: int
    profileReady: bool
    items: list[RankedJob]


class ScoringStatus(BaseModel):
    running: bool = False
    total: int = 0
    done: int = 0
    failed: int = 0
    enriched: int = 0
    currentTitle: str = ""
    startedAt: Optional[datetime] = None
    finishedAt: Optional[datetime] = None
    lastError: str = ""


class ScoringRunRequest(BaseModel):
    limit: int = Field(default=30, ge=1, le=500)
    maxAgeDays: int = Field(default=30, ge=0, le=3650)
