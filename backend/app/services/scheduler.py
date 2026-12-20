from __future__ import annotations

import logging

from apscheduler.schedulers.asyncio import AsyncIOScheduler
from apscheduler.triggers.cron import CronTrigger

from app.models.job import AlertFrequency
from app.services import settings_store, storage
from app.services.alert_service import runSavedFilter
from app.services.digest_service import runDigest

logger = logging.getLogger("jobfinder.scheduler")

TIMEZONE = "America/Sao_Paulo"
TRIGGERS: dict[AlertFrequency, dict] = {
    AlertFrequency.HOURLY: {"minute": 5},
    AlertFrequency.EVERY_4H: {"hour": "0,4,8,12,16,20", "minute": 5},
    AlertFrequency.DAILY: {"hour": 8, "minute": 5},
    AlertFrequency.WEEKLY: {"day_of_week": "mon", "hour": 8, "minute": 5},
}

scheduler = AsyncIOScheduler(timezone=TIMEZONE)


async def runScheduledFilter(filterId: str) -> None:
    saved = storage.getFilter(filterId)
    if not saved or not saved.alertEnabled:
        return
    try:
        result = await runSavedFilter(saved)
        logger.info(
            "filter %s (%s): %d jobs, %d new, emailed=%s",
            filterId, saved.name, result.totalFound, result.newJobsForFilter, result.emailed,
        )
    except Exception:  # noqa: BLE001
        logger.exception("filter %s failed", filterId)


async def runScheduledDigest() -> None:
    try:
        result = await runDigest()
        logger.info("digest: %s", result.message)
    except Exception:  # noqa: BLE001
        logger.exception("digest failed")


def start() -> None:
    if not scheduler.running:
        scheduler.start()
    reloadJobs()


def shutdown() -> None:
    if scheduler.running:
        scheduler.shutdown(wait=False)


def reloadJobs() -> None:
    scheduler.remove_all_jobs()
    active = [saved for saved in storage.loadFilters() if saved.alertEnabled]
    for saved in active:
        scheduler.add_job(
            runScheduledFilter,
            trigger=CronTrigger(**TRIGGERS[saved.alertFrequency]),
            args=[saved.id],
            id=f"filter:{saved.id}",
            name=f"alert:{saved.name}",
            replace_existing=True,
            misfire_grace_time=3600,
            coalesce=True,
        )
    digest = settings_store.loadDigest()
    if digest.enabled:
        scheduler.add_job(
            runScheduledDigest,
            trigger=CronTrigger(hour=digest.hour, minute=0),
            id="digest",
            name="resumo diário",
            replace_existing=True,
            misfire_grace_time=3600,
            coalesce=True,
        )
    logger.info("scheduled %d active filters, digest %s", len(active), "on" if digest.enabled else "off")


def listScheduled() -> list[dict]:
    return [
        {
            "id": job.id,
            "name": job.name,
            "nextRunTime": job.next_run_time.isoformat() if job.next_run_time else None,
        }
        for job in scheduler.get_jobs()
    ]
