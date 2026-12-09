from __future__ import annotations

import html
import re

from app.models.job import Job, JobFilter, Seniority
from app.models.profile import CandidateProfile
from app.services.dedup import stripAccents
from app.services.matcher import matchesKeyword, matchesLocation

ROLE_STOPWORDS = {"de", "da", "do", "e", "em", "para", "pra", "com", "the", "and", "of", "jr", "pl", "sr"}
SKILL_SAMPLE = 8


def plainText(value: str) -> str:
    text = re.sub(r"<[^>]+>", " ", value or "")
    return " ".join(html.unescape(text).split())


def profileReady(profile: CandidateProfile) -> bool:
    return bool(profile.preferences.desiredRoles or profile.skills or profile.headline.strip())


def roleWords(role: str) -> list[str]:
    words = re.split(r"[^\w+#.]+", stripAccents(role.lower()))
    return [word for word in words if len(word) >= 3 and word not in ROLE_STOPWORDS]


def roleFit(title: str, roles: list[str]) -> tuple[int, str]:
    plainTitle = stripAccents(title.lower())
    best = 0
    bestRole = ""
    for role in roles:
        if matchesKeyword(title, role):
            return 40, f"Cargo bate com “{role}”"
        words = roleWords(role)
        if not words:
            continue
        hits = sum(1 for word in words if word in plainTitle)
        points = round(30 * hits / len(words))
        if points > best:
            best, bestRole = points, role
    return (best, f"Cargo parecido com “{bestRole}”") if best else (0, "")


def jobText(job: Job) -> str:
    return f"{job.title} {' '.join(job.tags)} {plainText(job.description)}"


def dealBreakerHits(job: Job, profile: CandidateProfile) -> list[str]:
    text = jobText(job)
    return [term for term in profile.preferences.dealBreakers if matchesKeyword(text, term)]


def quickScore(job: Job, profile: CandidateProfile) -> tuple[int, list[str]]:
    reasons: list[str] = []
    prefs = profile.preferences
    roles = prefs.desiredRoles or ([profile.headline] if profile.headline.strip() else [])
    everything = jobText(job)

    rolePoints, roleReason = roleFit(job.title, roles)
    score = rolePoints
    if roleReason:
        reasons.append(roleReason)

    if profile.skills:
        found = [skill for skill in profile.skills if matchesKeyword(everything, skill)]
        score += round(30 * min(len(found), SKILL_SAMPLE) / min(len(profile.skills), SKILL_SAMPLE))
        if found:
            reasons.append(f"Pede {', '.join(found[:4])}")

    if prefs.locationModes:
        if any(matchesLocation(job, JobFilter(locationMode=mode, region=prefs.region or None)) for mode in prefs.locationModes):
            score += 20
        else:
            reasons.append("Fora da modalidade ou região que você quer")
    else:
        score += 15

    if not prefs.seniorities or job.seniority == Seniority.UNKNOWN:
        score += 5
    elif job.seniority in prefs.seniorities:
        score += 10
    else:
        reasons.append("Senioridade diferente da que você busca")

    hits = dealBreakerHits(job, profile)
    if hits:
        score = min(score, 15)
        reasons.append(f"Contém o que você não aceita: {', '.join(hits)}")

    return min(score, 100), reasons
