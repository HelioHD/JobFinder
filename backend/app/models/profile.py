from __future__ import annotations

from datetime import datetime
from typing import Literal, Optional

from pydantic import BaseModel, Field

from app.models.job import JobType, LocationMode, Seniority, utcNow


class Experience(BaseModel):
    title: str = ""
    company: str = ""
    location: str = ""
    startDate: str = ""
    endDate: str = ""
    description: str = ""


class Education(BaseModel):
    school: str = ""
    degree: str = ""
    field: str = ""
    startDate: str = ""
    endDate: str = ""


class Certification(BaseModel):
    name: str = ""
    issuer: str = ""
    date: str = ""


class Language(BaseModel):
    name: str = ""
    level: str = ""


class JobPreferences(BaseModel):
    desiredRoles: list[str] = Field(default_factory=list)
    seniorities: list[Seniority] = Field(default_factory=list)
    jobTypes: list[JobType] = Field(default_factory=list)
    locationModes: list[LocationMode] = Field(default_factory=list)
    region: str = ""
    minSalary: Optional[float] = None
    dealBreakers: list[str] = Field(default_factory=list)


class ProfileData(BaseModel):
    fullName: str = ""
    headline: str = ""
    email: str = ""
    phone: str = ""
    location: str = ""
    linkedinUrl: str = ""
    portfolioUrl: str = ""
    summary: str = ""
    skills: list[str] = Field(default_factory=list)
    experiences: list[Experience] = Field(default_factory=list)
    education: list[Education] = Field(default_factory=list)
    certifications: list[Certification] = Field(default_factory=list)
    languages: list[Language] = Field(default_factory=list)


ImportKind = Literal["linkedin_zip", "pdf"]


class ImportRecord(BaseModel):
    kind: ImportKind
    fileName: str
    importedAt: datetime = Field(default_factory=utcNow)


class CandidateProfile(ProfileData):
    preferences: JobPreferences = Field(default_factory=JobPreferences)
    cvText: str = ""
    imports: list[ImportRecord] = Field(default_factory=list)
    updatedAt: datetime = Field(default_factory=utcNow)


class ProfileImportResult(BaseModel):
    kind: ImportKind
    fileName: str
    draft: ProfileData
    rawText: str = ""
    usedAi: bool = False
    warnings: list[str] = Field(default_factory=list)
