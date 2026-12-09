from __future__ import annotations

import asyncio
import io
import logging
import re
from pathlib import Path

from pypdf import PdfReader

from app.config import getSettings
from app.models.job import utcNow
from app.models.profile import CandidateProfile
from app.models.resume import (
    AiAliases,
    AiInterviewQuestions,
    AiJobKeywords,
    AiProblemList,
    AiResumeRewrite,
    AtsResult,
    KeywordCheck,
    ManagerResult,
    ReaderResult,
    ReaderVerdict,
    ResumeDocument,
    ResumeReview,
    ReviewRequest,
    ReviewSummary,
)
from app.services import resume_builder, storage
from app.services.db import query, transaction
from app.services.dedup import normalizeText, stripAccents
from app.services.job_details import enrichDescription, isThin
from app.services.linkedin_analysis import GENERAL_TERMS, TERM_DISPLAY, SKIPPED_ALIASES, aliasFor, unsupportedTerms
from app.services.matcher import TECH_ALIASES, matchesKeyword
from app.services.ollama_client import generateStructured
from app.services.quick_score import plainText

logger = logging.getLogger("jobfinder.review")

MAX_RESUME_CHARS = 6000
MAX_JOB_CHARS = 3500
MAX_KEYWORDS = 18
PASS_SCORE = 60

BANCA_RULES = (
    "Você faz parte de uma banca cujo trabalho é tentar REPROVAR o currículo para a vaga. Seja duro e específico, "
    "como uma empresa de verdade seria. Não invente nada sobre o candidato: use só o que está no currículo. "
    "Responda em português do Brasil, frases curtas."
)

READERS = [
    ("O futuro chefe direto", "Essa pessoa resolve os problemas do meu time?"),
    ("Um colega de equipe", "Eu gostaria de trabalhar com essa pessoa?"),
    ("A recrutadora", "O currículo é claro, sem erros e fácil de defender para a gestora?"),
    ("Outro candidato à mesma vaga", "Onde eu sou mais forte que esse currículo?"),
    ("O dono da empresa", "Essa contratação vale o salário?"),
]

HEADING_GROUPS = {
    "experiência": ("experiencia", "historico profissional", "experiencias", "experience"),
    "formação": ("formacao", "educacao", "escolaridade", "education"),
    "competências": ("competencias", "habilidades", "conhecimentos", "skills", "tecnologias"),
}

runnerTask: asyncio.Task | None = None


def cvOriginalPath() -> Path:
    return getSettings().dataDir / "cv-original.pdf"


def saveReview(review: ResumeReview) -> None:
    with transaction() as conn:
        conn.execute(
            "INSERT INTO resumeReviews (id, jobId, createdAt, data) VALUES (?, ?, ?, ?) "
            "ON CONFLICT (id) DO UPDATE SET data = excluded.data",
            (review.id, review.jobId, storage.isoDate(review.createdAt), storage.toJson(review)),
        )


def getReview(reviewId: str) -> ResumeReview | None:
    rows = query("SELECT data FROM resumeReviews WHERE id = ?", (reviewId,))
    return ResumeReview.model_validate_json(rows[0]["data"]) if rows else None


def deleteReview(reviewId: str) -> bool:
    with transaction() as conn:
        return conn.execute("DELETE FROM resumeReviews WHERE id = ?", (reviewId,)).rowcount > 0


def listReviews() -> list[ReviewSummary]:
    rows = query("SELECT data FROM resumeReviews ORDER BY createdAt DESC LIMIT 100")
    summaries = []
    for row in rows:
        review = ResumeReview.model_validate_json(row["data"])
        summaries.append(
            ReviewSummary(
                id=review.id,
                jobId=review.jobId,
                jobTitle=review.jobTitle,
                company=review.company,
                step=review.step,
                atsBefore=review.ats.score if review.ats else None,
                atsAfter=review.atsAfter.score if review.atsAfter else None,
                createdAt=review.createdAt,
            )
        )
    return summaries


def currentResumeText(profile: CandidateProfile) -> tuple[str, bool]:
    """The CV as a filter would read it: the imported PDF text when there is one, else the app-built resume."""
    if profile.cvText.strip():
        return profile.cvText, True
    return resume_builder.toPlainText(resume_builder.fromProfile(profile)), False


def formatIssues(text: str, pdfBytes: bytes | None) -> list[str]:
    issues = []
    if pdfBytes:
        try:
            reader = PdfReader(io.BytesIO(pdfBytes))
            pages = len(reader.pages)
            images = sum(len(page.images) for page in reader.pages)
        except Exception:  # noqa: BLE001
            pages, images = 0, 0
        if pages > 2:
            issues.append(f"{pages} páginas: o comum é 1 a 2; o resto costuma nem ser lido.")
        if images:
            issues.append(f"{images} imagem(ns) no PDF (foto, ícones ou gráficos): o filtro ignora, e texto dentro de imagem não é lido.")
        if pages and len(text) / pages < 300:
            issues.append("Pouco texto legível por página: parece imagem ou PDF escaneado.")
    if re.search(r"[-]", text):
        issues.append("Símbolos especiais (ícones de fonte) viram caracteres estranhos na leitura.")
    plain = normalizeText(text)
    for label, variants in HEADING_GROUPS.items():
        if not any(variant in plain for variant in variants):
            issues.append(f"Sem uma seção com título padrão de {label}: o filtro pode não achar essa parte.")
    if not re.search(r"[\w.+-]+@[\w-]+\.[\w.-]+", text):
        issues.append("E-mail não encontrado no texto lido.")
    lines = [line for line in text.splitlines() if line.strip()]
    if len(lines) > 40 and sum(1 for line in lines if len(line.strip()) < 25) / len(lines) > 0.55:
        issues.append("Muitas linhas curtas e picadas: sinal de colunas ou tabela, que o filtro lê fora de ordem.")
    return issues


def vocabularyInJob(jobText: str) -> list[str]:
    terms = [TERM_DISPLAY.get(key, key) for key in TECH_ALIASES if key not in SKIPPED_ALIASES] + GENERAL_TERMS
    return [term for term in terms if matchesKeyword(jobText, aliasFor(term))]


async def jobKeywords(jobText: str) -> list[str]:
    prompt = (
        "Liste as palavras-chave que um filtro automático de currículos usaria para esta vaga: tecnologias, "
        "ferramentas, certificações, formação exigida, idiomas e termos de função. Copie cada termo como está "
        f"escrito na vaga, sem frases, no máximo 15.\n\nVAGA\n{jobText}"
    )
    result = await generateStructured(prompt, AiJobKeywords, timeout=180.0)
    plainJob = normalizeText(jobText)
    # The model sometimes "extracts" terms that are not in the posting; only keep what is really there.
    found = [term.strip() for term in result.keywords if term.strip() and normalizeText(term) in plainJob]
    merged: list[str] = []
    seen: set[str] = set()
    for term in vocabularyInJob(jobText) + found:
        key = normalizeText(term)
        if key and key not in seen and len(term) <= 40:
            seen.add(key)
            merged.append(term)
    return merged[:MAX_KEYWORDS]


async def findAliases(missing: list[str], resumeText: str) -> dict[str, str]:
    if not missing:
        return {}
    prompt = (
        "Para cada termo da lista, diga se o currículo mostra a MESMA coisa com outro nome (sinônimo, sigla, "
        "versão em outro idioma). Em foundAs, copie o trecho exato do currículo; se não houver, deixe vazio.\n\n"
        f"TERMOS: {', '.join(missing)}\n\nCURRÍCULO\n{resumeText}"
    )
    result = await generateStructured(prompt, AiAliases, timeout=180.0)
    plainResume = normalizeText(resumeText)
    aliases = {}
    for alias in result.aliases:
        snippet = alias.foundAs.strip()
        if alias.term in missing and snippet and normalizeText(snippet) in plainResume and normalizeText(snippet) != normalizeText(alias.term):
            aliases[alias.term] = snippet
    return aliases


def atsVerdict(keywords: list[str], resumeText: str, aliases: dict[str, str], issues: list[str]) -> AtsResult:
    checks = []
    for term in keywords:
        if matchesKeyword(resumeText, aliasFor(term)):
            checks.append(KeywordCheck(term=term, status="has"))
        elif term in aliases:
            checks.append(KeywordCheck(term=term, status="alias", foundAs=aliases[term]))
        else:
            checks.append(KeywordCheck(term=term, status="missing"))
    has = sum(1 for c in checks if c.status == "has")
    alias = sum(1 for c in checks if c.status == "alias")
    coverage = (has + 0.6 * alias) / len(checks) if checks else 0.0
    formatFactor = max(0.0, 1 - 0.34 * len(issues))
    score = round(85 * coverage + 15 * formatFactor)
    missing = [c.term for c in checks if c.status == "missing"]
    if score >= PASS_SCORE:
        reason = f"Tem {has} de {len(checks)} palavras-chave da vaga" + (f" e {alias} com outro nome" if alias else "") + "."
    else:
        reason = f"Faltam {len(missing)} de {len(checks)} palavras-chave, entre elas {', '.join(missing[:3])}."
    return AtsResult(
        score=score, verdict="pass" if score >= PASS_SCORE else "blocked", reason=reason, keywords=checks, formatIssues=issues
    )


async def managerView(resumeText: str, jobText: str) -> ManagerResult:
    prompt = (
        "Você é a gestora da vaga e decide quem vai para a entrevista. Você tem 30 segundos para olhar o currículo. "
        "firstNoticed: o que seus olhos pegaram primeiro. missed: o que passou batido ou faltou. "
        "verdict: call (chamaria) ou noCall (não chamaria). reason: o motivo principal.\n\n"
        f"VAGA\n{jobText}\n\nCURRÍCULO\n{resumeText}"
    )
    result = await generateStructured(prompt, ManagerResult, system=BANCA_RULES, timeout=180.0)
    result.missed = scrubPresentTerms(result.missed, resumeText)
    result.reason = scrubPresentTerms(result.reason, resumeText)
    return result


def scrubPresentTerms(text: str, resumeText: str) -> str:
    """Removes skills the CV does have from 'missing' lists the model wrote ("falta Kafka, PostgreSQL e X")."""
    vocabulary = [TERM_DISPLAY.get(key, key) for key in TECH_ALIASES if key not in SKIPPED_ALIASES] + GENERAL_TERMS
    for term in vocabulary:
        if matchesKeyword(text, aliasFor(term)) and matchesKeyword(resumeText, aliasFor(term)):
            pattern = re.escape(term)
            text = re.sub(rf",\s*{pattern}(?=[,\s.]|$)|{pattern}\s*,\s*|\s+(?:e|ou)\s+{pattern}(?=[\s.,]|$)", "", text, flags=re.IGNORECASE)
    return text


async def readerView(role: str, question: str, resumeText: str, jobText: str) -> ReaderVerdict:
    prompt = (
        f"Você é {role.lower()}. Sua pergunta: {question} Avalie sozinho. firstImpression: primeira impressão em "
        "uma frase. problems: os 3 maiores problemas do currículo para esta vaga, cada um citando o que está ou "
        "falta no currículo. score: nota de 0 a 10.\n\n"
        f"VAGA\n{jobText}\n\nCURRÍCULO\n{resumeText}"
    )
    result = await generateStructured(prompt, ReaderResult, system=BANCA_RULES, timeout=180.0)
    problems = [problem for problem in result.problems if not claimsMissingWhatExists(problem, resumeText)]
    return ReaderVerdict(role=role, firstImpression=result.firstImpression, problems=problems[:3], score=result.score)


MISSING_CLAIM = re.compile(r"^(falta|faltam|nao ha|nao menciona|nao possui|nao tem|sem |ausencia)", re.IGNORECASE)


def claimsMissingWhatExists(problem: str, resumeText: str) -> bool:
    """Drops 'missing X' complaints when every skill they name is in the CV: the small model gets this wrong."""
    if not MISSING_CLAIM.match(stripAccents(problem.strip().lower())):
        return False
    vocabulary = [TERM_DISPLAY.get(key, key) for key in TECH_ALIASES if key not in SKIPPED_ALIASES] + GENERAL_TERMS
    named = [term for term in vocabulary if matchesKeyword(problem, aliasFor(term))]
    return bool(named) and all(matchesKeyword(resumeText, aliasFor(term)) for term in named)


async def consolidate(review: ResumeReview) -> list[str]:
    found = list(review.ats.formatIssues) if review.ats else []
    if review.ats:
        missing = [c.term for c in review.ats.keywords if c.status == "missing"]
        if missing:
            found.append(f"Palavras-chave da vaga ausentes: {', '.join(missing)}")
    if review.manager:
        found.append(f"Gestora: {review.manager.missed}")
    for reader in review.readers:
        found += [f"{reader.role}: {problem}" for problem in reader.problems]
    prompt = (
        "Junte os problemas abaixo numa lista única, do mais grave para o menos grave, sem repetir (problemas "
        "iguais com palavras diferentes viram um só). Cada item numa frase curta e acionável. No máximo 10.\n\n"
        + "\n".join(f"- {item}" for item in found)
    )
    result = await generateStructured(prompt, AiProblemList, system=BANCA_RULES, timeout=180.0)
    return dedupeProblems([item.strip() for item in result.problems if item.strip()])[:8]


PROBLEM_STOPWORDS = {"falta", "experiencia", "com", "que", "sao", "nao", "para", "vaga", "menciona", "possui", "conhecimento", "em", "de", "da", "do", "ou", "e", "os", "as", "na", "no", "ha", "mencao", "pontos", "chave", "fundamentais", "exigidos", "valorizados", "importantes"}


def problemWords(problem: str) -> set[str]:
    words = re.split(r"[^\w+#]+", stripAccents(problem.lower()))
    return {word for word in words if len(word) > 2 and word not in PROBLEM_STOPWORDS}


def dedupeProblems(problems: list[str]) -> list[str]:
    # The small model keeps near-identical items ("Falta Java e Spring" twice in other words); merge by word overlap.
    kept: list[tuple[str, set[str]]] = []
    for problem in problems:
        words = problemWords(problem)
        duplicate = any(words and other and len(words & other) / min(len(words), len(other)) >= 0.5 for _, other in kept)
        if not duplicate:
            kept.append((problem, words))
    return [problem for problem, _ in kept]


def evidenceText(profile: CandidateProfile, resumeText: str) -> str:
    base = resume_builder.toPlainText(resume_builder.fromProfile(profile))
    return f"{resumeText}\n{base}"


def guardNumbers(line: str, evidence: str) -> str:
    # Numbers the candidate never wrote become placeholders instead of invented results.
    def replace(match: re.Match) -> str:
        number = match.group(0).strip()
        known = re.search(rf"(?<![\d.,]){re.escape(number)}(?![\d])", evidence)
        return match.group(0) if known else "[PREENCHER: número real]"

    return re.sub(r"\d+(?:[.,]\d+)?\s?%?", replace, line)


def cleanLine(line: str, evidence: str, vocabulary: list[str], removed: list[str]) -> str | None:
    line = re.sub(r"(?<!\[)\(?\bPREENCHER:\s*([^\]\)]*)\)?", r"[PREENCHER: \1]", line).replace("[[", "[")
    bad = unsupportedTerms(line, evidence, vocabulary)
    if bad:
        removed.extend(bad)
        return None
    if not isGrounded(line, evidence):
        removed.append(f"“{line.strip()[:70]}”")
        return None
    return guardNumbers(resume_builder.BULLET_PREFIX.sub("", line).strip(), evidence)


PLACEHOLDER_PATTERN = re.compile(r"\[PREENCHER[^\]]*\]")
RESULT_WORDS = ("numero", "resultado", "quantidade", "prazo", "tempo", "reducao", "aumento", "volume", "%")
ACTION_VERBS = {
    "desenvolvi", "implementei", "realizei", "utilizei", "criei", "atuei", "trabalhei", "participei", "construi",
    "mantive", "integrei", "colaborei", "prestei", "auxiliei", "apoiei", "responsavel", "experiencia",
    "desenvolvimento", "implementacao", "utilizando", "usando", "atraves", "sobre", "foco", "entre",
}


def keepPlaceholder(bullet: str) -> bool:
    # A bullet that is only "[PREENCHER: experiência com X]" asks the candidate to invent a skill; only results are fair.
    if PLACEHOLDER_PATTERN.sub("", bullet).strip(" .;-•"):
        return True
    return any(word in stripAccents(bullet.lower()) for word in RESULT_WORDS)


def isGrounded(line: str, evidence: str) -> bool:
    """Most content words of a generated line must already exist in the candidate's own text."""
    words = problemWords(PLACEHOLDER_PATTERN.sub("", line)) - ACTION_VERBS
    if not words:
        return True
    evidenceWords = problemWords(evidence)
    return len(words & evidenceWords) / len(words) >= 0.5


def restoreLostFacts(original: list[str], rewritten: list[str], vocabulary: list[str]) -> list[str]:
    """The rewrite may only improve: an original bullet whose skills or words vanished comes back as it was."""
    joined = " ".join(rewritten)
    result = list(rewritten)
    fragments = [part.strip(" .") for bullet in original for part in re.split(r";|\.\s", bullet) if part.strip(" .")]
    for fragment in fragments:
        terms = [term for term in vocabulary if matchesKeyword(fragment, aliasFor(term))]
        words = problemWords(fragment) - ACTION_VERBS
        lostTerm = any(not matchesKeyword(joined, aliasFor(term)) for term in terms)
        lostWords = not terms and bool(words) and len(words & problemWords(joined)) / len(words) < 0.4
        if lostTerm or lostWords:
            result.append(fragment[:1].upper() + fragment[1:])
            joined += " " + fragment
    return result


async def rewrite(review: ResumeReview, profile: CandidateProfile, keywords: list[str]) -> tuple[ResumeDocument, list[str]]:
    base = resume_builder.fromProfile(profile)
    present = [c.term for c in review.ats.keywords if c.status != "missing"] if review.ats else []
    absent = [c.term for c in review.ats.keywords if c.status == "missing"] if review.ats else []
    experiences = "\n".join(
        f"[{index}] {item.title} | {item.company} | {item.period}\n" + "\n".join(f"  - {b}" for b in item.bullets)
        for index, item in enumerate(base.experiences)
    )
    prompt = (
        "Reescreva o currículo para esta vaga. REGRAS: só fatos que estão no currículo. Competência que o candidato "
        "não tem NÃO se corrige reescrevendo: nunca cite os termos da lista O CANDIDATO NÃO TEM. Melhore clareza, "
        "use verbos de ação no passado e destaque as palavras-chave que ele já tem. Mantenha todos os fatos de cada "
        "experiência. Onde faltar um número ou resultado de algo que ele fez, escreva no fim do tópico "
        "[PREENCHER: número ou resultado] em vez de inventar.\n"
        "headline: cargo-alvo + 3 a 5 competências reais. summary: 3 a 4 frases. experienceBullets: uma lista de "
        f"tópicos para cada experiência, na mesma ordem ({len(base.experiences)} listas), 2 a 5 tópicos cada. "
        "skills: competências reais do currículo, as mais pedidas pela vaga primeiro.\n\n"
        f"PROBLEMAS\n" + "\n".join(f"- {p}" for p in review.problems) + "\n\n"
        f"PALAVRAS-CHAVE DA VAGA QUE O CURRÍCULO JÁ TEM: {', '.join(present) or '(nenhuma)'}\n"
        f"O CANDIDATO NÃO TEM (não cite): {', '.join(absent) or '(nada)'}\n\n"
        f"VAGA\n{review.jobText[:2000]}\n\n"
        f"CURRÍCULO\nTítulo: {base.headline}\nResumo: {base.summary}\nCompetências: {', '.join(base.skills)}\n"
        f"Experiências:\n{experiences}\n"
        f"Formação: {'; '.join(f'{e.degree} {e.school}' for e in base.education)}\n"
        f"Texto original do currículo:\n{review.resumeText[:2500]}"
    )
    result = await generateStructured(prompt, AiResumeRewrite, system=BANCA_RULES, timeout=400.0)
    evidence = evidenceText(profile, review.resumeText)
    vocabulary = [TERM_DISPLAY.get(key, key) for key in TECH_ALIASES if key not in SKIPPED_ALIASES] + GENERAL_TERMS
    removed: list[str] = []
    document = base.model_copy(deep=True)

    headlineParts = [part.strip() for part in result.headline.split("|") if part.strip() and not unsupportedTerms(part, evidence, vocabulary)]
    rawSentences = [s for s in re.split(r"(?<=[.!?])\s+", result.summary.strip()) if s]
    sentences = [s for s in (cleanLine(s, evidence, vocabulary, removed) for s in rawSentences) if s]
    # Losing most of the summary to the filter leaves a stub; the original reads better than that.
    document.summary = " ".join(sentences) if sentences and len(sentences) * 2 >= len(rawSentences) else base.summary
    for index, item in enumerate(document.experiences):
        if index < len(result.experienceBullets):
            bullets = [cleanLine(b, evidence, vocabulary, removed) for b in result.experienceBullets[index]]
            bullets = [b.rstrip(";.").strip() for b in bullets if b and keepPlaceholder(b)]
            item.bullets = restoreLostFacts(base.experiences[index].bullets, bullets, vocabulary)[:7]
    keywordKeys = {normalizeText(k) for k in keywords}
    skills = [s.strip() for s in result.skills if s.strip() and matchesKeyword(evidence, s.strip())]
    for skill in base.skills:
        if normalizeText(skill) not in {normalizeText(s) for s in skills}:
            skills.append(skill)
    # Keywords the original already matched must survive the rewrite, or the score goes down instead of up.
    beforeHits = [c.term for c in review.ats.keywords if c.status == "has"] if review.ats else []
    for term in beforeHits:
        if not any(matchesKeyword(s, aliasFor(term)) for s in skills) and matchesKeyword(evidence, aliasFor(term)):
            skills.append(term)
    document.skills = sorted(skills, key=lambda s: normalizeText(s) not in keywordKeys)[:25]
    if len(headlineParts) < 3:
        role = headlineParts[0] if headlineParts else (base.headline.split("|")[0].strip() or review.jobTitle)
        headlineParts = [role] + [s for s in document.skills if normalizeText(s) not in normalizeText(role)][:4]
    uniqueParts: list[str] = []
    for part in headlineParts:
        if not any(normalizeText(part) in normalizeText(previous) for previous in uniqueParts):
            uniqueParts.append(part)
    document.headline = " | ".join(uniqueParts)[:200] or base.headline
    return document, sorted(set(removed))


async def interviewQuestions(resumeText: str, jobText: str) -> AiInterviewQuestions:
    prompt = (
        "Liste as 5 perguntas que um entrevistador faria ao ler este currículo para esta vaga, cada uma com uma dica "
        "curta (tip) de como o candidato responderia usando o que está no currículo. Onde o currículo tiver "
        "[PREENCHER], a dica deve lembrar de ter esse dado em mãos.\n\n"
        f"VAGA\n{jobText}\n\nCURRÍCULO\n{resumeText}"
    )
    result = await generateStructured(prompt, AiInterviewQuestions, system=BANCA_RULES, timeout=180.0)
    result.questions = result.questions[:5]
    return result


def advance(review: ResumeReview, step: str, progress: int) -> None:
    review.step = step  # type: ignore[assignment]
    review.progress = progress
    saveReview(review)


async def runReview(reviewId: str) -> None:
    review = getReview(reviewId)
    if not review:
        return
    profile = storage.loadProfile()
    try:
        resumeText = review.resumeText[:MAX_RESUME_CHARS]
        jobText = review.jobText[:MAX_JOB_CHARS]
        pdfBytes = cvOriginalPath().read_bytes() if profile.cvText.strip() and cvOriginalPath().exists() else None

        advance(review, "keywords", 5)
        keywords = await jobKeywords(jobText)
        missing = [term for term in keywords if not matchesKeyword(resumeText, aliasFor(term))]
        aliases = await findAliases(missing, resumeText)
        review.ats = atsVerdict(keywords, resumeText, aliases, formatIssues(resumeText, pdfBytes))

        advance(review, "manager", 18)
        review.manager = await managerView(resumeText, jobText)

        advance(review, "readers", 26)
        for index, (role, question) in enumerate(READERS):
            review.readers.append(await readerView(role, question, resumeText, jobText))
            advance(review, "readers", 26 + 8 * (index + 1))

        advance(review, "problems", 68)
        review.problems = [p for p in await consolidate(review) if not claimsMissingWhatExists(p, resumeText)]

        advance(review, "rewrite", 74)
        review.rewritten, review.removedClaims = await rewrite(review, profile, keywords)

        advance(review, "recheck", 86)
        newText = resume_builder.toPlainText(review.rewritten)
        newMissing = [term for term in keywords if not matchesKeyword(newText, aliasFor(term))]
        # An alias whose original snippet survived the rewrite still counts; only the rest is asked again.
        newAliases = {t: snippet for t, snippet in aliases.items() if t in newMissing and normalizeText(snippet) in normalizeText(newText)}
        newAliases |= await findAliases([t for t in newMissing if t not in newAliases], newText)
        review.atsAfter = atsVerdict(keywords, newText, newAliases, formatIssues(newText, None))
        review.managerAfter = await managerView(newText, jobText)

        advance(review, "questions", 94)
        review.questions = (await interviewQuestions(newText, jobText)).questions

        review.finishedAt = utcNow()
        advance(review, "done", 100)
    except Exception as error:  # noqa: BLE001
        logger.exception("review %s failed", reviewId)
        review.error = str(error)
        review.finishedAt = utcNow()
        advance(review, "failed", review.progress)


def isRunning() -> bool:
    return runnerTask is not None and not runnerTask.done()


async def createReview(request: ReviewRequest) -> ResumeReview:
    profile = storage.loadProfile()
    resumeText, _ = currentResumeText(profile)
    review = ResumeReview(jobId=request.jobId, jobTitle=request.jobTitle, company=request.company, jobText=request.jobText, resumeText=resumeText)
    if request.jobId:
        job = storage.getJob(request.jobId)
        if not job:
            raise ValueError("Vaga não encontrada.")
        if await enrichDescription(job):
            storage.updateJob(job)
        if isThin(job) and not request.jobText.strip():
            raise ValueError("Essa vaga não tem descrição. Abra o anúncio e cole o texto em “Colar vaga”.")
        review.jobTitle = job.title
        review.company = job.company or ""
        review.jobText = request.jobText.strip() or f"{job.title}\n{job.company or ''}\n{plainText(job.description)}"
    if len(review.jobText.strip()) < 150:
        raise ValueError("O texto da vaga está curto demais; cole o anúncio completo.")
    saveReview(review)
    return review


def startReview(reviewId: str) -> bool:
    global runnerTask
    if isRunning():
        return False
    runnerTask = asyncio.create_task(runReview(reviewId))
    return True


def failInterrupted() -> None:
    """Reviews left mid-way by a restart can't resume; mark them so the UI doesn't poll forever."""
    for row in query("SELECT data FROM resumeReviews"):
        review = ResumeReview.model_validate_json(row["data"])
        if review.step not in ("done", "failed"):
            review.step = "failed"
            review.error = "Interrompida (o servidor foi reiniciado)."
            saveReview(review)


BANCA_PROMPT = """Você vai montar uma BANCA DE SETE AVALIADORES cujo trabalho é tentar REPROVAR o meu currículo para a vaga abaixo. Seja duro e específico, como uma empresa de verdade seria. Não invente nada sobre mim: use só o que está no currículo.

Antes de começar, se faltar o currículo ou a vaga, peça o que falta e pare.

AVALIADOR 1: O FILTRO AUTOMÁTICO
Faça o papel do sistema que filtra currículos antes de qualquer humano ler.
- Compare o currículo com os requisitos e as palavras-chave da vaga.
- Aponte o que um sistema desses não conseguiria ler (tabelas, colunas, imagens, títulos fora do padrão).
- Monte uma tabela com as palavras-chave da vaga: TEM no currículo / NÃO TEM / TEM COM OUTRO NOME.
- Dê uma nota de compatibilidade de 0 a 100.
- Veredito: PASSA ou BARRADO, e o motivo em uma frase.

AVALIADOR 2: A GESTORA DA VAGA
Faça o papel de quem decide quem vai para a entrevista.
- Você tem 30 segundos para olhar o currículo. Diga o que os seus olhos pegaram primeiro e o que passou batido.
- Veredito: CHAMARIA ou NÃO CHAMARIA para entrevista, e o motivo principal.

AVALIADORES 3 A 7: CINCO LEITORES, CADA UM COM SEU OLHAR
Cada um avalia sozinho, sem ler a opinião dos outros:
3. O futuro chefe direto: essa pessoa resolve os problemas do meu time?
4. Um colega de equipe: eu gostaria de trabalhar com essa pessoa?
5. A recrutadora: o currículo é claro, sem erros e fácil de defender para a gestora?
6. Outro candidato à mesma vaga: onde eu sou mais forte que esse currículo?
7. O dono da empresa: essa contratação vale o salário?
Para cada um: primeira impressão em uma frase, os 3 maiores problemas e uma nota de 0 a 10.

DEPOIS DA BANCA
1. Junte todos os problemas apontados numa lista única, do mais grave para o menos grave, sem repetir.
2. Escreva uma VERSÃO NOVA do meu currículo corrigindo cada problema da lista. Mantenha só fatos verdadeiros do currículo original; onde faltar uma informação (um número, um resultado), escreva [PREENCHER: o que falta] em vez de inventar.
   Use verbos de ação e resultados ("reduzi o prazo de 10 para 6 dias"), coloque as palavras-chave da vaga onde elas forem verdade e mantenha o formato simples (sem tabelas, colunas ou imagens), pra o filtro automático conseguir ler.
3. Passe a versão nova de novo pelo Avaliador 1 e pela Avaliadora 2 e mostre os vereditos e a nota de compatibilidade novos (antes → depois).
4. Liste as 5 perguntas que um entrevistador faria ao ler a versão nova, com uma dica curta de como eu responderia cada uma usando o que está no currículo.

Responda em português do Brasil.

MEU CURRÍCULO:
{resume}

A VAGA:
{job}
"""


def fullPrompt(review: ResumeReview) -> str:
    return BANCA_PROMPT.format(resume=review.resumeText.strip(), job=review.jobText.strip())
