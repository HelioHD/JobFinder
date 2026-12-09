from __future__ import annotations

from fastapi import APIRouter, HTTPException, Response

from app.models.application import ApplicationCreate, ApplicationStats, ApplicationUpdate, ApplicationView
from app.services import application_service
from app.services.application_service import ApplicationNotFound

router = APIRouter(tags=["applications"])


@router.get("/applications", response_model=list[ApplicationView])
async def listApplications() -> list[ApplicationView]:
    return application_service.listAll()


@router.get("/applications/stats", response_model=ApplicationStats)
async def applicationStats() -> ApplicationStats:
    return application_service.stats()


@router.post("/applications", response_model=ApplicationView)
async def createApplication(request: ApplicationCreate, response: Response) -> ApplicationView:
    if not request.jobId and not request.jobTitle.strip():
        raise HTTPException(status_code=422, detail="Informe a vaga ou pelo menos o cargo.")
    try:
        application, created = application_service.create(request)
    except ApplicationNotFound as error:
        raise HTTPException(status_code=404, detail="Vaga não encontrada.") from error
    response.status_code = 201 if created else 200
    return application_service.toView(application)


@router.patch("/applications/{applicationId}", response_model=ApplicationView)
async def updateApplication(applicationId: str, change: ApplicationUpdate) -> ApplicationView:
    try:
        return application_service.update(applicationId, change)
    except ApplicationNotFound as error:
        raise HTTPException(status_code=404, detail="Candidatura não encontrada.") from error


@router.delete("/applications/{applicationId}")
async def deleteApplication(applicationId: str) -> dict:
    if not application_service.delete(applicationId):
        raise HTTPException(status_code=404, detail="Candidatura não encontrada.")
    return {"deleted": applicationId}
