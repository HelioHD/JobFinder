from __future__ import annotations

import asyncio
import csv
import io
from datetime import timedelta
from types import SimpleNamespace

import pytest

from app.models.application import Application, StatusChange
from app.models.dashboard import DigestSettingsUpdate
from app.models.job import Job, JobSource, utcNow
from app.services import application_service, dashboard_service, digest_service, export_service, settings_store, storage
from app.services.db import query


def makeJob(suffix: str, title: str, hoursAgo: float) -> Job:
    return Job(
        id=f"job-{suffix}",
        source=JobSource.GUPY,
        title=title,
        company="Acme",
        url=f"https://example.com/{suffix}",
        scrapedAt=utcNow() - timedelta(hours=hoursAgo),
    )


@pytest.fixture(autouse=True)
def cleanDatabase() -> None:
    for table in ("jobs", "applications", "jobScores", "emailDrafts", "sourceRuns", "appSettings"):
        query(f"DELETE FROM {table}")


def testTodayListsOnlyFreshUntrackedJobsAndActions() -> None:
    storage.upsertJobs([makeJob("new", "Analista novo", 2), makeJob("old", "Analista antigo", 72), makeJob("mine", "Já no quadro", 1)])
    application_service.save(Application(jobId="job-mine", jobTitle="Já no quadro", status="saved"))
    stale = Application(jobTitle="Dev", company="Beta", status="applied", appliedAt=utcNow() - timedelta(days=10))
    stale.history = [StatusChange(status="applied", at=utcNow() - timedelta(days=10))]
    application_service.save(stale)

    dashboard = dashboard_service.today(24)

    assert dashboard.stats.newJobs == 2
    assert [item.job.id for item in dashboard.newJobs] == ["job-new"]
    kinds = {action.kind for action in dashboard.actions}
    assert "followUp" in kinds
    assert any(step.key == "preferences" for step in dashboard.setup)


def testCsvIsExcelFriendlyAndNeutralizesFormulas() -> None:
    storage.upsertJobs([makeJob("x", "=HYPERLINK(\"http://evil\")", 1)])
    content = export_service.jobsCsv(30)

    assert content.startswith("\ufeff")
    rows = list(csv.reader(io.StringIO(content.lstrip("\ufeff")), delimiter=";"))
    assert rows[0][0] == "Título"
    assert rows[1][0].startswith("'=")
    assert rows[1][-1] == "https://example.com/x"


def testApplicationsCsvTranslatesStatus() -> None:
    application_service.save(Application(jobTitle="Dev", company="Beta", status="interview"))
    rows = list(csv.reader(io.StringIO(export_service.applicationsCsv().lstrip("\ufeff")), delimiter=";"))
    assert rows[1][:3] == ["Dev", "Beta", "Entrevista"]


def fakeConfig(configured: bool = True) -> SimpleNamespace:
    return SimpleNamespace(emailConfigured=configured, defaultRecipient="", gmailUser="sender@example.com")


def testDigestSkipsWhenNothingHappened(monkeypatch) -> None:  # noqa: ANN001
    sent = []
    monkeypatch.setattr(digest_service, "getSettings", lambda: fakeConfig())
    monkeypatch.setattr(digest_service, "sendEmail", lambda *args: sent.append(args))
    digest_service.updateSettings(DigestSettingsUpdate(enabled=True, recipient="me@example.com", searchBefore=False))

    result = asyncio.run(digest_service.runDigest())

    assert not result.sent and not sent
    assert settings_store.loadDigest().lastResult.startswith("Nada novo")


def testDigestSendsRenderedSummary(monkeypatch) -> None:  # noqa: ANN001
    sent = []

    async def fakeSend(to: str, subject: str, html: str) -> None:
        sent.append((to, subject, html))

    monkeypatch.setattr(digest_service, "getSettings", lambda: fakeConfig())
    monkeypatch.setattr(digest_service, "sendEmail", fakeSend)
    digest_service.updateSettings(DigestSettingsUpdate(recipient=" me@example.com ", searchBefore=False))
    storage.upsertJobs([makeJob("a", "Analista <script>", 1)])

    result = asyncio.run(digest_service.runDigest())

    assert result.sent and result.newJobs == 1
    to, subject, html = sent[0]
    assert to == "me@example.com"
    assert "1 vaga nova" in subject
    assert "&lt;script&gt;" in html and "<script>" not in html
    assert settings_store.loadDigest().lastSentAt is not None


def testDigestNeedsEmailConfigured(monkeypatch) -> None:  # noqa: ANN001
    monkeypatch.setattr(digest_service, "getSettings", lambda: fakeConfig(configured=False))
    assert not asyncio.run(digest_service.runDigest(force=True)).sent


def testProfileFilterUsesPreferences() -> None:
    profile = storage.loadProfile()
    assert digest_service.profileFilter(profile) is None
    profile.preferences.desiredRoles = ["analista de dados", "engenheiro de dados"]
    profile.preferences.region = "Brasília, DF"
    jobFilter = digest_service.profileFilter(profile)
    assert jobFilter.keywords == ["analista de dados", "engenheiro de dados"]
    assert jobFilter.postedWithinDays == digest_service.SEARCH_WINDOW_DAYS
