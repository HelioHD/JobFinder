from __future__ import annotations

from datetime import date, datetime
from typing import Literal, Optional
from uuid import uuid4

from pydantic import BaseModel, Field

from app.models.job import utcNow

ApplicationStatus = Literal["saved", "applied", "interview", "test", "offer", "hired", "rejected", "withdrawn"]
CLOSED_STATUSES = {"hired", "rejected", "withdrawn"}


class StatusChange(BaseModel):
    status: ApplicationStatus
    at: datetime = Field(default_factory=utcNow)
    note: str = ""


class Application(BaseModel):
    id: str = Field(default_factory=lambda: uuid4().hex[:12])
    jobId: Optional[str] = None
    jobTitle: str
    company: str = ""
    url: str = ""
    source: str = ""
    location: str = ""
    status: ApplicationStatus = "saved"
    appliedAt: Optional[datetime] = None
    nextStep: str = ""
    nextStepDate: Optional[date] = None
    contactName: str = ""
    contactEmail: str = ""
    salary: str = ""
    notes: str = ""
    reviewId: Optional[str] = None
    history: list[StatusChange] = Field(default_factory=list)
    createdAt: datetime = Field(default_factory=utcNow)
    updatedAt: datetime = Field(default_factory=utcNow)


class ApplicationView(Application):
    daysSinceUpdate: int = 0
    followUpDue: bool = False
    followUpReason: str = ""


class ApplicationCreate(BaseModel):
    jobId: Optional[str] = None
    jobTitle: str = ""
    company: str = ""
    url: str = ""
    location: str = ""
    source: str = "manual"
    status: ApplicationStatus = "saved"
    reviewId: Optional[str] = None
    notes: str = ""


class ApplicationUpdate(BaseModel):
    status: Optional[ApplicationStatus] = None
    statusNote: str = ""
    nextStep: Optional[str] = None
    nextStepDate: Optional[date] = None
    clearNextStepDate: bool = False
    contactName: Optional[str] = None
    contactEmail: Optional[str] = None
    salary: Optional[str] = None
    notes: Optional[str] = None
    reviewId: Optional[str] = None
    appliedAt: Optional[datetime] = None


class ApplicationStats(BaseModel):
    byStatus: dict[str, int]
    active: int
    appliedThisWeek: int
    followUpsDue: int
    responseRate: Optional[float] = None
