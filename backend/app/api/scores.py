from __future__ import annotations

from fastapi import APIRouter, HTTPException

from app.models.score import RankedJob, RankedJobsResponse, ScoringRunRequest, ScoringStatus
from app.services import scoring_service, storage
from app.services.ollama_client import OllamaUnavailable, isAvailable
from app.services.quick_score import profileReady

router = APIRouter(tags=["scores"])


@router.get("/scores/ranked", response_model=RankedJobsResponse)
async def rankedJobs(limit: int = 50, offset: int = 0, minScore: int = 0, maxAgeDays: int = 30) -> RankedJobsResponse:
    return scoring_service.ranked(limit, offset, minScore, maxAgeDays)


@router.get("/scores/status", response_model=ScoringStatus)
async def scoringStatus() -> ScoringStatus:
    return scoring_service.status


@router.post("/scores/run", response_model=ScoringStatus)
async def runScoring(request: ScoringRunRequest) -> ScoringStatus:
    if not profileReady(storage.loadProfile()):
        raise HTTPException(status_code=409, detail="Preencha o perfil (cargos desejados ou competências) antes.")
    if not await isAvailable():
        raise HTTPException(status_code=503, detail="IA local (Ollama) fora do ar.")
    if not scoring_service.startAiScoring(request.limit, request.maxAgeDays):
        raise HTTPException(status_code=409, detail="Já existe uma pontuação em andamento.")
    return scoring_service.status


@router.post("/scores/{jobId}/rescore", response_model=RankedJob)
async def rescore(jobId: str) -> RankedJob:
    if scoring_service.status.running:
        raise HTTPException(status_code=409, detail="Espere a pontuação em andamento terminar.")
    try:
        result = await scoring_service.rescoreJob(jobId)
    except OllamaUnavailable as error:
        raise HTTPException(status_code=503, detail=str(error)) from error
    if not result:
        raise HTTPException(status_code=404, detail="Vaga não encontrada.")
    return result
