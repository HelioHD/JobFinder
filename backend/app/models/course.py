from __future__ import annotations

import hashlib
from datetime import datetime
from enum import Enum
from typing import Literal, Optional

from pydantic import BaseModel, Field, HttpUrl, field_validator

from app.models.job import splitCommaList, utcNow


class CourseType(str, Enum):
    CERTIFICATION = "certification"
    COURSE = "course"
    POSTGRAD = "postgrad"
    COLLEGE = "college"


class CourseSource(str, Enum):
    UDEMY = "udemy"
    CURATED = "curated"
    WEB_SEARCH = "web_search"


class Course(BaseModel):
    id: str
    source: CourseSource
    courseType: CourseType
    provider: str
    title: str
    description: str = ""
    url: HttpUrl
    themeTags: list[str] = Field(default_factory=list)
    price: Optional[float] = None
    currency: str = "BRL"
    hasCertificate: Optional[bool] = None
    durationText: Optional[str] = None
    rating: Optional[float] = None
    scrapedAt: datetime = Field(default_factory=utcNow)

    @field_validator("title", "provider", "description", mode="before")
    @classmethod
    def stripStrings(cls, value):  # noqa: ANN001, ANN206
        return value.strip() if isinstance(value, str) else value

    @staticmethod
    def makeId(source: CourseSource | str, url: str) -> str:
        sourceId = source.value if isinstance(source, CourseSource) else str(source)
        raw = f"{sourceId}::{url.strip().lower()}"
        return hashlib.sha1(raw.encode("utf-8")).hexdigest()[:16]


class CourseFilter(BaseModel):
    keywords: list[str] = Field(default_factory=list)
    keywordMatch: Literal["any", "all"] = "any"
    keywordScope: Literal["title_only", "title_or_short", "everywhere"] = "title_or_short"
    courseTypes: list[CourseType] = Field(default_factory=list)
    maxPrice: Optional[float] = Field(default=0.0, description="None = no ceiling; 0 = free only.")
    requireCertificate: bool = True
    sources: list[CourseSource] = Field(default_factory=list)
    sortBy: Literal["relevance", "price_asc", "price_desc", "rating_desc"] = "relevance"
    limit: int = Field(default=50, ge=1, le=500)

    @field_validator("keywords", mode="before")
    @classmethod
    def splitKeywords(cls, value):  # noqa: ANN001, ANN206
        return splitCommaList(value)


class CourseScrapeResult(BaseModel):
    totalFound: int
    newCourses: int
    sourcesUsed: list[CourseSource]
    courses: list[Course]
    errors: list[str] = Field(default_factory=list)


class CourseSourceInfo(BaseModel):
    id: CourseSource
    name: str
    description: str
    enabled: bool = True
