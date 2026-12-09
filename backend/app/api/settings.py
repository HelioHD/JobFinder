from __future__ import annotations

from fastapi import APIRouter

from app.services import scheduler
from app.services.email_service import SMTP_HOST, SMTP_PORT, getStatus

router = APIRouter(tags=["settings"])


@router.get("/settings")
async def getSettingsStatus() -> dict:
    status = getStatus()
    return {
        "email": {
            "configured": status.configured,
            "user": status.user,
            "maskedPassword": status.maskedPassword,
            "defaultRecipient": status.defaultRecipient,
            "smtpHost": SMTP_HOST,
            "smtpPort": SMTP_PORT,
        },
        "scheduler": {
            "running": scheduler.scheduler.running,
            "scheduledJobs": scheduler.listScheduled(),
        },
    }
