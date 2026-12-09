from __future__ import annotations

from datetime import datetime, timezone
from typing import Callable, Iterable, Optional, TypeVar

from pydantic import BaseModel

from app.models.course import Course
from app.models.job import Job, JobListing, SavedFilter, utcNow
from app.models.profile import CandidateProfile
from app.services.db import query, transaction
from app.services.dedup import dedupKey


def isoDate(value: datetime) -> str:
    if value.tzinfo is None:
        value = value.replace(tzinfo=timezone.utc)
    return value.astimezone(timezone.utc).isoformat()


def toJson(model) -> str:  # noqa: ANN001
    return model.model_dump_json()


def loadJobs(limit: int | None = None, offset: int = 0) -> list[Job]:
    sql = "SELECT data FROM jobs ORDER BY sortDate DESC"
    params: tuple = ()
    if limit is not None:
        sql += " LIMIT ? OFFSET ?"
        params = (limit, offset)
    return [Job.model_validate_json(row["data"]) for row in query(sql, params)]


def countJobs() -> int:
    return query("SELECT COUNT(*) AS total FROM jobs")[0]["total"]


def upsertJobs(incoming: Iterable[Job]) -> tuple[list[Job], int]:
    """Returns the canonical job for each incoming one (same order, duplicates
    collapsed) and how many were inserted. A listing of a job already stored
    from another source is attached to it in `alsoOn` instead of inserted."""
    canonical: dict[str, Job] = {}
    inserted = 0
    with transaction() as conn:
        for job in incoming:
            row = conn.execute(
                "SELECT j.data FROM jobs j LEFT JOIN jobAliases a ON a.jobId = j.id "
                "WHERE j.id = ? OR a.aliasId = ? LIMIT 1",
                (job.id, job.id),
            ).fetchone()
            if row:
                stored = Job.model_validate_json(row["data"])
                canonical.setdefault(stored.id, stored)
                continue

            key = dedupKey(job)
            twin = None
            if key:
                twinRow = conn.execute(
                    "SELECT data FROM jobs WHERE dedupKey = ? AND source != ? LIMIT 1",
                    (key, job.source.value),
                ).fetchone()
                twin = Job.model_validate_json(twinRow["data"]) if twinRow else None

            if twin:
                twin.alsoOn.append(JobListing(source=job.source, url=job.url))
                conn.execute("UPDATE jobs SET data = ? WHERE id = ?", (toJson(twin), twin.id))
                conn.execute("INSERT INTO jobAliases (aliasId, jobId) VALUES (?, ?)", (job.id, twin.id))
                canonical[twin.id] = twin
                continue

            conn.execute(
                "INSERT INTO jobs (id, source, dedupKey, sortDate, data) VALUES (?, ?, ?, ?, ?)",
                (job.id, job.source.value, key, isoDate(job.sortDate), toJson(job)),
            )
            canonical[job.id] = job
            inserted += 1
    return list(canonical.values()), inserted


def getJob(jobId: str) -> Optional[Job]:
    rows = query("SELECT data FROM jobs WHERE id = ?", (jobId,))
    return Job.model_validate_json(rows[0]["data"]) if rows else None


def updateJob(job: Job) -> None:
    with transaction() as conn:
        conn.execute("UPDATE jobs SET data = ? WHERE id = ?", (toJson(job), job.id))


def loadFilters() -> list[SavedFilter]:
    rows = query("SELECT data FROM savedFilters ORDER BY createdAt")
    return [SavedFilter.model_validate_json(row["data"]) for row in rows]


def getFilter(filterId: str) -> Optional[SavedFilter]:
    rows = query("SELECT data FROM savedFilters WHERE id = ?", (filterId,))
    return SavedFilter.model_validate_json(rows[0]["data"]) if rows else None


def addFilter(savedFilter: SavedFilter) -> SavedFilter:
    with transaction() as conn:
        conn.execute(
            "INSERT INTO savedFilters (id, createdAt, data) VALUES (?, ?, ?)",
            (savedFilter.id, isoDate(savedFilter.createdAt), toJson(savedFilter)),
        )
    return savedFilter


def updateFilter(filterId: str, mutate: Callable[[SavedFilter], SavedFilter]) -> Optional[SavedFilter]:
    with transaction() as conn:
        row = conn.execute("SELECT data FROM savedFilters WHERE id = ?", (filterId,)).fetchone()
        if not row:
            return None
        updated = mutate(SavedFilter.model_validate_json(row["data"]))
        updated.updatedAt = utcNow()
        conn.execute("UPDATE savedFilters SET data = ? WHERE id = ?", (toJson(updated), filterId))
    return updated


def deleteFilter(filterId: str) -> bool:
    with transaction() as conn:
        return conn.execute("DELETE FROM savedFilters WHERE id = ?", (filterId,)).rowcount > 0


def getSentFor(filterId: str) -> set[str]:
    return {row["jobId"] for row in query("SELECT jobId FROM sentJobs WHERE filterId = ?", (filterId,))}


def markSentFor(filterId: str, jobIds: Iterable[str]) -> None:
    with transaction() as conn:
        conn.executemany(
            "INSERT OR IGNORE INTO sentJobs (filterId, jobId) VALUES (?, ?)",
            [(filterId, jobId) for jobId in jobIds],
        )


def clearSentFor(filterId: str) -> None:
    with transaction() as conn:
        conn.execute("DELETE FROM sentJobs WHERE filterId = ?", (filterId,))


def loadCourses() -> list[Course]:
    rows = query("SELECT data FROM courses ORDER BY scrapedAt DESC")
    return [Course.model_validate_json(row["data"]) for row in rows]


def upsertCourses(incoming: Iterable[Course]) -> int:
    inserted = 0
    with transaction() as conn:
        for course in incoming:
            cursor = conn.execute(
                "INSERT OR IGNORE INTO courses (id, source, scrapedAt, data) VALUES (?, ?, ?, ?)",
                (course.id, course.source.value, isoDate(course.scrapedAt), toJson(course)),
            )
            inserted += cursor.rowcount
    return inserted


def loadProfile() -> CandidateProfile:
    rows = query("SELECT data FROM profile WHERE id = 1")
    return CandidateProfile.model_validate_json(rows[0]["data"]) if rows else CandidateProfile()


def saveProfile(profile: CandidateProfile) -> CandidateProfile:
    profile.updatedAt = utcNow()
    with transaction() as conn:
        conn.execute(
            "INSERT INTO profile (id, data) VALUES (1, ?) ON CONFLICT (id) DO UPDATE SET data = excluded.data",
            (toJson(profile),),
        )
    return profile


InsightT = TypeVar("InsightT", bound=BaseModel)


def loadInsight(key: str, model: type[InsightT]) -> Optional[InsightT]:
    rows = query("SELECT data FROM insights WHERE key = ?", (key,))
    return model.model_validate_json(rows[0]["data"]) if rows else None


def saveInsight(key: str, value: BaseModel) -> None:
    with transaction() as conn:
        conn.execute(
            "INSERT INTO insights (key, data) VALUES (?, ?) ON CONFLICT (key) DO UPDATE SET data = excluded.data",
            (key, toJson(value)),
        )
