from __future__ import annotations

import re
from collections import Counter

from app.models.job import Job, utcNow
from app.models.linkedin import (
    AiLinkedInText,
    Inconsistency,
    LinkedInAnalysis,
    LinkedInSuggestions,
    MarketTerm,
    ProfileSnapshot,
)
from app.models.profile import CandidateProfile, Experience, ProfileData
from app.models.score import JobScore
from app.services import storage
from app.services.db import query
from app.services.dedup import normalizeText
from app.services.matcher import TECH_ALIASES, matchesKeyword
from app.services.ollama_client import generateStructured
from app.services.quick_score import jobText, profileReady
from app.services.scoring_service import ensureQuickScores

MAX_JOBS = 60
MIN_RELEVANT_SCORE = 40
MIN_JOB_SHARE = 0.08
MAX_TERMS = 25

TERM_DISPLAY = {
    "node": "Node.js", "javascript": "JavaScript", "typescript": "TypeScript", "react": "React", "vue": "Vue",
    "angular": "Angular", "next": "Next.js", "nuxt": "Nuxt", "svelte": "Svelte", "python": "Python",
    "django": "Django", "flask": "Flask", "fastapi": "FastAPI", "ruby": "Ruby", "rails": "Rails", "go": "Go",
    "rust": "Rust", "java": "Java", "kotlin": "Kotlin", "swift": "Swift", "csharp": "C#/.NET", "cpp": "C++",
    "php": "PHP", "laravel": "Laravel", "symfony": "Symfony", "scala": "Scala", "elixir": "Elixir",
    "sql": "SQL", "postgres": "PostgreSQL", "mysql": "MySQL", "mongodb": "MongoDB", "redis": "Redis",
    "kafka": "Kafka", "kubernetes": "Kubernetes", "docker": "Docker", "aws": "AWS", "azure": "Azure",
    "gcp": "Google Cloud", "terraform": "Terraform", "devops": "DevOps", "qa": "QA / testes",
    "ml": "Machine learning", "mobile": "Mobile",
}
# Generic roles in TECH_ALIASES match almost every job in their field and say nothing to the candidate.
SKIPPED_ALIASES = {"frontend", "backend", "fullstack", "data", "erlang", "haskell", "perl", "r"}

GENERAL_TERMS = [
    "Inglês", "Espanhol", "Excel", "Pacote Office", "Power BI", "Git", "Scrum", "Metodologias ágeis",
    "Microsserviços", "Mensageria", "RabbitMQ", "CI/CD", "Integração contínua", "Deploy contínuo", "Testes unitários", "TDD", "Linux", "APIs REST",
    "GraphQL", "NestJS", "Express", "Spring", "Clean Code", "Arquitetura de software", "Cloud",
    "Segurança da informação", "Atendimento ao cliente", "Vendas", "Negociação", "Comunicação",
    "Trabalho em equipe", "Liderança", "CRM", "Operação de caixa", "Organização", "Proatividade",
]

MONTHS = {
    "jan": 1, "fev": 2, "feb": 2, "mar": 3, "abr": 4, "apr": 4, "mai": 5, "may": 5, "jun": 6, "jul": 7,
    "ago": 8, "aug": 8, "set": 9, "sep": 9, "out": 10, "oct": 10, "nov": 11, "dez": 12, "dec": 12,
}

SUGGESTION_SYSTEM = (
    "Você é especialista em perfis do LinkedIn para o mercado brasileiro. Reescreva o perfil do candidato para "
    "ser encontrado por recrutadores das vagas que ele procura. Português do Brasil, tom profissional e direto, "
    "sem clichês ('apaixonado por', 'sempre em busca', 'soluções robustas', 'escaláveis e eficientes', 'focado em resultados') e sem adjetivos sobre o próprio trabalho, sem emoji.\n"
    "REGRA PRINCIPAL: use só fatos que estão nos dados do candidato. Não acrescente tecnologia, prática, "
    "responsabilidade, número, metodologia ou conquista que não esteja escrita lá. Texto mais curto e verdadeiro "
    "é melhor que texto longo e inventado.\n"
    "headline: até 220 caracteres, cargo-alvo + 3 a 5 competências que aparecem nos dados, separadas por ' | '.\n"
    "about: 1 a 3 parágrafos curtos em primeira pessoa, até 1200 caracteres, resumindo cargos, tempo de "
    "experiência informado nos dados (não recalcule), e as competências que aparecem nos dados.\n"
    "experiences: uma por experiência do candidato, na mesma ordem, company e title iguais aos dados. "
    "description: uma linha por fato da descrição original, começando por '• ' e verbo no passado. "
    "Se a descrição original tem dois fatos, escreva duas linhas. Se estiver vazia, escreva uma linha só "
    "com o cargo, sem inventar tarefas."
)


def termsVocabulary(profile: CandidateProfile) -> list[str]:
    terms = [TERM_DISPLAY.get(key, key) for key in TECH_ALIASES if key not in SKIPPED_ALIASES]
    terms += GENERAL_TERMS + profile.skills
    seen: set[str] = set()
    unique = []
    for term in terms:
        key = normalizeText(term)
        if key and key not in seen:
            seen.add(key)
            unique.append(term)
    return unique


def aliasFor(term: str) -> str:
    for key, display in TERM_DISPLAY.items():
        if display == term:
            return key
    return term


def profileText(data: ProfileData) -> str:
    parts = [data.headline, data.summary, " ".join(data.skills)]
    for experience in data.experiences:
        parts += [experience.title, experience.description]
    parts += [f"{c.name} {c.issuer}" for c in data.certifications]
    parts += [language.name for language in data.languages]
    return " ".join(parts)


def relevantJobs(profile: CandidateProfile) -> list[Job]:
    currentHash = ensureQuickScores(profile)
    rows = query(
        "SELECT j.data AS jobData, s.data AS scoreData FROM jobScores s JOIN jobs j ON j.id = s.jobId "
        "WHERE s.profileHash = ? AND s.finalScore >= ? ORDER BY s.finalScore DESC, j.sortDate DESC LIMIT ?",
        (currentHash, MIN_RELEVANT_SCORE, MAX_JOBS),
    )
    jobs = []
    for row in rows:
        score = JobScore.model_validate_json(row["scoreData"])
        # A job the AI judged unrelated would add noise to "what the market asks for".
        if score.ai and score.ai.verdict == "no":
            continue
        jobs.append(Job.model_validate_json(row["jobData"]))
    return jobs


def marketTerms(profile: CandidateProfile, jobs: list[Job], linkedin: ProfileData, cv: ProfileData | None) -> list[MarketTerm]:
    if not jobs:
        return []
    texts = [jobText(job) for job in jobs]
    linkedinText = profileText(linkedin)
    cvText = profileText(cv) if cv else ""
    counts: Counter[str] = Counter()
    for term in termsVocabulary(profile):
        keyword = aliasFor(term)
        counts[term] = sum(1 for text in texts if matchesKeyword(text, keyword))
    result = []
    for term, count in counts.most_common():
        share = count / len(jobs)
        if share < MIN_JOB_SHARE or len(result) >= MAX_TERMS:
            break
        keyword = aliasFor(term)
        result.append(
            MarketTerm(
                term=term,
                jobCount=count,
                share=round(share, 2),
                onLinkedIn=matchesKeyword(linkedinText, keyword),
                onCv=bool(cvText) and matchesKeyword(cvText, keyword),
            )
        )
    return result


def parseDate(value: str) -> tuple[int, int] | None:
    text = value.lower().strip()
    if not text or text in {"atual", "present", "presente", "o momento", "hoje"}:
        return None
    year = re.search(r"(19|20)\d{2}", text)
    if not year:
        return None
    month = 0
    if numeric := re.search(r"\b(\d{1,2})[/.-](19|20)\d{2}", text):
        month = int(numeric.group(1))
    else:
        for name, number in MONTHS.items():
            if re.search(rf"\b{name}", text):
                month = number
                break
    return int(year.group(0)), month


def sameDate(left: str, right: str) -> bool:
    a, b = parseDate(left), parseDate(right)
    if a is None or b is None:
        return (a is None) == (b is None)
    if a[0] != b[0]:
        return False
    return not a[1] or not b[1] or a[1] == b[1]


def companyKey(name: str) -> set[str]:
    stop = {"ltda", "sa", "s", "a", "me", "eireli", "grupo", "the", "inc", "de", "do", "da"}
    return {word for word in normalizeText(name).split() if word not in stop and len(word) > 1}


def findMatch(experience: Experience, candidates: list[Experience]) -> Experience | None:
    key = companyKey(experience.company)
    if not key:
        return None
    best, bestOverlap = None, 0.0
    for candidate in candidates:
        other = companyKey(candidate.company)
        if not other:
            continue
        overlap = len(key & other) / min(len(key), len(other))
        if overlap > bestOverlap:
            best, bestOverlap = candidate, overlap
    return best if bestOverlap >= 0.5 else None


def sameTitle(left: str, right: str) -> bool:
    a, b = normalizeText(left), normalizeText(right)
    return a == b or (bool(a) and bool(b) and (a in b or b in a))


def compareProfiles(linkedin: ProfileData, cv: ProfileData) -> list[Inconsistency]:
    issues: list[Inconsistency] = []
    matchedCv: set[int] = set()
    for experience in linkedin.experiences:
        twin = findMatch(experience, cv.experiences)
        if not twin:
            issues.append(Inconsistency(
                level="warning", area="experience",
                message=f"“{experience.title}” na {experience.company} está no LinkedIn e não no currículo.",
                linkedinValue=f"{experience.title} · {experience.company}",
            ))
            continue
        matchedCv.add(id(twin))
        if not sameTitle(experience.title, twin.title):
            issues.append(Inconsistency(
                level="warning", area="experience",
                message=f"Cargo diferente na {experience.company}.",
                linkedinValue=experience.title, cvValue=twin.title,
            ))
        if not sameDate(experience.startDate, twin.startDate) or not sameDate(experience.endDate, twin.endDate):
            issues.append(Inconsistency(
                level="warning", area="experience",
                message=f"Datas diferentes na {experience.company}.",
                linkedinValue=f"{experience.startDate or '?'} – {experience.endDate or 'atual'}",
                cvValue=f"{twin.startDate or '?'} – {twin.endDate or 'atual'}",
            ))
    for experience in cv.experiences:
        if id(experience) not in matchedCv:
            issues.append(Inconsistency(
                level="warning", area="experience",
                message=f"“{experience.title}” na {experience.company} está no currículo e não no LinkedIn.",
                cvValue=f"{experience.title} · {experience.company}",
            ))

    linkedinSchools = {normalizeText(e.school) for e in linkedin.education if e.school}
    for education in cv.education:
        if education.school and normalizeText(education.school) not in linkedinSchools:
            issues.append(Inconsistency(
                level="info", area="education",
                message=f"Formação na {education.school} está no currículo e não no LinkedIn.",
                cvValue=f"{education.degree} · {education.school}".strip(" ·"),
            ))

    linkedinText = profileText(linkedin)
    missingSkills = [skill for skill in cv.skills if not matchesKeyword(linkedinText, skill)]
    if missingSkills:
        issues.append(Inconsistency(
            level="info", area="skills",
            message=f"{len(missingSkills)} competências do currículo não aparecem no LinkedIn.",
            cvValue=", ".join(missingSkills[:12]),
        ))

    if linkedin.headline and cv.headline and not sameTitle(linkedin.headline, cv.headline):
        issues.append(Inconsistency(
            level="info", area="headline", message="O título do LinkedIn é diferente do título do currículo.",
            linkedinValue=linkedin.headline, cvValue=cv.headline,
        ))
    return issues


def analyze() -> LinkedInAnalysis:
    profile = storage.loadProfile()
    linkedinSnapshot = storage.loadInsight("linkedinSnapshot", ProfileSnapshot)
    cvSnapshot = storage.loadInsight("cvSnapshot", ProfileSnapshot)
    if not profileReady(profile):
        return LinkedInAnalysis(profileReady=False, linkedinSnapshot=linkedinSnapshot, cvSnapshot=cvSnapshot)

    warnings = []
    if linkedinSnapshot:
        linkedin = linkedinSnapshot.data
    else:
        linkedin = profile
        warnings.append("Sem importação do LinkedIn: a análise usa o perfil salvo no app como se fosse o LinkedIn.")
    cv = cvSnapshot.data if cvSnapshot else None
    if not cv:
        warnings.append("Sem currículo importado: a comparação LinkedIn x currículo fica de fora.")

    jobs = relevantJobs(profile)
    if len(jobs) < 10:
        warnings.append(f"Só {len(jobs)} vagas parecidas com o que você procura no banco; faça buscas novas pra análise ficar confiável.")

    return LinkedInAnalysis(
        profileReady=True,
        linkedinSnapshot=linkedinSnapshot,
        cvSnapshot=cvSnapshot,
        jobsAnalyzed=len(jobs),
        marketTerms=marketTerms(profile, jobs, linkedin, cv),
        inconsistencies=compareProfiles(linkedin, cv) if cv and linkedinSnapshot else [],
        warnings=warnings,
    )


def skillsMissingOnLinkedIn(profile: CandidateProfile, linkedin: ProfileData, terms: list[MarketTerm]) -> list[str]:
    listed = " ".join(linkedin.skills)
    evidence = profileText(profile)
    missing = [skill for skill in profile.skills if not matchesKeyword(listed, skill)]
    # Market terms the candidate demonstrably has (in the CV or the app profile) but doesn't list.
    for term in terms:
        keyword = aliasFor(term.term)
        if matchesKeyword(evidence, keyword) and not matchesKeyword(listed, keyword) and term.term not in missing:
            missing.append(term.term)
    return missing[:15]


def unsupportedTerms(text: str, evidence: str, vocabulary: list[str]) -> list[str]:
    return [term for term in vocabulary if matchesKeyword(text, aliasFor(term)) and not matchesKeyword(evidence, aliasFor(term))]


def stripUnsupportedClaims(text: AiLinkedInText, profile: CandidateProfile) -> list[str]:
    """Drops generated lines that name a skill the candidate's data never mentions."""
    evidence = profileText(profile) + " " + " ".join(e.company for e in profile.experiences)
    vocabulary = termsVocabulary(profile)
    removed: list[str] = []
    for rewrite in text.experiences:
        kept = []
        for line in rewrite.description.splitlines():
            bad = unsupportedTerms(line, evidence, vocabulary)
            if bad:
                removed.extend(bad)
            elif line.strip():
                kept.append(line.strip())
        rewrite.description = "\n".join(kept)
    paragraphs = []
    for paragraph in text.about.split("\n"):
        keptSentences = []
        for sentence in re.split(r"(?<=[.!?])\s+", paragraph.strip()):
            bad = unsupportedTerms(sentence, evidence, vocabulary)
            if bad:
                removed.extend(bad)
            elif sentence:
                keptSentences.append(sentence)
        if keptSentences:
            paragraphs.append(" ".join(keptSentences))
    text.about = "\n\n".join(paragraphs)
    headlineParts = [part for part in text.headline.split("|") if not unsupportedTerms(part, evidence, vocabulary)]
    text.headline = " | ".join(part.strip() for part in headlineParts)[:220]
    return sorted(set(removed))


def durationMonths(experience: Experience) -> int | None:
    # Small models get date arithmetic wrong, so durations are computed here and handed over.
    start = parseDate(experience.startDate)
    if not start:
        return None
    end = parseDate(experience.endDate)
    if end is None:
        today = utcNow()
        end = (today.year, today.month)
    months = (end[0] - start[0]) * 12 + ((end[1] or 12) - (start[1] or 1)) + 1
    return max(months, 1)


def formatDuration(months: int | None) -> str:
    if not months:
        return ""
    years, rest = divmod(months, 12)
    parts = []
    if years:
        parts.append(f"{years} ano{'s' if years > 1 else ''}")
    if rest:
        parts.append(f"{rest} {'meses' if rest > 1 else 'mês'}")
    return " e ".join(parts)


def candidateBrief(profile: CandidateProfile, linkedin: ProfileData) -> str:
    lines = [
        f"Cargos que procura: {', '.join(profile.preferences.desiredRoles) or profile.headline}",
        f"Título atual no LinkedIn: {linkedin.headline or '(vazio)'}",
        f"Sobre atual no LinkedIn: {linkedin.summary or '(vazio)'}",
        f"Competências listadas: {', '.join(linkedin.skills) or '(nenhuma)'}",
        f"Todas as competências do candidato (currículo + app): {', '.join(profile.skills)}",
    ]
    totalMonths = 0
    for experience in profile.experiences:
        period = f"{experience.startDate} – {experience.endDate or 'atual'}"
        months = durationMonths(experience)
        totalMonths += months or 0
        duration = f" | duração: {formatDuration(months)}" if months else ""
        lines.append(f"Experiência: {experience.title} | {experience.company} | {period}{duration} | {experience.description}")
    if totalMonths:
        lines.append(f"Tempo total de experiência (já calculado, use este número): {formatDuration(totalMonths)}")
    for education in profile.education:
        lines.append(f"Formação: {education.degree} {education.field} – {education.school}")
    for certification in profile.certifications:
        lines.append(f"Certificação: {certification.name} ({certification.issuer})")
    for language in profile.languages:
        lines.append(f"Idioma: {language.name} ({language.level})")
    return "\n".join(lines)


async def generateSuggestions() -> LinkedInSuggestions:
    profile = storage.loadProfile()
    linkedinSnapshot = storage.loadInsight("linkedinSnapshot", ProfileSnapshot)
    linkedin = linkedinSnapshot.data if linkedinSnapshot else profile
    analysis = analyze()
    market = ", ".join(f"{term.term} ({term.jobCount} vagas)" for term in analysis.marketTerms[:15]) or "(sem dados)"
    prompt = f"CANDIDATO\n{candidateBrief(profile, linkedin)}\n\nTERMOS MAIS PEDIDOS NAS VAGAS QUE ELE PROCURA\n{market}"
    text = await generateStructured(prompt, AiLinkedInText, system=SUGGESTION_SYSTEM, timeout=400.0)
    removed = stripUnsupportedClaims(text, profile)
    suggestions = LinkedInSuggestions(
        **text.model_dump(),
        skillsToAdd=skillsMissingOnLinkedIn(profile, linkedin, analysis.marketTerms),
        removedClaims=removed,
        basedOnLinkedIn=linkedinSnapshot is not None,
    )
    storage.saveInsight("linkedinSuggestions", suggestions)
    return suggestions
