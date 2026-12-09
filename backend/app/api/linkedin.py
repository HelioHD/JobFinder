from __future__ import annotations

from typing import Optional

from fastapi import APIRouter, HTTPException

from app.models.linkedin import LinkedInAnalysis, LinkedInSuggestions
from app.services import linkedin_analysis, storage
from app.services.ollama_client import OllamaUnavailable, isAvailable
from app.services.quick_score import profileReady

router = APIRouter(tags=["linkedin"])


@router.get("/linkedin/analysis", response_model=LinkedInAnalysis)
async def getAnalysis() -> LinkedInAnalysis:
    return linkedin_analysis.analyze()


@router.get("/linkedin/suggestions", response_model=Optional[LinkedInSuggestions])
async def getSuggestions() -> Optional[LinkedInSuggestions]:
    return storage.loadInsight("linkedinSuggestions", LinkedInSuggestions)


@router.post("/linkedin/suggestions", response_model=LinkedInSuggestions)
async def createSuggestions() -> LinkedInSuggestions:
    if not profileReady(storage.loadProfile()):
        raise HTTPException(status_code=409, detail="Preencha o perfil antes.")
    if not await isAvailable():
        raise HTTPException(status_code=503, detail="IA local (Ollama) fora do ar.")
    try:
        return await linkedin_analysis.generateSuggestions()
    except OllamaUnavailable as error:
        raise HTTPException(status_code=503, detail=str(error)) from error
