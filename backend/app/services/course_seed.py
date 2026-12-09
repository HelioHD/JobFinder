from __future__ import annotations

import json
import logging

from app.config import BACKEND_DIR
from app.models.course import Course
from app.services import storage

logger = logging.getLogger("jobfinder.courseSeed")

CURATED_FILES = [
    BACKEND_DIR / "data" / "curated_certifications.json",
    BACKEND_DIR / "data" / "curated_postgrad.json",
]


def ensureSeedData() -> None:
    courses: list[Course] = []
    for path in CURATED_FILES:
        try:
            items = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as error:
            logger.warning("curated seed %s unreadable: %s", path.name, error)
            continue
        for item in items:
            try:
                courses.append(Course.model_validate(item))
            except Exception as error:  # noqa: BLE001
                logger.warning("invalid curated item in %s: %s", path.name, error)
    if courses:
        storage.upsertCourses(courses)
