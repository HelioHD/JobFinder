from __future__ import annotations

import csv
import io
import zipfile
from pathlib import PurePosixPath

from app.models.profile import Certification, Education, Experience, Language, ProfileData

MAX_ZIP_BYTES = 50 * 1024 * 1024


class LinkedInImportError(Exception):
    pass


def readCsvMembers(archive: zipfile.ZipFile) -> dict[str, list[dict[str, str]]]:
    tables: dict[str, list[dict[str, str]]] = {}
    for member in archive.infolist():
        if member.is_dir() or not member.filename.lower().endswith(".csv"):
            continue
        name = PurePosixPath(member.filename).stem.lower().replace(" ", "")
        text = archive.read(member).decode("utf-8-sig", errors="replace")
        tables[name] = parseCsv(text)
    return tables


def parseCsv(text: str) -> list[dict[str, str]]:
    # Some exports prepend a "Notes:" block before the real header row.
    lines = text.splitlines()
    start = 0
    for index, line in enumerate(lines):
        if "," in line and not line.lower().startswith("notes"):
            start = index
            break
    reader = csv.DictReader(io.StringIO("\n".join(lines[start:])))
    rows = []
    for row in reader:
        rows.append({(key or "").strip().lower(): (value or "").strip() for key, value in row.items()})
    return rows


def pick(row: dict[str, str], *keys: str) -> str:
    for key in keys:
        value = row.get(key.lower(), "")
        if value:
            return value
    return ""


def parseLinkedInZip(content: bytes) -> tuple[ProfileData, list[str]]:
    if len(content) > MAX_ZIP_BYTES:
        raise LinkedInImportError("Arquivo grande demais (máx. 50 MB).")
    try:
        archive = zipfile.ZipFile(io.BytesIO(content))
    except zipfile.BadZipFile as error:
        raise LinkedInImportError("Não é um ZIP válido.") from error

    with archive:
        tables = readCsvMembers(archive)
    if "profile" not in tables and "positions" not in tables:
        raise LinkedInImportError(
            "Não achei Profile.csv nem Positions.csv. Use o ZIP de 'Obter uma cópia dos seus dados' do LinkedIn."
        )

    warnings: list[str] = []
    draft = ProfileData()

    profileRows = tables.get("profile", [])
    if profileRows:
        row = profileRows[0]
        draft.fullName = " ".join(part for part in (pick(row, "first name"), pick(row, "last name")) if part)
        draft.headline = pick(row, "headline")
        draft.summary = pick(row, "summary")
        draft.location = pick(row, "geo location", "location")
        websites = pick(row, "websites")
        if websites:
            draft.portfolioUrl = websites.strip("[]").split(",")[0].split(":", 1)[-1].strip()
    else:
        warnings.append("Profile.csv ausente: nome, título e resumo ficaram em branco.")

    emails = tables.get("emailaddresses", [])
    primary = next((row for row in emails if pick(row, "primary").lower() == "yes"), emails[0] if emails else None)
    if primary:
        draft.email = pick(primary, "email address")

    phones = tables.get("phonenumbers", [])
    if phones:
        draft.phone = pick(phones[0], "number")

    draft.experiences = [
        Experience(
            title=pick(row, "title"),
            company=pick(row, "company name"),
            location=pick(row, "location"),
            startDate=pick(row, "started on"),
            endDate=pick(row, "finished on"),
            description=pick(row, "description"),
        )
        for row in tables.get("positions", [])
    ]
    draft.education = [
        Education(
            school=pick(row, "school name"),
            degree=pick(row, "degree name"),
            field=pick(row, "field of study"),
            startDate=pick(row, "start date"),
            endDate=pick(row, "end date"),
        )
        for row in tables.get("education", [])
    ]
    draft.skills = [pick(row, "name") for row in tables.get("skills", []) if pick(row, "name")]
    draft.languages = [
        Language(name=pick(row, "name"), level=pick(row, "proficiency"))
        for row in tables.get("languages", [])
        if pick(row, "name")
    ]
    draft.certifications = [
        Certification(name=pick(row, "name"), issuer=pick(row, "authority"), date=pick(row, "started on"))
        for row in tables.get("certifications", [])
        if pick(row, "name")
    ]

    if not draft.skills:
        warnings.append("Nenhuma competência encontrada (Skills.csv ausente ou vazio).")
    return draft, warnings
