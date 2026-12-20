from __future__ import annotations

from fastapi import APIRouter, Query
from fastapi.responses import Response

from app.models.job import utcNow
from app.services.export_service import applicationsCsv, jobsCsv

router = APIRouter(tags=["exports"])


def csvResponse(content: str, name: str) -> Response:
    fileName = f"jobfinder-{name}-{utcNow().astimezone().strftime('%Y-%m-%d')}.csv"
    return Response(
        content=content.encode("utf-8"),
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="{fileName}"'},
    )


@router.get("/export/jobs.csv")
async def exportJobs(maxAgeDays: int = Query(default=30, ge=0, le=3650)) -> Response:
    return csvResponse(jobsCsv(maxAgeDays), "vagas")


@router.get("/export/applications.csv")
async def exportApplications() -> Response:
    return csvResponse(applicationsCsv(), "candidaturas")
