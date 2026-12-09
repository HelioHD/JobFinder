"""One-off import of the pre-SQLite JSON files (snake_case keys) into the
database. Runs once, when the database is created; imported files are renamed
to `*.json.migrated` so nothing is lost."""
from __future__ import annotations

import json
import logging
import re
from pathlib import Path

from app.config import getSettings
from app.models.course import Course
from app.models.job import Job, SavedFilter
from app.services import storage

logger = logging.getLogger("jobfinder.legacyImport")


def snakeToCamel(name: str) -> str:
    return re.sub(r"_([a-z0-9])", lambda match: match.group(1).upper(), name)


def camelizeKeys(value):  # noqa: ANN001, ANN201
    if isinstance(value, dict):
        return {snakeToCamel(key): camelizeKeys(item) for key, item in value.items()}
    if isinstance(value, list):
        return [camelizeKeys(item) for item in value]
    return value


def readJson(path: Path):  # noqa: ANN201
    if not path.exists():
        return None
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as error:
        logger.warning("skipping unreadable legacy file %s: %s", path.name, error)
        return None


def validItems(model, items) -> list:  # noqa: ANN001
    parsed = []
    for item in items or []:
        try:
            parsed.append(model.model_validate(camelizeKeys(item)))
        except Exception as error:  # noqa: BLE001
            logger.warning("skipping invalid legacy %s: %s", model.__name__, error)
    return parsed


def importLegacyJson() -> None:
    dataDir = getSettings().dataDir
    files = {name: dataDir / f"{name}.json" for name in ("jobs", "filters", "sent", "courses")}
    raw = {name: readJson(path) for name, path in files.items()}
    if not any(raw.values()):
        return

    jobs = sorted(validItems(Job, raw["jobs"]), key=lambda job: job.sortDate)
    _, insertedJobs = storage.upsertJobs(jobs)

    filters = validItems(SavedFilter, raw["filters"])
    for savedFilter in filters:
        storage.addFilter(savedFilter)

    knownFilterIds = {savedFilter.id for savedFilter in filters}
    sentMap = raw["sent"] if isinstance(raw["sent"], dict) else {}
    for filterId, jobIds in sentMap.items():
        if filterId in knownFilterIds and isinstance(jobIds, list):
            storage.markSentFor(filterId, jobIds)

    insertedCourses = storage.upsertCourses(validItems(Course, raw["courses"]))

    for path in files.values():
        if path.exists():
            path.replace(path.with_suffix(".json.migrated"))
    logger.info(
        "legacy import: %d jobs (%d merged as duplicates), %d filters, %d courses",
        insertedJobs, len(jobs) - insertedJobs, len(filters), insertedCourses,
    )
