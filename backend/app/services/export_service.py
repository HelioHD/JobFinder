from __future__ import annotations

import csv
import io
from datetime import date, datetime, timedelta
from typing import Any, Iterable

from app.models.job import JobSource, utcNow
from app.models.score import JobScore
from app.services import application_service, storage
from app.services.db import query
from app.services.quick_score import profileReady
from app.services.scoring_service import ensureQuickScores

# Semicolon + BOM is what Excel in pt-BR opens straight into columns.
DELIMITER = ";"
BOM = "\ufeff"
FORMULA_PREFIXES = ("=", "+", "-", "@", "\t", "\r")

STATUS_LABELS = {
    "saved": "Salva",
    "applied": "Candidatei",
    "interview": "Entrevista",
    "test": "Teste / case",
    "offer": "Proposta",
    "hired": "Contratado",
    "rejected": "Não passou",
    "withdrawn": "Desisti",
}
VERDICT_LABELS = {"strong": "Candidate-se", "good": "Vale tentar", "weak": "Fraca", "no": "Não combina"}


def cell(value: Any) -> str:
    if value is None:
        return ""
    if isinstance(value, bool):
        return "sim" if value else "não"
    if isinstance(value, datetime):
        return value.astimezone().strftime("%d/%m/%Y %H:%M")
    if isinstance(value, date):
        return value.strftime("%d/%m/%Y")
    if isinstance(value, JobSource):
        return value.value
    text = " ".join(str(value).split())
    # Spreadsheets run cells starting with these as formulas (CSV injection).
    return f"'{text}" if text.startswith(FORMULA_PREFIXES) else text


def toCsv(header: list[str], rows: Iterable[list[Any]]) -> str:
    buffer = io.StringIO()
    writer = csv.writer(buffer, delimiter=DELIMITER, lineterminator="\r\n")
    writer.writerow(header)
    for row in rows:
        writer.writerow([cell(value) for value in row])
    return BOM + buffer.getvalue()


def jobsCsv(maxAgeDays: int) -> str:
    cutoff = utcNow() - timedelta(days=maxAgeDays) if maxAgeDays > 0 else None
    jobs = [job for job in storage.loadJobs() if cutoff is None or job.sortDate >= cutoff]
    scores: dict[str, JobScore] = {}
    profile = storage.loadProfile()
    if profileReady(profile):
        currentHash = ensureQuickScores(profile)
        rows = query("SELECT data FROM jobScores WHERE profileHash = ?", (currentHash,))
        scores = {score.jobId: score for score in (JobScore.model_validate_json(row["data"]) for row in rows)}
    tracked = {view.jobId: view.status for view in application_service.listAll() if view.jobId}
    header = [
        "Título", "Empresa", "Local", "Remoto", "Fonte", "Publicada", "Coletada", "Salário",
        "Nota", "Veredito da IA", "No quadro", "Link",
    ]
    lines = []
    for job in jobs:
        score = scores.get(job.id)
        lines.append([
            job.title, job.company, job.location, job.isRemote, job.source, job.postedAt, job.scrapedAt, job.salaryText,
            score.finalScore if score else None,
            VERDICT_LABELS.get(score.ai.verdict) if score and score.ai else None,
            STATUS_LABELS.get(tracked.get(job.id, ""), ""),
            str(job.url),
        ])
    return toCsv(header, lines)


def applicationsCsv() -> str:
    header = [
        "Vaga", "Empresa", "Status", "Candidatei em", "Próximo passo", "Data do próximo passo", "Contato",
        "E-mail do contato", "Salário", "Dias sem novidade", "Follow-up pendente", "Fonte", "Link", "Notas",
    ]
    lines = [
        [
            view.jobTitle, view.company, STATUS_LABELS.get(view.status, view.status), view.appliedAt, view.nextStep,
            view.nextStepDate, view.contactName, view.contactEmail, view.salary, view.daysSinceUpdate, view.followUpDue,
            view.source, view.url, view.notes,
        ]
        for view in application_service.listAll()
    ]
    return toCsv(header, lines)
