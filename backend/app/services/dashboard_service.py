from __future__ import annotations

from datetime import timedelta

from app.config import getSettings
from app.models.dashboard import (
    DashboardAction,
    DashboardJob,
    DashboardStats,
    DigestSettings,
    SetupStep,
    TodayDashboard,
)
from app.models.job import Job, utcNow
from app.models.score import JobScore
from app.services import application_service, outbox_service, resume_review, settings_store, storage
from app.services.db import query
from app.services.quick_score import profileReady
from app.services.scoring_service import ensureQuickScores
from app.services.source_health import healthReport

TOP_JOBS = 8
STALE_SCRAPE_DAYS = 3
SAVED_IDLE_DAYS = 3
UPCOMING_DAYS = 3


def plural(count: int, singular: str, pluralForm: str) -> str:
    return f"{count} {singular if count == 1 else pluralForm}"


def scoresFor(jobIds: list[str], currentHash: str) -> dict[str, JobScore]:
    if not jobIds:
        return {}
    marks = ",".join("?" for _ in jobIds)
    rows = query(f"SELECT data FROM jobScores WHERE profileHash = ? AND jobId IN ({marks})", (currentHash, *jobIds))
    scores = [JobScore.model_validate_json(row["data"]) for row in rows]
    return {score.jobId: score for score in scores}


def rankNewJobs(fresh: list[Job], ready: bool) -> list[DashboardJob]:
    tracked = {row["jobId"] for row in query("SELECT jobId FROM applications WHERE jobId IS NOT NULL")}
    candidates = [job for job in fresh if job.id not in tracked]
    if not ready:
        candidates.sort(key=lambda job: job.sortDate, reverse=True)
        return [DashboardJob(job=job) for job in candidates[:TOP_JOBS]]
    scores = scoresFor([job.id for job in candidates], ensureQuickScores(storage.loadProfile()))
    candidates.sort(key=lambda job: (scores[job.id].finalScore if job.id in scores else -1, job.sortDate), reverse=True)
    picked = []
    for job in candidates[:TOP_JOBS]:
        score = scores.get(job.id)
        picked.append(
            DashboardJob(
                job=job,
                score=score.finalScore if score else None,
                verdict=score.ai.verdict if score and score.ai else None,
                summary=(score.ai.summary if score and score.ai else "; ".join(score.quickReasons[:2]) if score else ""),
            )
        )
    return picked


def buildActions(sourcesWithProblems: list[str], pendingDrafts: int) -> list[DashboardAction]:
    today = utcNow().date()
    actions: list[DashboardAction] = []
    applications = application_service.listAll()
    for view in applications:
        label = f"{view.jobTitle}{f' · {view.company}' if view.company else ''}"
        if view.followUpDue:
            actions.append(DashboardAction(kind="followUp", title=label, detail=view.followUpReason, link="/applications"))
        elif (
            view.nextStepDate
            and view.status not in ("hired", "rejected", "withdrawn")
            and 0 < (view.nextStepDate - today).days <= UPCOMING_DAYS
        ):
            when = view.nextStepDate.strftime("%d/%m")
            actions.append(
                DashboardAction(kind="upcoming", title=label, detail=f"{view.nextStep or 'Próximo passo'} em {when}", link="/applications")
            )
    if pendingDrafts:
        actions.append(
            DashboardAction(
                kind="drafts",
                title=f"{plural(pendingDrafts, 'e-mail esperando', 'e-mails esperando')} aprovação",
                detail="Leia, ajuste e envie na aba Envios.",
                link="/outbox",
            )
        )
    idle = [view for view in applications if view.status == "saved" and view.daysSinceUpdate >= SAVED_IDLE_DAYS]
    if idle:
        actions.append(
            DashboardAction(
                kind="savedIdle",
                title=f"{plural(len(idle), 'vaga salva', 'vagas salvas')} sem candidatura há {SAVED_IDLE_DAYS}+ dias",
                detail="Candidate-se ou tire do quadro.",
                link="/applications",
            )
        )
    if sourcesWithProblems:
        actions.append(
            DashboardAction(
                kind="sources",
                title=f"{plural(len(sourcesWithProblems), 'fonte com problema', 'fontes com problema')}",
                detail=", ".join(sourcesWithProblems),
                link="/sources",
            )
        )
    return actions


def buildSetup(lastScrapeAt, digest: DigestSettings) -> list[SetupStep]:  # noqa: ANN001
    profile = storage.loadProfile()
    steps: list[SetupStep] = []
    if not resume_review.cvOriginalPath().exists():
        steps.append(SetupStep(
            key="resume",
            label="Importar o seu currículo (PDF)",
            detail="Sem ele a banca e a comparação LinkedIn x currículo não funcionam, e os e-mails anexam o currículo gerado.",
            link="/profile",
        ))
    if not profile.preferences.desiredRoles:
        steps.append(SetupStep(
            key="preferences",
            label="Preencher as preferências",
            detail="Cargos desejados, nível, modalidade e região: é o que a nota das vagas e a busca do resumo usam.",
            link="/profile",
        ))
    if not any(saved.alertEnabled for saved in storage.loadFilters()):
        steps.append(SetupStep(
            key="alerts",
            label="Salvar uma busca com alerta",
            detail="Assim as vagas chegam sozinhas, sem você lembrar de buscar.",
            link="/search",
        ))
    if not getSettings().emailConfigured:
        steps.append(SetupStep(
            key="email",
            label="Configurar o Gmail",
            detail="Precisa pra alertas, resumo diário e envio de candidatura.",
            link="/settings",
        ))
    elif not digest.enabled:
        steps.append(SetupStep(
            key="digest",
            label="Ligar o resumo diário por e-mail",
            detail="Este painel chega no seu e-mail toda manhã.",
            link="/settings",
        ))
    if not lastScrapeAt or utcNow() - lastScrapeAt > timedelta(days=STALE_SCRAPE_DAYS):
        steps.append(SetupStep(
            key="search",
            label="Fazer uma busca nova",
            detail=f"A última busca foi há mais de {STALE_SCRAPE_DAYS} dias." if lastScrapeAt else "Ainda não tem vaga no banco.",
            link="/search",
        ))
    return steps


def today(windowHours: int = 24) -> TodayDashboard:
    jobs = storage.loadJobs()
    since = utcNow() - timedelta(hours=windowHours)
    fresh = [job for job in jobs if job.scrapedAt >= since]
    lastScrapeAt = max((job.scrapedAt for job in jobs), default=None)
    ready = profileReady(storage.loadProfile())

    health = healthReport()
    problems = [item.name for item in health if item.status in ("failing", "empty")]
    outbox = outbox_service.status()
    applicationStats = application_service.stats()

    return TodayDashboard(
        windowHours=windowHours,
        profileReady=ready,
        lastScrapeAt=lastScrapeAt,
        stats=DashboardStats(
            newJobs=len(fresh),
            activeApplications=applicationStats.active,
            appliedThisWeek=applicationStats.appliedThisWeek,
            pendingDrafts=outbox.pending,
            sentToday=outbox.sentToday,
            sourcesWithProblems=len(problems),
        ),
        newJobs=rankNewJobs(fresh, ready),
        actions=buildActions(problems, outbox.pending),
        setup=buildSetup(lastScrapeAt, settings_store.loadDigest()),
    )
