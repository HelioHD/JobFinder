from __future__ import annotations

import re
from typing import Literal

from fastapi import APIRouter, HTTPException, Response

from app.models.resume import ReadabilityCheck, ResumeDocument, ResumeReview, ReviewRequest, ReviewSummary
from app.services import resume_builder, resume_review, storage
from app.services.ollama_client import isAvailable
from app.services.quick_score import profileReady

router = APIRouter(tags=["resume"])

MEDIA_TYPES = {
    "pdf": "application/pdf",
    "docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
}


def fileName(resume: ResumeDocument, extension: str) -> str:
    base = re.sub(r"[^\w]+", "-", resume.fullName.strip(), flags=re.ASCII).strip("-") or "curriculo"
    return f"curriculo-{base}.{extension}".lower()


@router.get("/resume/base", response_model=ResumeDocument)
async def baseResume() -> ResumeDocument:
    return resume_builder.fromProfile(storage.loadProfile())


@router.post("/resume/render")
async def renderResume(resume: ResumeDocument, format: Literal["pdf", "docx"] = "pdf") -> Response:
    content = await resume_builder.toPdf(resume) if format == "pdf" else resume_builder.toDocx(resume)
    return Response(
        content=content,
        media_type=MEDIA_TYPES[format],
        headers={"Content-Disposition": f'attachment; filename="{fileName(resume, format)}"'},
    )


@router.post("/resume/check", response_model=ReadabilityCheck)
async def checkResume(resume: ResumeDocument) -> ReadabilityCheck:
    return await resume_builder.checkReadability(resume)


@router.get("/reviews", response_model=list[ReviewSummary])
async def listReviews() -> list[ReviewSummary]:
    return resume_review.listReviews()


@router.post("/reviews", response_model=ResumeReview)
async def createReview(request: ReviewRequest) -> ResumeReview:
    profile = storage.loadProfile()
    if not profileReady(profile) or not (profile.cvText.strip() or profile.experiences):
        raise HTTPException(status_code=409, detail="Importe seu currículo em Meu perfil antes.")
    if resume_review.isRunning():
        raise HTTPException(status_code=409, detail="Já tem uma banca rodando; espere ela terminar.")
    if not await isAvailable():
        raise HTTPException(status_code=503, detail="IA local (Ollama) fora do ar.")
    try:
        review = await resume_review.createReview(request)
    except ValueError as error:
        raise HTTPException(status_code=422, detail=str(error)) from error
    resume_review.startReview(review.id)
    return review


@router.get("/reviews/{reviewId}", response_model=ResumeReview)
async def getReview(reviewId: str) -> ResumeReview:
    review = resume_review.getReview(reviewId)
    if not review:
        raise HTTPException(status_code=404, detail="Análise não encontrada.")
    return review


@router.put("/reviews/{reviewId}/resume", response_model=ResumeReview)
async def saveRewritten(reviewId: str, resume: ResumeDocument) -> ResumeReview:
    review = resume_review.getReview(reviewId)
    if not review:
        raise HTTPException(status_code=404, detail="Análise não encontrada.")
    review.rewritten = resume
    resume_review.saveReview(review)
    return review


@router.get("/reviews/{reviewId}/prompt")
async def reviewPrompt(reviewId: str) -> dict:
    review = resume_review.getReview(reviewId)
    if not review:
        raise HTTPException(status_code=404, detail="Análise não encontrada.")
    return {"prompt": resume_review.fullPrompt(review)}


@router.delete("/reviews/{reviewId}")
async def deleteReview(reviewId: str) -> dict:
    if not resume_review.deleteReview(reviewId):
        raise HTTPException(status_code=404, detail="Análise não encontrada.")
    return {"deleted": reviewId}
