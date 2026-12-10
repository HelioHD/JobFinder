from __future__ import annotations

from fastapi import APIRouter, HTTPException, Response

from app.models.outbox import DraftCreate, DraftUpdate, EmailDraftView, JobWithEmail, OutboxStatus
from app.services import outbox_service
from app.services.outbox_service import DraftNotFound, OutboxError

router = APIRouter(tags=["outbox"])


def notFound() -> HTTPException:
    return HTTPException(status_code=404, detail="Rascunho não encontrado.")


@router.get("/outbox/status", response_model=OutboxStatus)
async def outboxStatus() -> OutboxStatus:
    return outbox_service.status()


@router.get("/outbox/drafts", response_model=list[EmailDraftView])
async def listDrafts() -> list[EmailDraftView]:
    return outbox_service.listDrafts()


@router.get("/outbox/jobs-with-email", response_model=list[JobWithEmail])
async def jobsWithEmail() -> list[JobWithEmail]:
    return outbox_service.jobsWithEmail()


@router.post("/outbox/drafts", response_model=EmailDraftView)
async def createDraft(request: DraftCreate) -> EmailDraftView:
    try:
        draft = await outbox_service.createDraft(request.jobId)
    except DraftNotFound as error:
        raise HTTPException(status_code=404, detail="Vaga não encontrada.") from error
    except OutboxError as error:
        raise HTTPException(status_code=409, detail=str(error)) from error
    return outbox_service.toView(draft)


@router.patch("/outbox/drafts/{draftId}", response_model=EmailDraftView)
async def updateDraft(draftId: str, change: DraftUpdate) -> EmailDraftView:
    try:
        return outbox_service.updateDraft(draftId, change)
    except DraftNotFound as error:
        raise notFound() from error
    except OutboxError as error:
        raise HTTPException(status_code=409, detail=str(error)) from error


@router.get("/outbox/drafts/{draftId}/attachment")
async def previewAttachment(draftId: str) -> Response:
    try:
        attachment = await outbox_service.buildAttachment(outbox_service.getDraft(draftId))
    except DraftNotFound as error:
        raise notFound() from error
    except OutboxError as error:
        raise HTTPException(status_code=409, detail=str(error)) from error
    if not attachment:
        raise HTTPException(status_code=404, detail="Esse e-mail vai sem anexo.")
    return Response(
        content=attachment.content,
        media_type=attachment.mimeType,
        headers={"Content-Disposition": f'inline; filename="{attachment.fileName}"'},
    )


@router.post("/outbox/drafts/{draftId}/send", response_model=EmailDraftView)
async def sendDraft(draftId: str) -> EmailDraftView:
    try:
        return await outbox_service.send(draftId)
    except DraftNotFound as error:
        raise notFound() from error
    except OutboxError as error:
        raise HTTPException(status_code=409, detail=str(error)) from error


@router.post("/outbox/drafts/{draftId}/applied-elsewhere", response_model=EmailDraftView)
async def appliedElsewhere(draftId: str) -> EmailDraftView:
    try:
        return outbox_service.markAppliedElsewhere(draftId)
    except DraftNotFound as error:
        raise notFound() from error
    except OutboxError as error:
        raise HTTPException(status_code=409, detail=str(error)) from error


@router.delete("/outbox/drafts/{draftId}")
async def discardDraft(draftId: str) -> dict:
    try:
        outbox_service.deleteDraft(draftId)
    except DraftNotFound as error:
        raise notFound() from error
    except OutboxError as error:
        raise HTTPException(status_code=409, detail=str(error)) from error
    return {"deleted": draftId}
