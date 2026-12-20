from __future__ import annotations

import sqlite3
import threading
from contextlib import contextmanager
from typing import Iterator

from app.config import getSettings

MIGRATIONS: list[str] = [
    """
    CREATE TABLE jobs (
        id TEXT PRIMARY KEY,
        source TEXT NOT NULL,
        dedupKey TEXT NOT NULL,
        sortDate TEXT NOT NULL,
        data TEXT NOT NULL
    );
    CREATE INDEX jobsDedupKey ON jobs (dedupKey);
    CREATE INDEX jobsSortDate ON jobs (sortDate DESC);

    CREATE TABLE jobAliases (
        aliasId TEXT PRIMARY KEY,
        jobId TEXT NOT NULL REFERENCES jobs (id) ON DELETE CASCADE
    );

    CREATE TABLE savedFilters (
        id TEXT PRIMARY KEY,
        createdAt TEXT NOT NULL,
        data TEXT NOT NULL
    );

    CREATE TABLE sentJobs (
        filterId TEXT NOT NULL REFERENCES savedFilters (id) ON DELETE CASCADE,
        jobId TEXT NOT NULL,
        sentAt TEXT NOT NULL DEFAULT (datetime('now')),
        PRIMARY KEY (filterId, jobId)
    );

    CREATE TABLE courses (
        id TEXT PRIMARY KEY,
        source TEXT NOT NULL,
        scrapedAt TEXT NOT NULL,
        data TEXT NOT NULL
    );
    """,
    """
    CREATE TABLE profile (
        id INTEGER PRIMARY KEY CHECK (id = 1),
        data TEXT NOT NULL
    );
    """,
    """
    CREATE TABLE jobScores (
        jobId TEXT PRIMARY KEY REFERENCES jobs (id) ON DELETE CASCADE,
        profileHash TEXT NOT NULL,
        quickScore INTEGER NOT NULL,
        finalScore INTEGER NOT NULL,
        hasAi INTEGER NOT NULL DEFAULT 0,
        data TEXT NOT NULL
    );
    CREATE INDEX jobScoresRank ON jobScores (profileHash, finalScore DESC);
    """,
    """
    CREATE TABLE insights (
        key TEXT PRIMARY KEY,
        data TEXT NOT NULL
    );
    """,
    """
    CREATE TABLE resumeReviews (
        id TEXT PRIMARY KEY,
        jobId TEXT,
        createdAt TEXT NOT NULL,
        data TEXT NOT NULL
    );
    CREATE INDEX resumeReviewsCreated ON resumeReviews (createdAt DESC);
    """,
    """
    CREATE TABLE applications (
        id TEXT PRIMARY KEY,
        jobId TEXT UNIQUE,
        status TEXT NOT NULL,
        updatedAt TEXT NOT NULL,
        data TEXT NOT NULL
    );
    CREATE INDEX applicationsUpdated ON applications (updatedAt DESC);
    """,
    """
    CREATE TABLE emailDrafts (
        id TEXT PRIMARY KEY,
        jobId TEXT,
        status TEXT NOT NULL,
        createdAt TEXT NOT NULL,
        sentAt TEXT,
        data TEXT NOT NULL
    );
    CREATE INDEX emailDraftsJob ON emailDrafts (jobId);
    CREATE INDEX emailDraftsSent ON emailDrafts (sentAt);
    """,
    """
    CREATE TABLE sourceRuns (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        source TEXT NOT NULL,
        startedAt TEXT NOT NULL,
        durationMs INTEGER NOT NULL,
        ok INTEGER NOT NULL,
        jobCount INTEGER NOT NULL,
        error TEXT
    );
    CREATE INDEX sourceRunsRecent ON sourceRuns (source, startedAt DESC);
    """,
    """
    CREATE TABLE appSettings (
        key TEXT PRIMARY KEY,
        data TEXT NOT NULL
    );
    """,
]

lock = threading.RLock()
connection: sqlite3.Connection | None = None


def openConnection() -> sqlite3.Connection:
    conn = sqlite3.connect(getSettings().databasePath, check_same_thread=False, isolation_level=None)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode = WAL")
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


def migrate(conn: sqlite3.Connection) -> int:
    currentVersion = conn.execute("PRAGMA user_version").fetchone()[0]
    for version, script in enumerate(MIGRATIONS[currentVersion:], start=currentVersion + 1):
        conn.executescript(f"BEGIN; {script} PRAGMA user_version = {version}; COMMIT;")
    return currentVersion


def getConnection() -> sqlite3.Connection:
    global connection
    with lock:
        if connection is None:
            connection = openConnection()
            previousVersion = migrate(connection)
            if previousVersion == 0:
                from app.services.legacy_import import importLegacyJson

                importLegacyJson()
        return connection


@contextmanager
def transaction() -> Iterator[sqlite3.Connection]:
    conn = getConnection()
    with lock:
        conn.execute("BEGIN IMMEDIATE")
        try:
            yield conn
        except BaseException:
            conn.execute("ROLLBACK")
            raise
        conn.execute("COMMIT")


def query(sql: str, params: tuple = ()) -> list[sqlite3.Row]:
    conn = getConnection()
    with lock:
        return conn.execute(sql, params).fetchall()
