from __future__ import annotations

import logging
import re
from datetime import datetime, timedelta, timezone

from app.config import getSettings
from app.models.application import ApplicationCreate, ApplicationUpdate
from app.models.job import Job, utcNow
from app.models.outbox import (
    AiCoverLetter,
    AttachmentOption,
    DraftUpdate,
    EmailDraft,
    EmailDraftView,
    JobWithEmail,
    LetterLanguage,
    OutboxStatus,
)
from app.models.profile import CandidateProfile
from app.services import application_service, resume_builder, resume_review, storage
from app.services.db import query, transaction
from app.services.dedup import stripAccents
from app.services.email_service import Attachment, EmailError, sendPlainEmail
from app.services.job_details import enrichDescription
from app.services.linkedin_analysis import unsupportedTerms
from app.services.ollama_client import OllamaUnavailable, generateStructured, isAvailable
from app.services.quick_score import plainText

logger = logging.getLogger("jobfinder.outbox")

EMAIL_PATTERN = re.compile(r"[a-z0-9][a-z0-9._%+-]*@[a-z0-9-]+(?:\.[a-z0-9-]+)*\.[a-z]{2,}", re.IGNORECASE)
VALID_RECIPIENT = re.compile(r"^[^@\s,;]+@[^@\s,;]+\.[a-z]{2,}$", re.IGNORECASE)
IGNORED_LOCAL_PARTS = ("noreply", "no-reply", "donotreply", "do-not-reply", "privacy", "privacidade", "dpo", "lgpd",
                       "encarregado", "unsubscribe", "abuse", "postmaster", "mailer-daemon")
IGNORED_DOMAINS = ("example.com", "exemplo.com", "email.com", "sentry.io", "wixpress.com", "linkedin.com")
APPLY_CONTEXT = ("curriculo", "curriculum", " cv", "resume", "candidat", "apply", "envie", "send", "interessad",
                 "interested", "contato", "contact")
RECRUITING_LOCAL_PARTS = ("rh", "recrut", "vaga", "job", "career", "carreira", "talent", "hr", "hiring", "selecao",
                          "people", "pessoas", "gente")
SUBJECT_PATTERN = re.compile(
    r"(?:assunto|subject(?: line)?)(?:\s+do\s+e-?mail)?\s*[:\-–]?\s*[\"“']([^\"”'\n]{3,100})[\"”']", re.IGNORECASE
)
GREETING_OR_SIGNOFF = re.compile(
    r"^(ol[aá]|oi|prezad|caro|cara|atenciosamente|abra[cç]o|obrigad|cordialmente|dear|hello|hi\b|best|regards|"
    r"sincerely|thank)",
    re.IGNORECASE,
)
ENGLISH_WORDS = {"the", "and", "you", "with", "our", "we", "will", "experience", "team", "are", "for", "your"}
PORTUGUESE_WORDS = {"de", "com", "para", "você", "nossa", "nosso", "experiência", "equipe", "vaga", "não", "uma", "conhecimento"}
DURATION_PATTERN = re.compile(r"(\d+)\s*\+?\s*(anos?|years?|mes(?:es)?|m[eê]s|months?)\b", re.IGNORECASE)
DURATION_UNITS = {
    "ano": ("anos?", "years?"),
    "year": ("anos?", "years?"),
    "mes": ("mes(?:es)?", "m[eê]s", "months?"),
    "mês": ("mes(?:es)?", "m[eê]s", "months?"),
    "month": ("mes(?:es)?", "m[eê]s", "months?"),
}
MAX_JOB_CHARS = 3000
MAX_RESUME_CHARS = 4000
JOBS_WITH_EMAIL_DAYS = 60

LETTER_RULES = {
    "pt": (
        "Você escreve e-mails curtos de candidatura em nome do candidato, em primeira pessoa e em português do Brasil. "
        "Use SOMENTE fatos que estão no currículo: não invente números, empresas, cargos, tecnologias nem anos de "
        "experiência. Nada de clichês como 'venho por meio deste' ou 'sou apaixonado'. Tom direto e profissional."
    ),
    "en": (
        "You write short job application e-mails on behalf of the candidate, in first person and in English. "
        "Use ONLY facts found in the resume: never invent numbers, companies, titles, technologies or years of "
        "experience. No clichés like 'I am passionate'. Direct, professional tone."
    ),
}
LETTER_TASK = {
    "pt": (
        "Escreva:\n- opening: 1 frase no formato 'Tenho interesse na vaga de <título exato da vaga> porque <motivo "
        "ligado à trajetória do candidato>.'\n"
        "- fit: 2 ou 3 frases ligando experiências REAIS do currículo aos requisitos da vaga. Cite uma tecnologia só "
        "se ela estiver no currículo. Tempo de experiência só se estiver escrito no currículo.\n"
        "Não escreva saudação nem despedida."
    ),
    "en": (
        "Write:\n- opening: 1 sentence shaped like 'I am interested in the <exact job title> position because <reason "
        "tied to the candidate's path>.'\n"
        "- fit: 2 or 3 sentences linking REAL experience from the resume to the job requirements. Mention a "
        "technology only if it appears in the resume. State years of experience only if the resume states them.\n"
        "Do not write a greeting or a sign-off."
    ),
}
TEMPLATES = {
    "pt": {
        "greeting": "Olá, equipe de recrutamento{company},",
        "attached": "Envio meu currículo em anexo e fico à disposição para uma conversa.",
        "noAttachment": "Fico à disposição para uma conversa.",
        "signoff": "Atenciosamente,",
        "subject": "Candidatura: {title} | {name}",
        "fallback": "Tenho interesse na vaga de {title}{company}.",
        "fallbackFit": "Minha experiência inclui {skills}.",
    },
    "en": {
        "greeting": "Hello{company} hiring team,",
        "attached": "Please find my resume attached. I would be glad to talk.",
        "noAttachment": "I would be glad to talk.",
        "signoff": "Best regards,",
        "subject": "Application: {title} | {name}",
        "fallback": "I am interested in the {title} position{company}.",
        "fallbackFit": "My experience includes {skills}.",
    },
}
ATTACHMENT_LABELS = {
    "original": "Currículo original (PDF que você importou)",
    "base": "Currículo gerado pelo app (PDF a partir do perfil)",
    "none": "Sem anexo",
}


class DraftNotFound(Exception):
    pass


class OutboxError(Exception):
    pass


def saveDraft(draft: EmailDraft) -> EmailDraft:
    draft.updatedAt = utcNow()
    with transaction() as conn:
        conn.execute(
            "INSERT INTO emailDrafts (id, jobId, status, createdAt, sentAt, data) VALUES (?, ?, ?, ?, ?, ?) "
            "ON CONFLICT (id) DO UPDATE SET status = excluded.status, sentAt = excluded.sentAt, data = excluded.data",
            (
                draft.id,
                draft.jobId,
                draft.status,
                storage.isoDate(draft.createdAt),
                storage.isoDate(draft.sentAt) if draft.sentAt else None,
                storage.toJson(draft),
            ),
        )
    return draft


def getDraft(draftId: str) -> EmailDraft:
    rows = query("SELECT data FROM emailDrafts WHERE id = ?", (draftId,))
    if not rows:
        raise DraftNotFound(draftId)
    return EmailDraft.model_validate_json(rows[0]["data"])


def draftsForJob(jobId: str) -> list[EmailDraft]:
    rows = query("SELECT data FROM emailDrafts WHERE jobId = ? ORDER BY createdAt DESC", (jobId,))
    return [EmailDraft.model_validate_json(row["data"]) for row in rows]


def listDrafts() -> list[EmailDraftView]:
    rows = query("SELECT data FROM emailDrafts ORDER BY COALESCE(sentAt, createdAt) DESC LIMIT 300")
    return [toView(EmailDraft.model_validate_json(row["data"])) for row in rows]


def deleteDraft(draftId: str) -> None:
    draft = getDraft(draftId)
    if draft.status != "pending":
        raise OutboxError("Só dá pra descartar rascunho que ainda não saiu.")
    with transaction() as conn:
        conn.execute("DELETE FROM emailDrafts WHERE id = ?", (draftId,))


def isIgnored(address: str) -> bool:
    local, _, domain = address.lower().partition("@")
    return (
        any(part in local for part in IGNORED_LOCAL_PARTS)
        or any(domain == ignored or domain.endswith("." + ignored) for ignored in IGNORED_DOMAINS)
        or re.search(r"\.(png|jpe?g|gif|svg|webp)$", domain) is not None
    )


def findEmails(job: Job) -> list[str]:
    """Addresses in the posting, the ones near 'send your CV' or with recruiting names first."""
    text = plainText(job.description) + " " + plainText(job.descriptionHtml) + " " + job.descriptionHtml
    found: dict[str, int] = {}
    for match in EMAIL_PATTERN.finditer(text):
        address = match.group(0).strip(".").lower()
        if isIgnored(address) or address in found:
            continue
        context = stripAccents(text[max(0, match.start() - 160) : match.start()].lower())
        local = address.split("@")[0]
        rank = 2 * any(word in context for word in APPLY_CONTEXT) + any(word in local for word in RECRUITING_LOCAL_PARTS)
        found[address] = rank
    return sorted(found, key=lambda address: -found[address])


def detectLanguage(text: str) -> LetterLanguage:
    words = re.findall(r"[a-zà-ú]+", text.lower())
    english = sum(word in ENGLISH_WORDS for word in words)
    portuguese = sum(word in PORTUGUESE_WORDS for word in words)
    return "en" if english > portuguese * 1.5 else "pt"


def requestedSubject(jobText: str) -> str:
    match = SUBJECT_PATTERN.search(jobText)
    return match.group(1).strip() if match else ""


def sentences(text: str) -> list[str]:
    return [part.strip() for part in re.split(r"(?<=[.!?])\s+", text.strip()) if part.strip()]


def guardDurations(sentence: str, evidence: str) -> str:
    # The generic number guard accepts any digit found in the CV ("page 3 of 3"), so durations need their unit too.
    def replace(match: re.Match) -> str:
        number, unit = match.group(1), match.group(2).lower()
        units = DURATION_UNITS[next(key for key in DURATION_UNITS if unit.startswith(key))]
        known = any(re.search(rf"(?<!\d){number}\s*\+?\s*{other}", evidence, re.IGNORECASE) for other in units)
        return match.group(0) if known else "[PREENCHER: tempo real de experiência]"

    return DURATION_PATTERN.sub(replace, sentence)


def guardSentences(text: str, evidence: str, vocabulary: list[str], language: LetterLanguage,
                   removed: list[str], groundingText: str) -> list[str]:
    kept = []
    for sentence in sentences(text):
        if GREETING_OR_SIGNOFF.match(sentence):
            continue
        bad = unsupportedTerms(sentence, evidence, vocabulary)
        if bad:
            removed.extend(bad)
            continue
        # Word overlap only works when the letter and the CV share a language.
        if language == "pt" and not resume_review.isGrounded(sentence, groundingText):
            removed.append(f"“{sentence[:70]}”")
            continue
        kept.append(resume_review.guardNumbers(guardDurations(sentence, evidence), evidence))
    return kept


def fallbackFit(profile: CandidateProfile, jobText: str, language: LetterLanguage) -> str:
    skills = [skill for skill in profile.skills if skill and skill.lower() in jobText.lower()][:5] or profile.skills[:4]
    if not skills:
        return ""
    joined = ", ".join(skills[:-1]) + (" e " if language == "pt" else " and ") + skills[-1] if len(skills) > 1 else skills[0]
    return TEMPLATES[language]["fallbackFit"].format(skills=joined)


async def writeLetter(job: Job, profile: CandidateProfile, jobText: str, language: LetterLanguage) -> tuple[str, bool, list[str]]:
    resumeText, _ = resume_review.currentResumeText(profile)
    evidence = resume_review.evidenceText(profile, resumeText)
    vocabulary = resume_review.vocabularyInJob(jobText)
    removed: list[str] = []
    opening: list[str] = []
    fit: list[str] = []
    usedAi = False
    if await isAvailable():
        prompt = f"VAGA / JOB:\n{jobText[:MAX_JOB_CHARS]}\n\nCURRÍCULO / RESUME:\n{resumeText[:MAX_RESUME_CHARS]}\n\n{LETTER_TASK[language]}"
        try:
            letter = await generateStructured(prompt, AiCoverLetter, system=LETTER_RULES[language], timeout=180)
            usedAi = True
            jobAware = evidence + "\n" + jobText
            opening = guardSentences(letter.opening, jobAware, vocabulary, language, removed, jobAware)
            fit = guardSentences(letter.fit, evidence, vocabulary, language, removed, evidence)
        except OllamaUnavailable as error:
            logger.warning("cover letter generation failed: %s", error)
    companyPart = ((" na " if language == "pt" else " at ") + job.company) if job.company else ""
    openingText = " ".join(opening) or TEMPLATES[language]["fallback"].format(title=job.title, company=companyPart)
    fitText = " ".join(fit) or fallbackFit(profile, jobText, language)
    return "\n\n".join(part for part in (openingText, fitText) if part), usedAi, removed


def signature(profile: CandidateProfile) -> str:
    contactLine = " · ".join(part for part in (profile.phone.strip(), profile.email.strip()) if part)
    lines = [profile.fullName.strip(), contactLine, profile.linkedinUrl.strip(), profile.portfolioUrl.strip()]
    return "\n".join(line for line in lines if line)


def composeBody(job: Job, profile: CandidateProfile, letter: str, language: LetterLanguage, attachment: str) -> str:
    template = TEMPLATES[language]
    company = (f" da {job.company}" if language == "pt" else f" {job.company}") if job.company else ""
    closing = template["noAttachment"] if attachment == "none" else template["attached"]
    return f"{template['greeting'].format(company=company)}\n\n{letter}\n\n{closing}\n\n{template['signoff']}\n{signature(profile)}"


def latestReviewWithResume(jobId: str | None) -> str | None:
    if not jobId:
        return None
    for summary in resume_review.listReviews():
        if summary.jobId == jobId and summary.step == "done":
            review = resume_review.getReview(summary.id)
            if review and review.rewritten:
                return review.id
    return None


def defaultAttachment(jobId: str | None) -> tuple[str, str | None]:
    reviewId = latestReviewWithResume(jobId)
    if reviewId:
        return "review", reviewId
    if resume_review.cvOriginalPath().exists():
        return "original", None
    return "base", None


async def createDraft(jobId: str) -> EmailDraft:
    job = storage.getJob(jobId)
    if not job:
        raise DraftNotFound(jobId)
    existing = draftsForJob(jobId)
    done = next((draft for draft in existing if draft.status in ("sent", "appliedElsewhere", "sending")), None)
    if done:
        when = done.sentAt or done.updatedAt
        raise OutboxError(f"Você já se candidatou a essa vaga em {when.astimezone().strftime('%d/%m/%Y')}.")
    pending = next((draft for draft in existing if draft.status == "pending"), None)
    if pending:
        return pending

    profile = storage.loadProfile()
    if not profile.fullName.strip():
        raise OutboxError("Preencha pelo menos o seu nome em Meu perfil antes.")
    if await enrichDescription(job):
        storage.updateJob(job)
    jobText = f"{job.title}\n{job.company}\n{plainText(job.description)}"
    language = detectLanguage(jobText)
    attachment, reviewId = defaultAttachment(job.id)
    letter, usedAi, removed = await writeLetter(job, profile, jobText, language)
    emails = findEmails(job)
    draft = EmailDraft(
        jobId=job.id,
        jobTitle=job.title,
        company=job.company,
        jobUrl=str(job.url),
        source=job.source.value,
        to=emails[0] if emails else "",
        foundEmails=emails,
        subject=requestedSubject(jobText)
        or TEMPLATES[language]["subject"].format(title=job.title, name=profile.fullName.strip()),
        body=composeBody(job, profile, letter, language, attachment),
        language=language,
        attachment=attachment,  # type: ignore[arg-type]
        reviewId=reviewId,
        usedAi=usedAi,
        removedClaims=sorted(set(removed)),
    )
    return saveDraft(draft)


def attachmentOptions(draft: EmailDraft) -> list[AttachmentOption]:
    options = []
    for summary in resume_review.listReviews():
        if summary.jobId == draft.jobId and summary.step == "done":
            options.append(
                AttachmentOption(
                    kind="review",
                    reviewId=summary.id,
                    label=f"Currículo da banca desta vaga ({summary.createdAt.astimezone().strftime('%d/%m %H:%M')})",
                )
            )
    if resume_review.cvOriginalPath().exists():
        options.append(AttachmentOption(kind="original", label=ATTACHMENT_LABELS["original"]))
    options.append(AttachmentOption(kind="base", label=ATTACHMENT_LABELS["base"]))
    options.append(AttachmentOption(kind="none", label=ATTACHMENT_LABELS["none"]))
    return options


def problems(draft: EmailDraft) -> list[str]:
    found = []
    if draft.status != "pending":
        return found
    if not draft.to.strip():
        found.append("Falta o destinatário. Se a vaga não aceita e-mail, use o texto no site e marque “Candidatei pelo site”.")
    elif not VALID_RECIPIENT.match(draft.to.strip()):
        found.append("O destinatário não parece um e-mail válido (um endereço só).")
    if "[PREENCHER" in draft.body or "[PREENCHER" in draft.subject:
        found.append("Ainda tem [PREENCHER] no texto: troque pelo dado real ou apague a frase.")
    if not draft.subject.strip():
        found.append("Falta o assunto.")
    if len(draft.body.strip()) < 80:
        found.append("O corpo do e-mail está curto demais.")
    return found


def toView(draft: EmailDraft) -> EmailDraftView:
    options = attachmentOptions(draft) if draft.status == "pending" else []
    return EmailDraftView(**draft.model_dump(), attachmentOptions=options, problems=problems(draft))


def updateDraft(draftId: str, change: DraftUpdate) -> EmailDraftView:
    draft = getDraft(draftId)
    if draft.status != "pending":
        raise OutboxError("Esse e-mail já saiu; não dá mais pra editar.")
    for field in ("to", "subject", "body"):
        value = getattr(change, field)
        if value is not None:
            setattr(draft, field, value.strip() if field != "body" else value)
    if change.attachment is not None:
        if change.attachment == "review" and not change.reviewId:
            raise OutboxError("Escolha qual banca usar.")
        draft.attachment = change.attachment
        draft.reviewId = change.reviewId if change.attachment == "review" else None
    draft.error = ""
    return toView(saveDraft(draft))


async def buildAttachment(draft: EmailDraft) -> Attachment | None:
    profile = storage.loadProfile()
    name = resume_builder.fileName(profile.fullName, "pdf")
    if draft.attachment == "none":
        return None
    if draft.attachment == "original":
        path = resume_review.cvOriginalPath()
        if not path.exists():
            raise OutboxError("O PDF original do currículo não está mais salvo; importe de novo ou escolha outro anexo.")
        return Attachment(name, path.read_bytes())
    if draft.attachment == "review":
        review = resume_review.getReview(draft.reviewId or "")
        if not review or not review.rewritten:
            raise OutboxError("A banca escolhida não tem currículo reescrito; escolha outro anexo.")
        if "[PREENCHER" in resume_builder.toPlainText(review.rewritten):
            raise OutboxError("O currículo da banca ainda tem [PREENCHER]; edite ele na banca ou escolha outro anexo.")
        return Attachment(name, await resume_builder.toPdf(review.rewritten))
    return Attachment(name, await resume_builder.toPdf(resume_builder.fromProfile(profile)))


def startOfToday() -> datetime:
    localMidnight = datetime.now().astimezone().replace(hour=0, minute=0, second=0, microsecond=0)
    return localMidnight.astimezone(timezone.utc)


def sentSince(moment: datetime) -> int:
    rows = query("SELECT COUNT(*) AS total FROM emailDrafts WHERE status = 'sent' AND sentAt >= ?", (storage.isoDate(moment),))
    return rows[0]["total"]


def status() -> OutboxStatus:
    settings = getSettings()
    pending = query("SELECT COUNT(*) AS total FROM emailDrafts WHERE status = 'pending'")[0]["total"]
    return OutboxStatus(
        emailConfigured=settings.emailConfigured,
        sender=settings.gmailUser,
        sentToday=sentSince(startOfToday()),
        dailyLimit=settings.dailySendLimit,
        pending=pending,
    )


def claimForSending(draftId: str) -> EmailDraft:
    """Moves the draft to 'sending' inside one transaction, so a double click can't send it twice."""
    settings = getSettings()
    with transaction() as conn:
        row = conn.execute("SELECT data FROM emailDrafts WHERE id = ?", (draftId,)).fetchone()
        if not row:
            raise DraftNotFound(draftId)
        draft = EmailDraft.model_validate_json(row["data"])
        if draft.status != "pending":
            raise OutboxError("Esse e-mail já foi enviado ou está saindo agora.")
        issues = problems(draft)
        if issues:
            raise OutboxError(issues[0])
        if draft.jobId:
            already = conn.execute(
                "SELECT COUNT(*) FROM emailDrafts WHERE jobId = ? AND id != ? AND status IN ('sent', 'sending', 'appliedElsewhere')",
                (draft.jobId, draft.id),
            ).fetchone()[0]
            if already:
                raise OutboxError("Você já se candidatou a essa vaga.")
        sentToday = conn.execute(
            "SELECT COUNT(*) FROM emailDrafts WHERE status IN ('sent', 'sending') AND COALESCE(sentAt, createdAt) >= ?",
            (storage.isoDate(startOfToday()),),
        ).fetchone()[0]
        if sentToday >= settings.dailySendLimit:
            raise OutboxError(f"Limite de {settings.dailySendLimit} envios por dia atingido. Continua amanhã.")
        draft.status = "sending"
        draft.updatedAt = utcNow()
        conn.execute("UPDATE emailDrafts SET status = ?, data = ? WHERE id = ?", (draft.status, storage.toJson(draft), draft.id))
    return draft


def trackApplication(draft: EmailDraft, note: str) -> str | None:
    if not draft.jobId:
        return None
    application, _ = application_service.create(
        ApplicationCreate(jobId=draft.jobId, jobTitle=draft.jobTitle, company=draft.company, url=draft.jobUrl, source=draft.source)
    )
    change = ApplicationUpdate(status="applied", statusNote=note)
    if draft.to:
        change.contactEmail = draft.to
    if draft.attachment == "review" and draft.reviewId:
        change.reviewId = draft.reviewId
    application_service.update(application.id, change)
    return application.id


async def send(draftId: str) -> EmailDraftView:
    draft = claimForSending(draftId)
    profile = storage.loadProfile()
    try:
        attachment = await buildAttachment(draft)
        await sendPlainEmail(
            draft.to, draft.subject, draft.body, [attachment] if attachment else [], profile.fullName.strip(), profile.email.strip()
        )
    except (EmailError, OutboxError, OSError) as error:
        draft.status = "pending"
        draft.error = str(error)
        saveDraft(draft)
        raise OutboxError(str(error)) from error
    except Exception as error:
        draft.status = "pending"
        draft.error = f"Erro inesperado: {error}"
        saveDraft(draft)
        raise
    draft.status = "sent"
    draft.sentAt = utcNow()
    draft.error = ""
    saveDraft(draft)
    try:
        draft.applicationId = trackApplication(draft, f"Enviada por e-mail para {draft.to}")
        saveDraft(draft)
    except Exception:  # noqa: BLE001
        logger.exception("sent draft %s but could not update the tracker", draft.id)
    return toView(draft)


def releaseInterrupted() -> None:
    """A restart mid-send leaves 'sending' behind; the e-mail may or may not have left, so the user must check."""
    for row in query("SELECT data FROM emailDrafts WHERE status = 'sending'"):
        draft = EmailDraft.model_validate_json(row["data"])
        draft.status = "pending"
        draft.error = "O envio foi interrompido. Confira a pasta Enviados do Gmail antes de tentar de novo."
        saveDraft(draft)


def markAppliedElsewhere(draftId: str) -> EmailDraftView:
    draft = getDraft(draftId)
    if draft.status != "pending":
        raise OutboxError("Esse rascunho já foi resolvido.")
    draft.status = "appliedElsewhere"
    draft.sentAt = utcNow()
    draft.applicationId = trackApplication(draft, "Candidatura pelo site, com o texto preparado no JobFinder")
    return toView(saveDraft(draft))


def jobsWithEmail() -> list[JobWithEmail]:
    since = storage.isoDate(utcNow() - timedelta(days=JOBS_WITH_EMAIL_DAYS))
    rows = query("SELECT data FROM jobs WHERE sortDate >= ? ORDER BY sortDate DESC", (since,))
    drafts = {row["jobId"]: (row["id"], row["status"]) for row in query("SELECT jobId, id, status FROM emailDrafts ORDER BY createdAt")}
    result = []
    for row in rows:
        job = Job.model_validate_json(row["data"])
        emails = findEmails(job)
        if not emails:
            continue
        application = application_service.findByJob(job.id)
        result.append(
            JobWithEmail(
                jobId=job.id,
                title=job.title,
                company=job.company,
                source=job.source.value,
                postedAt=job.postedAt,
                emails=emails,
                draftId=drafts[job.id][0] if job.id in drafts else None,
                draftStatus=drafts[job.id][1] if job.id in drafts else None,
                applicationStatus=application.status if application else None,
            )
        )
    return result
