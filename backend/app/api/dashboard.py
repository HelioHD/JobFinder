from __future__ import annotations

from fastapi import APIRouter, Query

from app.models.dashboard import DigestRunResult, DigestSettings, DigestSettingsUpdate, TodayDashboard
from app.services import dashboard_service, digest_service, scheduler, settings_store

router = APIRouter(tags=["dashboard"])


@router.get("/dashboard/today", response_model=TodayDashboard)
async def todayDashboard(windowHours: int = Query(default=24, ge=1, le=168)) -> TodayDashboard:
    return dashboard_service.today(windowHours)


@router.get("/dashboard/digest", response_model=DigestSettings)
async def digestSettings() -> DigestSettings:
    return settings_store.loadDigest()


@router.put("/dashboard/digest", response_model=DigestSettings)
async def updateDigestSettings(change: DigestSettingsUpdate) -> DigestSettings:
    updated = digest_service.updateSettings(change)
    scheduler.reloadJobs()
    return updated


@router.post("/dashboard/digest/send-now", response_model=DigestRunResult)
async def sendDigestNow() -> DigestRunResult:
    return await digest_service.runDigest(force=True)
