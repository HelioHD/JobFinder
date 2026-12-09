from __future__ import annotations

from datetime import date, datetime, timedelta, timezone

from app.models.application import (
    CLOSED_STATUSES,
    Application,
    ApplicationCreate,
    ApplicationStats,
    ApplicationUpdate,
    ApplicationView,
    StatusChange,
)
from app.models.job import utcNow
from app.services import storage
from app.services.db import query, transaction

FOLLOW_UP_AFTER_DAYS = 7
# Statuses that mean the company answered; "saved" and "applied" are still waiting on them.
ANSWERED_STATUSES = {"interview", "test", "offer", "hired", "rejected"}


class ApplicationNotFound(Exception):
    pass


def save(application: Application) -> Application:
    application.updatedAt = utcNow()
    with transaction() as conn:
        conn.execute(
            "INSERT INTO applications (id, jobId, status, updatedAt, data) VALUES (?, ?, ?, ?, ?) "
            "ON CONFLICT (id) DO UPDATE SET status = excluded.status, updatedAt = excluded.updatedAt, data = excluded.data",
            (application.id, application.jobId, application.status, storage.isoDate(application.updatedAt), storage.toJson(application)),
        )
    return application


def get(applicationId: str) -> Application:
    rows = query("SELECT data FROM applications WHERE id = ?", (applicationId,))
    if not rows:
        raise ApplicationNotFound(applicationId)
    return Application.model_validate_json(rows[0]["data"])


def findByJob(jobId: str) -> Application | None:
    rows = query("SELECT data FROM applications WHERE jobId = ?", (jobId,))
    return Application.model_validate_json(rows[0]["data"]) if rows else None


def lastActivity(application: Application) -> datetime:
    return application.history[-1].at if application.history else application.createdAt


def toView(application: Application, today: date | None = None) -> ApplicationView:
    today = today or utcNow().date()
    days = (utcNow() - lastActivity(application)).days
    due, reason = False, ""
    if application.status not in CLOSED_STATUSES:
        if application.nextStepDate and application.nextStepDate <= today:
            due, reason = True, application.nextStep or "Próximo passo para hoje"
        elif application.status == "applied" and not application.nextStepDate and days >= FOLLOW_UP_AFTER_DAYS:
            due, reason = True, f"Sem resposta há {days} dias: vale um follow-up"
    return ApplicationView(**application.model_dump(), daysSinceUpdate=days, followUpDue=due, followUpReason=reason)


def listAll() -> list[ApplicationView]:
    rows = query("SELECT data FROM applications ORDER BY updatedAt DESC")
    return [toView(Application.model_validate_json(row["data"])) for row in rows]


def create(request: ApplicationCreate) -> tuple[Application, bool]:
    if request.jobId:
        existing = findByJob(request.jobId)
        if existing:
            return existing, False
        job = storage.getJob(request.jobId)
        if job:
            application = Application(
                jobId=job.id,
                jobTitle=job.title,
                company=job.company,
                url=str(job.url),
                source=job.source.value,
                location=job.location,
            )
        elif request.jobTitle.strip():
            # A live search result merged into another stored listing keeps its own id; trust what the card sent.
            application = Application(jobId=request.jobId, jobTitle=request.jobTitle.strip(), company=request.company.strip(), url=request.url.strip(), location=request.location.strip(), source=request.source)
        else:
            raise ApplicationNotFound(request.jobId)
    else:
        application = Application(jobTitle=request.jobTitle.strip(), company=request.company.strip(), url=request.url.strip(), location=request.location.strip(), source="manual")
    application.notes = request.notes
    application.reviewId = request.reviewId
    setStatus(application, request.status, "")
    return save(application), True


def setStatus(application: Application, status: str, note: str) -> None:
    if application.history and application.history[-1].status == status and not note:
        return
    application.status = status  # type: ignore[assignment]
    application.history.append(StatusChange(status=status, note=note))  # type: ignore[arg-type]
    if status == "applied" and not application.appliedAt:
        application.appliedAt = utcNow()


def update(applicationId: str, change: ApplicationUpdate) -> ApplicationView:
    application = get(applicationId)
    if change.status:
        setStatus(application, change.status, change.statusNote.strip())
    for field in ("nextStep", "contactName", "contactEmail", "salary", "notes", "reviewId", "appliedAt"):
        value = getattr(change, field)
        if value is not None:
            setattr(application, field, value)
    if change.clearNextStepDate:
        application.nextStepDate = None
    elif change.nextStepDate is not None:
        application.nextStepDate = change.nextStepDate
    return toView(save(application))


def delete(applicationId: str) -> bool:
    with transaction() as conn:
        return conn.execute("DELETE FROM applications WHERE id = ?", (applicationId,)).rowcount > 0


def stats() -> ApplicationStats:
    views = listAll()
    byStatus: dict[str, int] = {}
    for view in views:
        byStatus[view.status] = byStatus.get(view.status, 0) + 1
    weekAgo = datetime.now(timezone.utc) - timedelta(days=7)
    sent = [view for view in views if view.appliedAt]
    answered = [view for view in sent if any(change.status in ANSWERED_STATUSES for change in view.history)]
    return ApplicationStats(
        byStatus=byStatus,
        active=sum(1 for view in views if view.status not in CLOSED_STATUSES),
        appliedThisWeek=sum(1 for view in sent if view.appliedAt and view.appliedAt >= weekAgo),
        followUpsDue=sum(1 for view in views if view.followUpDue),
        responseRate=round(len(answered) / len(sent), 2) if len(sent) >= 5 else None,
    )
