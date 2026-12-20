from __future__ import annotations

from app.models.dashboard import DigestSettings
from app.services.db import query, transaction

DIGEST_KEY = "digest"


def loadDigest() -> DigestSettings:
    rows = query("SELECT data FROM appSettings WHERE key = ?", (DIGEST_KEY,))
    return DigestSettings.model_validate_json(rows[0]["data"]) if rows else DigestSettings()


def saveDigest(settings: DigestSettings) -> DigestSettings:
    with transaction() as conn:
        conn.execute(
            "INSERT INTO appSettings (key, data) VALUES (?, ?) ON CONFLICT (key) DO UPDATE SET data = excluded.data",
            (DIGEST_KEY, settings.model_dump_json()),
        )
    return settings
