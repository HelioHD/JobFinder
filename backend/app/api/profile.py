from __future__ import annotations

from fastapi import APIRouter, File, HTTPException, UploadFile

from app.models.profile import CandidateProfile, ImportRecord, ProfileImportResult
from app.services import storage
from app.services.linkedin_import import LinkedInImportError, parseLinkedInZip
from app.services.ollama_client import isAvailable
from app.services.pdf_import import PdfImportError, parsePdf

router = APIRouter(tags=["profile"])


@router.get("/profile", response_model=CandidateProfile)
async def getProfile() -> CandidateProfile:
    return storage.loadProfile()


@router.put("/profile", response_model=CandidateProfile)
async def putProfile(profile: CandidateProfile) -> CandidateProfile:
    return storage.saveProfile(profile)


@router.get("/profile/ai-status")
async def aiStatus() -> dict:
    return {"available": await isAvailable()}


@router.post("/profile/import/linkedin", response_model=ProfileImportResult)
async def importLinkedIn(file: UploadFile = File(...)) -> ProfileImportResult:
    content = await file.read()
    try:
        draft, warnings = parseLinkedInZip(content)
    except LinkedInImportError as error:
        raise HTTPException(status_code=422, detail=str(error)) from error
    recordImport("linkedin_zip", file.filename or "linkedin.zip")
    return ProfileImportResult(kind="linkedin_zip", fileName=file.filename or "", draft=draft, warnings=warnings)


@router.post("/profile/import/pdf", response_model=ProfileImportResult)
async def importPdf(file: UploadFile = File(...)) -> ProfileImportResult:
    content = await file.read()
    try:
        draft, text, usedAi, warnings = await parsePdf(content)
    except PdfImportError as error:
        raise HTTPException(status_code=422, detail=str(error)) from error
    profile = recordImport("pdf", file.filename or "cv.pdf")
    profile.cvText = text
    storage.saveProfile(profile)
    return ProfileImportResult(
        kind="pdf", fileName=file.filename or "", draft=draft, rawText=text, usedAi=usedAi, warnings=warnings
    )


def recordImport(kind: str, fileName: str) -> CandidateProfile:
    profile = storage.loadProfile()
    profile.imports.append(ImportRecord(kind=kind, fileName=fileName))
    return storage.saveProfile(profile)
