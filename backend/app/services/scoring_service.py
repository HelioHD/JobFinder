from __future__ import annotations

import asyncio
import hashlib
import logging
from datetime import timedelta

from app.models.job import Job, utcNow
from app.models.profile import CandidateProfile
from app.models.score import AiAssessment, JobScore, RankedJob, RankedJobsResponse, ScoringStatus
from app.services import storage
from app.services.db import query, transaction
from app.services.job_details import enrichDescription, isThin
from app.services.ollama_client import OllamaUnavailable, generateStructured
from app.services.quick_score import dealBreakerHits, plainText, profileReady, quickScore

logger = logging.getLogger("jobfinder.scoring")

MAX_DESCRIPTION_CHARS = 3000
DEFAULT_MAX_AGE_DAYS = 30

SYSTEM_PROMPT = (
    "Você é um recrutador experiente no Brasil avaliando se uma vaga combina com um candidato. "
    "Seja honesto e específico: não infle a nota. Responda só com o JSON pedido, em português.\n"
    "score: 0 a 100. 85+ = candidato forte, deveria se candidatar já. 65-84 = bom, vale tentar. "
    "40-64 = fraco, faltam requisitos importantes. abaixo de 40 = não combina.\n"
    "verdict: strong (85+), good (65-84), weak (40-64), no (<40).\n"
    "summary: uma frase curta dizendo por quê.\n"
    "matches: até 4 requisitos escritos na vaga que o candidato atende. Nunca liste algo que a vaga não menciona.\n"
    "gaps: até 4 requisitos escritos na vaga que não aparecem em nenhum lugar do perfil (competências, experiência, "
    "formação). Se o candidato lista a competência, ela não é lacuna. Não invente requisitos.\n"
    "Se a descrição da vaga estiver vazia, avalie pelo cargo, deixe gaps vazio "
    "e comece o summary com 'Vaga sem descrição:'.\n"
    "dealBreakersFound: deixe vazio (é preenchido pelo sistema)."
)

status = ScoringStatus()
runnerTask: asyncio.Task | None = None


def profileHash(profile: CandidateProfile) -> str:
    relevant = profile.model_dump_json(include={"headline", "summary", "skills", "experiences", "education", "certifications", "languages", "preferences"})
    return hashlib.sha1(relevant.encode("utf-8")).hexdigest()[:16]


def profileBrief(profile: CandidateProfile) -> str:
    prefs = profile.preferences
    lines = [
        f"Título: {profile.headline}" if profile.headline else "",
        f"Cidade: {profile.location}" if profile.location else "",
        f"Resumo: {profile.summary[:600]}" if profile.summary else "",
        f"Competências: {', '.join(profile.skills[:30])}" if profile.skills else "",
    ]
    for experience in profile.experiences[:4]:
        period = f"{experience.startDate} – {experience.endDate or 'atual'}"
        lines.append(f"Experiência: {experience.title} na {experience.company} ({period}). {experience.description[:200]}")
    for education in profile.education[:2]:
        lines.append(f"Formação: {education.degree} {education.field} – {education.school}".strip())
    if profile.certifications:
        lines.append(f"Certificações: {', '.join(c.name for c in profile.certifications[:8])}")
    if profile.languages:
        lines.append(f"Idiomas: {', '.join(f'{l.name} ({l.level})' for l in profile.languages)}")
    lines += [
        f"Cargos que procura: {', '.join(prefs.desiredRoles)}" if prefs.desiredRoles else "",
        f"Senioridade desejada: {', '.join(s.value for s in prefs.seniorities)}" if prefs.seniorities else "",
        f"Modalidade: {', '.join(m.value for m in prefs.locationModes)}" if prefs.locationModes else "",
        f"Região: {prefs.region}" if prefs.region else "",
        f"Salário mínimo: R$ {prefs.minSalary:.0f}" if prefs.minSalary else "",
        f"Não aceita: {', '.join(prefs.dealBreakers)}" if prefs.dealBreakers else "",
    ]
    return "\n".join(line for line in lines if line)


def jobBrief(job: Job) -> str:
    lines = [
        f"Cargo: {job.title}",
        f"Empresa: {job.company}",
        f"Local: {job.location or 'não informado'}{' (remoto)' if job.isRemote else ''}",
        f"Contrato: {', '.join(t.value for t in job.jobTypes)}" if job.jobTypes else "",
        f"Senioridade: {job.seniority.value}" if job.seniority.value != "unknown" else "",
        f"Salário: {job.salaryText}" if job.salaryText else "",
        "Descrição: (vazia)" if isThin(job) else f"Descrição: {plainText(job.description)[:MAX_DESCRIPTION_CHARS]}",
    ]
    return "\n".join(line for line in lines if line)


async def assessWithAi(job: Job, profile: CandidateProfile) -> AiAssessment:
    prompt = f"CANDIDATO\n{profileBrief(profile)}\n\nVAGA\n{jobBrief(job)}"
    assessment = await generateStructured(prompt, AiAssessment, system=SYSTEM_PROMPT, timeout=180.0)
    # The model hallucinated deal-breakers in testing; an exact text match is reliable.
    assessment.dealBreakersFound = dealBreakerHits(job, profile)
    assessment.matches = assessment.matches[:4]
    assessment.gaps = assessment.gaps[:4]
    if assessment.dealBreakersFound:
        assessment.score = min(assessment.score, 30)
    assessment.verdict = (
        "strong" if assessment.score >= 85 else "good" if assessment.score >= 65 else "weak" if assessment.score >= 40 else "no"
    )
    return assessment


def saveScore(score: JobScore) -> None:
    with transaction() as conn:
        conn.execute(
            "INSERT INTO jobScores (jobId, profileHash, quickScore, finalScore, hasAi, data) VALUES (?, ?, ?, ?, ?, ?) "
            "ON CONFLICT (jobId) DO UPDATE SET profileHash = excluded.profileHash, quickScore = excluded.quickScore, "
            "finalScore = excluded.finalScore, hasAi = excluded.hasAi, data = excluded.data",
            (score.jobId, score.profileHash, score.quickScore, score.finalScore, int(score.ai is not None), score.model_dump_json()),
        )


def ensureQuickScores(profile: CandidateProfile) -> str:
    """Cheap pass over every stored job; stale scores (profile changed) are recomputed."""
    currentHash = profileHash(profile)
    fresh = {row["jobId"] for row in query("SELECT jobId FROM jobScores WHERE profileHash = ?", (currentHash,))}
    for job in storage.loadJobs():
        if job.id in fresh:
            continue
        points, reasons = quickScore(job, profile)
        saveScore(JobScore(jobId=job.id, profileHash=currentHash, quickScore=points, quickReasons=reasons))
    return currentHash


def cutoffIso(maxAgeDays: int) -> str:
    return storage.isoDate(utcNow() - timedelta(days=maxAgeDays)) if maxAgeDays > 0 else ""


def ranked(limit: int, offset: int, minScore: int, maxAgeDays: int = DEFAULT_MAX_AGE_DAYS) -> RankedJobsResponse:
    profile = storage.loadProfile()
    if not profileReady(profile):
        return RankedJobsResponse(total=0, scoredByAi=0, profileReady=False, items=[])
    currentHash = ensureQuickScores(profile)
    rows = query(
        "SELECT s.data AS scoreData, j.data AS jobData FROM jobScores s JOIN jobs j ON j.id = s.jobId "
        "WHERE s.profileHash = ? AND s.finalScore >= ? AND j.sortDate >= ? "
        "ORDER BY s.finalScore DESC, s.hasAi DESC, j.sortDate DESC LIMIT ? OFFSET ?",
        (currentHash, minScore, cutoffIso(maxAgeDays), limit, offset),
    )
    totals = query(
        "SELECT COUNT(*) AS total, COALESCE(SUM(s.hasAi), 0) AS ai FROM jobScores s JOIN jobs j ON j.id = s.jobId "
        "WHERE s.profileHash = ? AND s.finalScore >= ? AND j.sortDate >= ?",
        (currentHash, minScore, cutoffIso(maxAgeDays)),
    )[0]
    items = []
    for row in rows:
        score = JobScore.model_validate_json(row["scoreData"])
        items.append(RankedJob(job=Job.model_validate_json(row["jobData"]), score=score, finalScore=score.finalScore))
    return RankedJobsResponse(total=totals["total"], scoredByAi=totals["ai"], profileReady=True, items=items)


def pendingForAi(currentHash: str, limit: int, maxAgeDays: int) -> list[tuple[Job, JobScore]]:
    rows = query(
        "SELECT s.data AS scoreData, j.data AS jobData FROM jobScores s JOIN jobs j ON j.id = s.jobId "
        "WHERE s.profileHash = ? AND s.hasAi = 0 AND j.sortDate >= ? ORDER BY s.quickScore DESC, j.sortDate DESC LIMIT ?",
        (currentHash, cutoffIso(maxAgeDays), limit),
    )
    return [(Job.model_validate_json(row["jobData"]), JobScore.model_validate_json(row["scoreData"])) for row in rows]


async def scoreOne(job: Job, score: JobScore, profile: CandidateProfile) -> JobScore:
    if await enrichDescription(job):
        storage.updateJob(job)
        score.quickScore, score.quickReasons = quickScore(job, profile)
        status.enriched += 1
    score.descriptionMissing = isThin(job)
    score.ai = await assessWithAi(job, profile)
    score.aiError = None
    score.scoredAt = utcNow()
    saveScore(score)
    return score


async def rescoreJob(jobId: str) -> RankedJob | None:
    profile = storage.loadProfile()
    currentHash = ensureQuickScores(profile)
    rows = query(
        "SELECT s.data AS scoreData, j.data AS jobData FROM jobScores s JOIN jobs j ON j.id = s.jobId "
        "WHERE s.jobId = ? AND s.profileHash = ?",
        (jobId, currentHash),
    )
    if not rows:
        return None
    job = Job.model_validate_json(rows[0]["jobData"])
    score = await scoreOne(job, JobScore.model_validate_json(rows[0]["scoreData"]), profile)
    return RankedJob(job=job, score=score, finalScore=score.finalScore)


async def runAiScoring(limit: int, maxAgeDays: int = DEFAULT_MAX_AGE_DAYS) -> None:
    profile = storage.loadProfile()
    currentHash = ensureQuickScores(profile)
    queue = pendingForAi(currentHash, limit, maxAgeDays)
    status.total, status.done, status.failed, status.enriched = len(queue), 0, 0, 0
    status.startedAt, status.finishedAt, status.lastError = utcNow(), None, ""
    try:
        for job, score in queue:
            status.currentTitle = job.title
            try:
                await scoreOne(job, score, profile)
            except OllamaUnavailable as error:
                status.failed += 1
                status.lastError = str(error)
                if "não respondeu" in str(error):
                    break
            status.done += 1
    finally:
        status.running = False
        status.currentTitle = ""
        status.finishedAt = utcNow()


def startAiScoring(limit: int, maxAgeDays: int) -> bool:
    global runnerTask
    if status.running:
        return False
    status.running = True
    runnerTask = asyncio.create_task(runAiScoring(limit, maxAgeDays))
    runnerTask.add_done_callback(logTaskFailure)
    return True


def logTaskFailure(task: asyncio.Task) -> None:
    if not task.cancelled() and task.exception():
        status.running = False
        status.lastError = str(task.exception())
        logger.error("ai scoring crashed", exc_info=task.exception())
