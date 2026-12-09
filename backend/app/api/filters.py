from __future__ import annotations

import secrets

from fastapi import APIRouter, Body, HTTPException

from app.config import getSettings
from app.models.job import FilterRunResult, SavedFilter, SavedFilterCreate, SavedFilterUpdate, utcNow
from app.services import scheduler, storage
from app.services.alert_service import runSavedFilter
from app.services.email_service import EmailError, renderTestEmail, sendEmail

router = APIRouter(prefix="/filters", tags=["filters"])

NOT_FOUND = "filtro não encontrado"


def requireFilter(filterId: str) -> SavedFilter:
    saved = storage.getFilter(filterId)
    if not saved:
        raise HTTPException(404, NOT_FOUND)
    return saved


@router.get("", response_model=list[SavedFilter])
async def listFilters() -> list[SavedFilter]:
    return storage.loadFilters()


@router.post("", response_model=SavedFilter)
async def createFilter(payload: SavedFilterCreate) -> SavedFilter:
    saved = SavedFilter(
        id=secrets.token_urlsafe(8),
        **payload.model_dump(exclude={"name", "recipientEmail"}),
        name=payload.name.strip(),
        recipientEmail=payload.recipientEmail or None,
    )
    storage.addFilter(saved)
    scheduler.reloadJobs()
    return saved


@router.get("/_/scheduled")
async def listScheduled() -> list[dict]:
    return scheduler.listScheduled()


@router.get("/{filterId}", response_model=SavedFilter)
async def getFilter(filterId: str) -> SavedFilter:
    return requireFilter(filterId)


@router.patch("/{filterId}", response_model=SavedFilter)
async def updateFilter(filterId: str, payload: SavedFilterUpdate) -> SavedFilter:
    changes = payload.model_dump(exclude_unset=True, exclude_none=True)
    if "name" in changes:
        changes["name"] = changes["name"].strip()
    if "recipientEmail" in changes:
        changes["recipientEmail"] = changes["recipientEmail"] or None

    def applyChanges(saved: SavedFilter) -> SavedFilter:
        return saved.model_copy(update={**changes, "filter": payload.filter or saved.filter})

    updated = storage.updateFilter(filterId, applyChanges)
    if not updated:
        raise HTTPException(404, NOT_FOUND)
    scheduler.reloadJobs()
    return updated


@router.delete("/{filterId}")
async def deleteFilter(filterId: str) -> dict:
    if not storage.deleteFilter(filterId):
        raise HTTPException(404, NOT_FOUND)
    scheduler.reloadJobs()
    return {"deleted": filterId}


@router.post("/{filterId}/run-now", response_model=FilterRunResult)
async def runNow(filterId: str) -> FilterRunResult:
    return await runSavedFilter(requireFilter(filterId))


@router.post("/{filterId}/reset-sent")
async def resetSent(filterId: str) -> dict:
    requireFilter(filterId)
    storage.clearSentFor(filterId)
    return {"reset": filterId}


@router.post("/test-email")
async def testEmail(payload: dict = Body(default_factory=dict)) -> dict:
    settings = getSettings()
    to = (payload.get("to") or settings.defaultRecipient or settings.gmailUser or "").strip()
    if not to:
        raise HTTPException(400, "Sem destinatário (informe 'to' ou configure DEFAULT_RECIPIENT)")
    subject, body = renderTestEmail()
    try:
        await sendEmail(to, subject, body)
    except EmailError as error:
        raise HTTPException(502, f"Falha ao enviar: {error}") from error
    return {"sent": True, "to": to, "at": utcNow().isoformat()}
