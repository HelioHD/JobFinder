from __future__ import annotations

import asyncio
import html
import smtplib
import ssl
from dataclasses import dataclass
from datetime import datetime
from email.message import EmailMessage
from email.utils import formataddr
from typing import Optional

from app.config import getSettings
from app.models.job import Job, JobType, SavedFilter

SMTP_HOST = "smtp.gmail.com"
SMTP_PORT = 587

JOB_TYPE_LABELS = {
    JobType.FULL_TIME: "Full-time",
    JobType.PART_TIME: "Part-time",
    JobType.FREELANCE: "Freelancer",
    JobType.CONTRACT: "PJ",
    JobType.INTERNSHIP: "Estágio",
    JobType.TEMPORARY: "Temporário",
}

CHIP_STYLE = "background:#1e293b;color:#cbd5e1;padding:2px 8px;border-radius:4px;font-size:11px;margin-left:4px;"


class EmailError(Exception):
    pass


@dataclass
class EmailStatus:
    configured: bool
    user: str
    maskedPassword: str
    defaultRecipient: str


def maskSecret(secret: str) -> str:
    if len(secret) < 4:
        return "•" * len(secret)
    return secret[:2] + "•" * (len(secret) - 4) + secret[-2:]


def getStatus() -> EmailStatus:
    settings = getSettings()
    return EmailStatus(
        configured=settings.emailConfigured,
        user=settings.gmailUser,
        maskedPassword=maskSecret(settings.gmailAppPassword),
        defaultRecipient=settings.defaultRecipient,
    )


def escape(value: Optional[str]) -> str:
    return html.escape(value or "", quote=True)


def jobCardHtml(job: Job) -> str:
    chips = ['<span style="' + CHIP_STYLE + 'color:#7dd3fc;">Remoto</span>'] if job.isRemote else []
    chips += [
        f'<span style="{CHIP_STYLE}">{escape(JOB_TYPE_LABELS.get(jobType, jobType.value))}</span>'
        for jobType in job.jobTypes
        if jobType in JOB_TYPE_LABELS
    ]
    posted = f' · postada {job.postedAt.strftime("%d/%m/%Y")}' if job.postedAt else ""
    salary = (
        f"<br><span style='color:#10b981;font-size:13px;font-weight:500;'>{escape(job.salaryText)}</span>"
        if job.salaryText
        else ""
    )
    url = escape(str(job.url))
    return f"""
    <div style="background:#0f172a;border:1px solid #1e293b;border-radius:8px;padding:16px;margin-bottom:12px;">
      <div style="display:flex;justify-content:space-between;align-items:start;gap:12px;">
        <div style="flex:1;">
          <a href="{url}" style="color:#e2e8f0;font-size:15px;font-weight:600;text-decoration:none;">{escape(job.title)}</a>
          <div style="color:#94a3b8;font-size:13px;margin-top:4px;">{escape(job.company)}</div>
          <div style="color:#64748b;font-size:12px;margin-top:2px;">{escape(job.location) or 'Local não informado'}{posted}</div>
          {salary}
        </div>
        <div style="text-align:right;">{''.join(chips)}</div>
      </div>
      <div style="margin-top:12px;">
        <a href="{url}" style="display:inline-block;background:#4f46e5;color:#fff;padding:6px 14px;border-radius:6px;text-decoration:none;font-size:13px;font-weight:500;">Ver vaga →</a>
        <span style="color:#64748b;font-size:11px;margin-left:8px;">via {escape(job.source.value)}</span>
      </div>
    </div>
    """


def renderJobsEmail(savedFilter: SavedFilter, jobs: list[Job]) -> tuple[str, str]:
    count = len(jobs)
    plural = "s" if count != 1 else ""
    subject = f"[JobFinder] {count} vaga{plural} nova{plural} — {savedFilter.name}"
    name = escape(savedFilter.name)
    cards = "\n".join(jobCardHtml(job) for job in jobs)
    body = f"""<!DOCTYPE html>
    <html><head><meta charset="utf-8"></head>
    <body style="margin:0;padding:24px 16px;background:#020617;font-family:-apple-system,BlinkMacSystemFont,'Segoe UI',sans-serif;">
      <div style="max-width:680px;margin:0 auto;">
        <div style="margin-bottom:24px;">
          <h1 style="color:#f1f5f9;font-size:20px;margin:0;font-weight:600;">
            {count} vaga{plural} nova{plural} pro filtro <span style="color:#a78bfa;">"{name}"</span>
          </h1>
          <p style="color:#64748b;font-size:13px;margin:6px 0 0;">{datetime.now().strftime("%d/%m/%Y %H:%M")} · JobFinder</p>
        </div>
        {cards}
        <div style="margin-top:24px;padding-top:16px;border-top:1px solid #1e293b;">
          <p style="color:#475569;font-size:11px;line-height:1.6;margin:0;">
            Esse e-mail foi enviado porque o filtro <strong>"{name}"</strong> está com alertas ativos.
            Pra parar de receber, abra o JobFinder e desative ou apague o filtro.
          </p>
        </div>
      </div>
    </body></html>"""
    return subject, body


def renderTestEmail() -> tuple[str, str]:
    body = """<!DOCTYPE html>
    <html><body style="margin:0;padding:32px;background:#020617;font-family:sans-serif;">
      <div style="max-width:520px;margin:0 auto;background:#0f172a;border:1px solid #1e293b;border-radius:8px;padding:24px;">
        <h1 style="color:#f1f5f9;font-size:18px;margin:0 0 8px;">Tudo funcionando</h1>
        <p style="color:#94a3b8;font-size:14px;line-height:1.5;margin:0;">
          O JobFinder conseguiu se conectar ao Gmail SMTP e mandar e-mail.
          Os alertas automáticos usam essa mesma configuração.
        </p>
      </div>
    </body></html>"""
    return "[JobFinder] E-mail de teste", body


@dataclass
class Attachment:
    fileName: str
    content: bytes
    mimeType: str = "application/pdf"


def newMessage(to: str, subject: str) -> EmailMessage:
    settings = getSettings()
    if not settings.emailConfigured:
        raise EmailError("Credenciais SMTP não configuradas (GMAIL_USER e GMAIL_APP_PASSWORD).")
    if not to:
        raise EmailError("Destinatário não informado.")
    message = EmailMessage()
    message["Subject"] = subject
    message["From"] = settings.gmailUser
    message["To"] = to
    return message


def sendSync(to: str, subject: str, htmlBody: str) -> None:
    message = newMessage(to, subject)
    message.set_content("Esta mensagem requer um cliente que renderize HTML.")
    message.add_alternative(htmlBody, subtype="html")
    deliver(message)


def sendPlainSync(to: str, subject: str, body: str, attachments: list[Attachment], fromName: str = "", replyTo: str = "") -> None:
    # Plain text on purpose: an application should read like a person's e-mail, not a newsletter.
    message = newMessage(to, subject)
    if fromName:
        message.replace_header("From", formataddr((fromName, getSettings().gmailUser)))
    if replyTo and replyTo.lower() != getSettings().gmailUser.lower():
        message["Reply-To"] = replyTo
    message.set_content(body)
    for attachment in attachments:
        mainType, subType = attachment.mimeType.split("/", 1)
        message.add_attachment(attachment.content, maintype=mainType, subtype=subType, filename=attachment.fileName)
    deliver(message)


def deliver(message: EmailMessage) -> None:
    settings = getSettings()
    try:
        with smtplib.SMTP(SMTP_HOST, SMTP_PORT, timeout=30) as server:
            server.starttls(context=ssl.create_default_context())
            server.login(settings.gmailUser, settings.gmailAppPassword)
            server.send_message(message)
    except smtplib.SMTPAuthenticationError as error:
        detail = error.smtp_error.decode("utf-8", "ignore") if isinstance(error.smtp_error, bytes) else error.smtp_error
        raise EmailError(f"Falha de autenticação no Gmail SMTP: {error.smtp_code} {detail}") from error
    except smtplib.SMTPException as error:
        raise EmailError(f"Erro SMTP: {error}") from error
    except OSError as error:
        raise EmailError(f"Erro de rede ao conectar no Gmail: {error}") from error


async def sendEmail(to: str, subject: str, htmlBody: str) -> None:
    await asyncio.to_thread(sendSync, to, subject, htmlBody)


async def sendPlainEmail(
    to: str, subject: str, body: str, attachments: list[Attachment], fromName: str = "", replyTo: str = ""
) -> None:
    await asyncio.to_thread(sendPlainSync, to, subject, body, attachments, fromName, replyTo)
