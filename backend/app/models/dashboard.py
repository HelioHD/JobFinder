from __future__ import annotations

from datetime import datetime
from typing import Literal, Optional

from pydantic import BaseModel, Field

from app.models.job import Job, utcNow

ActionKind = Literal["followUp", "upcoming", "drafts", "savedIdle", "sources"]


class DashboardJob(BaseModel):
    job: Job
    score: Optional[int] = None
    verdict: Optional[str] = None
    summary: str = ""


class DashboardAction(BaseModel):
    kind: ActionKind
    title: str
    detail: str = ""
    link: str


class SetupStep(BaseModel):
    key: str
    label: str
    detail: str
    link: str


class DashboardStats(BaseModel):
    newJobs: int = 0
    activeApplications: int = 0
    appliedThisWeek: int = 0
    pendingDrafts: int = 0
    sentToday: int = 0
    sourcesWithProblems: int = 0


class TodayDashboard(BaseModel):
    generatedAt: datetime = Field(default_factory=utcNow)
    windowHours: int
    profileReady: bool
    lastScrapeAt: Optional[datetime] = None
    stats: DashboardStats
    newJobs: list[DashboardJob]
    actions: list[DashboardAction]
    setup: list[SetupStep]


class DigestSettings(BaseModel):
    enabled: bool = False
    hour: int = Field(default=8, ge=0, le=23)
    recipient: str = ""
    searchBefore: bool = True
    skipWhenEmpty: bool = True
    lastSentAt: Optional[datetime] = None
    lastResult: str = ""


class DigestSettingsUpdate(BaseModel):
    enabled: Optional[bool] = None
    hour: Optional[int] = Field(default=None, ge=0, le=23)
    recipient: Optional[str] = Field(default=None, max_length=200)
    searchBefore: Optional[bool] = None
    skipWhenEmpty: Optional[bool] = None


class DigestRunResult(BaseModel):
    sent: bool
    recipient: str = ""
    newJobs: int = 0
    actions: int = 0
    searched: bool = False
    message: str
