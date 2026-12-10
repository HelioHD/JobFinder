from __future__ import annotations

import os
from functools import lru_cache
from pathlib import Path

from dotenv import load_dotenv

BACKEND_DIR = Path(__file__).resolve().parent.parent
load_dotenv(BACKEND_DIR / ".env")


class Settings:
    def __init__(self) -> None:
        self.gmailUser: str = os.getenv("GMAIL_USER", "").strip()
        self.gmailAppPassword: str = os.getenv("GMAIL_APP_PASSWORD", "").strip()
        self.defaultRecipient: str = os.getenv("DEFAULT_RECIPIENT", "").strip()
        self.dailySendLimit: int = int(os.getenv("DAILY_SEND_LIMIT", "10") or 10)

        rawOrigins = os.getenv("CORS_ORIGINS", "http://localhost:5173,http://127.0.0.1:5173")
        self.corsOrigins: list[str] = [origin.strip() for origin in rawOrigins.split(",") if origin.strip()]

        self.ollamaUrl: str = os.getenv("OLLAMA_URL", "http://127.0.0.1:11434").rstrip("/")
        self.ollamaModel: str = os.getenv("OLLAMA_MODEL", "qwen3:8b").strip()

        dataPath = Path(os.getenv("DATA_DIR", "data"))
        self.dataDir: Path = dataPath if dataPath.is_absolute() else BACKEND_DIR / dataPath
        self.dataDir.mkdir(parents=True, exist_ok=True)
        self.databasePath: Path = self.dataDir / "jobfinder.db"

    @property
    def emailConfigured(self) -> bool:
        return bool(self.gmailUser and self.gmailAppPassword)


@lru_cache(maxsize=1)
def getSettings() -> Settings:
    return Settings()
