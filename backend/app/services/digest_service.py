from __future__ import annotations

import logging
from datetime import datetime
from typing import Optional

from app.config import getSettings
from app.models.dashboard import DashboardJob, DigestRunResult, DigestSettings, DigestSettingsUpdate, TodayDashboard
from app.models.job import JobFilter, LocationMode, utcNow
from app.models.profile import CandidateProfile
from app.services import dashboard_service, settings_store, storage
from app.services.email_service import escape, jobCardHtml, sendEmail
from app.services.scrape_service import runScrape

logger = logging.getLogger("jobfinder.digest")

MAX_SEARCH_KEYWORDS = 5
SEARCH_WINDOW_DAYS = 7
VERDICT_LABELS = {"strong": "candidate-se", "good": "vale tentar", "weak": "fraca", "no": "não combina"}


def recipientFor(settings: DigestSettings) -> str:
    config = getSettings()
    return settings.recipient.strip() or storage.loadProfile().email.strip() or config.defaultRecipient or config.gmailUser


def profileFilter(profile: CandidateProfile) -> Optional[JobFilter]:
    preferences = profile.preferences
    if not preferences.desiredRoles:
        return None
    return JobFilter(
        keywords=preferences.desiredRoles[:MAX_SEARCH_KEYWORDS],
        locationMode=preferences.locationModes[0] if preferences.locationModes else LocationMode.ANY,
        region=preferences.region or None,
        seniorities=preferences.seniorities,
        jobTypes=preferences.jobTypes,
        minSalary=preferences.minSalary,
        postedWithinDays=SEARCH_WINDOW_DAYS,
        limit=100,
    )


def windowText(hours: int) -> str:
    return f"{hours}h" if hours < 48 else f"{hours // 24} dias"


def shorten(text: str, limit: int = 140) -> str:
    return text if len(text) <= limit else text[: limit - 1].rstrip() + "…"


def scoredJobHtml(item: DashboardJob) -> str:
    if item.score is None:
        return jobCardHtml(item.job)
    verdict = f" · {VERDICT_LABELS.get(item.verdict or '', item.verdict or '')}" if item.verdict else ""
    summary = f" — {escape(shorten(item.summary))}" if item.summary else ""
    return (
        f'<div style="color:#93c5fd;font-size:12px;margin:0 0 4px 2px;">nota {item.score}{escape(verdict)}{summary}</div>'
        + jobCardHtml(item.job)
    )


def section(title: str, inner: str) -> str:
    return (
        f'<h2 style="color:#f1f5f9;font-size:15px;font-weight:600;margin:28px 0 12px;">{escape(title)}</h2>{inner}'
    )


def listItems(items: list[tuple[str, str]]) -> str:
    rows = []
    for title, detail in items:
        note = f'<br><span style="color:#94a3b8;font-size:12px;">{escape(detail)}</span>' if detail else ""
        rows.append(f'<li style="margin-bottom:8px;"><span style="color:#e2e8f0;">{escape(title)}</span>{note}</li>')
    return f'<ul style="color:#cbd5e1;font-size:14px;padding-left:18px;margin:0;">{"".join(rows)}</ul>'


def renderDigest(dashboard: TodayDashboard) -> tuple[str, str]:
    stats = dashboard.stats
    parts = [f"{stats.newJobs} vaga{'s' if stats.newJobs != 1 else ''} nova{'s' if stats.newJobs != 1 else ''}"]
    if dashboard.actions:
        parts.append(f"{len(dashboard.actions)} pra resolver")
    subject = f"[JobFinder] Resumo do dia: {', '.join(parts)}"

    numbers = (
        f"{stats.newJobs} novas nas últimas {windowText(dashboard.windowHours)} · {stats.activeApplications} candidaturas ativas · "
        f"{stats.appliedThisWeek} enviadas na semana"
    )
    body = ""
    if dashboard.actions:
        body += section("Pede ação", listItems([(action.title, action.detail) for action in dashboard.actions]))
    if dashboard.newJobs:
        heading = "Vagas novas que mais combinam com você" if dashboard.profileReady else "Vagas novas"
        body += section(heading, "\n".join(scoredJobHtml(item) for item in dashboard.newJobs))
    if dashboard.setup:
        body += section("Falta configurar", listItems([(step.label, step.detail) for step in dashboard.setup]))

    html = f"""<!DOCTYPE html>
    <html><head><meta charset="utf-8"></head>
    <body style="margin:0;padding:24px 16px;background:#020617;font-family:-apple-system,BlinkMacSystemFont,'Segoe UI',sans-serif;">
      <div style="max-width:680px;margin:0 auto;">
        <h1 style="color:#f1f5f9;font-size:20px;margin:0;font-weight:600;">Resumo do dia</h1>
        <p style="color:#64748b;font-size:13px;margin:6px 0 0;">{datetime.now().strftime("%d/%m/%Y %H:%M")} · {escape(numbers)}</p>
        {body}
        <div style="margin-top:24px;padding-top:16px;border-top:1px solid #1e293b;">
          <p style="color:#475569;font-size:11px;line-height:1.6;margin:0;">
            Resumo diário do JobFinder. Pra parar, desligue em Configurações → Resumo diário.
          </p>
        </div>
      </div>
    </body></html>"""
    return subject, html


def updateSettings(change: DigestSettingsUpdate) -> DigestSettings:
    current = settings_store.loadDigest()
    updated = current.model_copy(update=change.model_dump(exclude_none=True))
    updated.recipient = updated.recipient.strip()
    return settings_store.saveDigest(updated)


def recordResult(settings: DigestSettings, message: str, sent: bool) -> None:
    settings.lastResult = message
    if sent:
        settings.lastSentAt = utcNow()
    settings_store.saveDigest(settings)


async def runDigest(force: bool = False) -> DigestRunResult:
    settings = settings_store.loadDigest()
    recipient = recipientFor(settings)
    if not getSettings().emailConfigured:
        return DigestRunResult(sent=False, message="Gmail não configurado no backend/.env.")
    if not recipient:
        return DigestRunResult(sent=False, message="Sem destinatário: preencha o e-mail no resumo ou em Meu perfil.")

    searched = False
    if settings.searchBefore and (jobFilter := profileFilter(storage.loadProfile())):
        try:
            await runScrape(jobFilter)
            searched = True
        except Exception:  # noqa: BLE001
            logger.exception("digest search failed; sending with stored jobs")

    dashboard = dashboard_service.today()
    if settings.skipWhenEmpty and not force and not dashboard.newJobs and not dashboard.actions:
        message = "Nada novo hoje: resumo não enviado."
        recordResult(settings, message, sent=False)
        return DigestRunResult(sent=False, recipient=recipient, searched=searched, message=message)

    subject, html = renderDigest(dashboard)
    try:
        await sendEmail(recipient, subject, html)
    except Exception as error:  # noqa: BLE001
        message = f"Falha no envio: {error}"
        recordResult(settings, message, sent=False)
        return DigestRunResult(sent=False, recipient=recipient, searched=searched, message=message)

    message = f"Enviado pra {recipient}: {dashboard.stats.newJobs} vagas novas, {len(dashboard.actions)} ações."
    recordResult(settings, message, sent=True)
    return DigestRunResult(
        sent=True,
        recipient=recipient,
        newJobs=dashboard.stats.newJobs,
        actions=len(dashboard.actions),
        searched=searched,
        message=message,
    )
