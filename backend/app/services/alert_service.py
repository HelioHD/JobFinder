from __future__ import annotations

from app.config import getSettings
from app.models.job import FilterRunResult, SavedFilter, utcNow
from app.services import storage
from app.services.email_service import EmailError, renderJobsEmail, sendEmail
from app.services.scrape_service import runScrape


def describeRun(totalFound: int, newCount: int, emailed: bool, errors: list[str]) -> str:
    if emailed:
        return f"ok: {totalFound} vagas / {newCount} novas → e-mail enviado"
    if newCount:
        reason = errors[-1] if errors else "alerta desativado"
        return f"ok: {totalFound} vagas / {newCount} novas (e-mail não enviado: {reason})"
    if totalFound:
        return f"sem novas: {totalFound} vagas (todas já enviadas)"
    if errors:
        return f"erro: {errors[0]}"
    return "sem vagas"


async def runSavedFilter(saved: SavedFilter) -> FilterRunResult:
    scrape = await runScrape(saved.filter)
    errors = list(scrape.errors)

    sentIds = storage.getSentFor(saved.id) if saved.onlyNew else set()
    newJobs = [job for job in scrape.jobs if job.id not in sentIds]

    emailed = False
    recipient = (saved.recipientEmail or getSettings().defaultRecipient or "").strip()
    if newJobs and saved.alertEnabled:
        if not recipient:
            errors.append("Sem destinatário (configure o e-mail no filtro ou DEFAULT_RECIPIENT no .env)")
        else:
            try:
                subject, body = renderJobsEmail(saved, newJobs)
                await sendEmail(recipient, subject, body)
                storage.markSentFor(saved.id, [job.id for job in newJobs])
                emailed = True
            except EmailError as error:
                errors.append(f"Falha ao enviar e-mail: {error}")
            except Exception as error:  # noqa: BLE001
                errors.append(f"Erro inesperado ao enviar e-mail: {error}")

    now = utcNow()

    def recordRun(current: SavedFilter) -> SavedFilter:
        current.lastRunAt = now
        current.lastRunStatus = describeRun(scrape.totalFound, len(newJobs), emailed, errors)
        if emailed:
            current.lastEmailAt = now
            current.totalEmailsSent += 1
        return current

    storage.updateFilter(saved.id, recordRun)

    return FilterRunResult(
        filterId=saved.id,
        filterName=saved.name,
        totalFound=scrape.totalFound,
        newJobsForFilter=len(newJobs),
        emailed=emailed,
        emailRecipient=recipient if emailed else None,
        errors=errors,
        ranAt=now,
    )
