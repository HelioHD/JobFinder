from __future__ import annotations

import hashlib
from datetime import datetime, timezone
from enum import Enum
from typing import Literal, Optional

from pydantic import BaseModel, Field, HttpUrl, field_validator


def utcNow() -> datetime:
    return datetime.now(timezone.utc)


def splitCommaList(value):  # noqa: ANN001, ANN201
    if isinstance(value, str):
        return [item.strip() for item in value.split(",") if item.strip()]
    if isinstance(value, list):
        return [str(item).strip() for item in value if str(item).strip()]
    return value


class JobType(str, Enum):
    FULL_TIME = "full_time"
    PART_TIME = "part_time"
    FREELANCE = "freelance"
    CONTRACT = "contract"
    INTERNSHIP = "internship"
    TEMPORARY = "temporary"
    UNKNOWN = "unknown"


class LocationMode(str, Enum):
    ON_SITE_REGION = "on_site_region"
    HYBRID_REGION = "hybrid_region"
    REMOTE_BRAZIL = "remote_brazil"
    REMOTE_WORLDWIDE = "remote_worldwide"
    ANY = "any"


class Seniority(str, Enum):
    INTERN = "intern"
    JUNIOR = "junior"
    MID = "mid"
    SENIOR = "senior"
    LEAD = "lead"
    UNKNOWN = "unknown"


class JobSource(str, Enum):
    ARBEITNOW = "arbeitnow"
    INFOJOBS = "infojobs"
    REMOTIVE = "remotive"
    LINKEDIN = "linkedin"
    GOOGLE_JOBS = "google_jobs"
    VAGAS_COM = "vagas_com"
    TRAMPOS = "trampos"
    WWR = "weworkremotely"
    INDEED = "indeed"
    GUPY = "gupy"


class JobListing(BaseModel):
    source: JobSource
    url: HttpUrl


class Job(BaseModel):
    id: str
    source: JobSource
    title: str
    company: str
    location: str = ""
    isRemote: bool = False
    jobTypes: list[JobType] = Field(default_factory=list)
    seniority: Seniority = Seniority.UNKNOWN
    description: str = ""
    descriptionHtml: str = ""
    url: HttpUrl
    tags: list[str] = Field(default_factory=list)
    salaryText: Optional[str] = None
    postedAt: Optional[datetime] = None
    scrapedAt: datetime = Field(default_factory=utcNow)
    alsoOn: list[JobListing] = Field(default_factory=list)

    @field_validator("title", "company", "location", "description", "descriptionHtml", mode="before")
    @classmethod
    def stripStrings(cls, value):  # noqa: ANN001, ANN206
        return value.strip() if isinstance(value, str) else value

    @staticmethod
    def makeId(source: JobSource | str, url: str) -> str:
        sourceId = source.value if isinstance(source, JobSource) else str(source)
        raw = f"{sourceId}::{url.strip().lower()}"
        return hashlib.sha1(raw.encode("utf-8")).hexdigest()[:16]

    @property
    def sortDate(self) -> datetime:
        return self.postedAt or self.scrapedAt


class JobFilter(BaseModel):
    keywords: list[str] = Field(default_factory=list)
    keywordMatch: Literal["any", "all"] = "any"
    keywordScope: Literal["title_only", "title_or_short", "everywhere"] = "title_or_short"
    excludeKeywords: list[str] = Field(default_factory=list)
    jobTypes: list[JobType] = Field(default_factory=list)
    locationMode: LocationMode = LocationMode.ANY
    region: Optional[str] = None
    seniorities: list[Seniority] = Field(default_factory=list)
    minSalary: Optional[float] = None
    postedWithinDays: Optional[int] = None
    sources: list[JobSource] = Field(default_factory=list)
    sortBy: Literal["recent", "relevance"] = "recent"
    limit: int = Field(default=50, ge=1, le=500)

    @field_validator("keywords", "excludeKeywords", mode="before")
    @classmethod
    def splitKeywords(cls, value):  # noqa: ANN001, ANN206
        return splitCommaList(value)

    @property
    def wantsRegion(self) -> bool:
        return self.locationMode in (LocationMode.ON_SITE_REGION, LocationMode.HYBRID_REGION)


class AlertFrequency(str, Enum):
    HOURLY = "hourly"
    EVERY_4H = "every_4h"
    DAILY = "daily"
    WEEKLY = "weekly"


class SavedFilter(BaseModel):
    id: str
    name: str = Field(..., min_length=1, max_length=80)
    filter: JobFilter
    alertEnabled: bool = True
    alertFrequency: AlertFrequency = AlertFrequency.DAILY
    recipientEmail: Optional[str] = None
    onlyNew: bool = True
    lastRunAt: Optional[datetime] = None
    lastEmailAt: Optional[datetime] = None
    lastRunStatus: Optional[str] = None
    totalEmailsSent: int = 0
    createdAt: datetime = Field(default_factory=utcNow)
    updatedAt: datetime = Field(default_factory=utcNow)


class SavedFilterCreate(BaseModel):
    name: str = Field(..., min_length=1, max_length=80)
    filter: JobFilter
    alertEnabled: bool = True
    alertFrequency: AlertFrequency = AlertFrequency.DAILY
    recipientEmail: Optional[str] = None
    onlyNew: bool = True


class SavedFilterUpdate(BaseModel):
    name: Optional[str] = Field(default=None, min_length=1, max_length=80)
    filter: Optional[JobFilter] = None
    alertEnabled: Optional[bool] = None
    alertFrequency: Optional[AlertFrequency] = None
    recipientEmail: Optional[str] = None
    onlyNew: Optional[bool] = None


class FilterRunResult(BaseModel):
    filterId: str
    filterName: str
    totalFound: int
    newJobsForFilter: int
    emailed: bool
    emailRecipient: Optional[str] = None
    errors: list[str] = Field(default_factory=list)
    ranAt: datetime = Field(default_factory=utcNow)


class ScrapeResult(BaseModel):
    totalFound: int
    newJobs: int
    sourcesUsed: list[JobSource]
    jobs: list[Job]
    errors: list[str] = Field(default_factory=list)


class SourceInfo(BaseModel):
    id: JobSource
    name: str
    description: str
    enabled: bool = True
