from __future__ import annotations

import re
import unicodedata

from app.models.job import Job

UNKNOWN_COMPANIES = {"", "empresa nao informada", "confidencial", "empresa confidencial", "sigilosa"}


def stripAccents(text: str) -> str:
    decomposed = unicodedata.normalize("NFKD", text or "")
    return "".join(char for char in decomposed if not unicodedata.combining(char))


def normalizeText(text: str) -> str:
    plain = stripAccents(text).lower()
    plain = re.sub(r"\(.*?\)", " ", plain)
    plain = re.sub(r"[^a-z0-9]+", " ", plain)
    return " ".join(plain.split())


def primaryPlace(location: str) -> str:
    first = re.split(r"[,\-/|]", location or "", maxsplit=1)[0]
    return normalizeText(first)


def dedupKey(job: Job) -> str:
    company = normalizeText(job.company)
    title = normalizeText(job.title)
    if company in UNKNOWN_COMPANIES or not title:
        return ""
    place = "remote" if job.isRemote else primaryPlace(job.location)
    return f"{title}|{company}|{place}"
