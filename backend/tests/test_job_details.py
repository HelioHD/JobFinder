from __future__ import annotations

from pathlib import Path

from selectolax.parser import HTMLParser

from app.services.job_details import indeedEmbeddedDescription, jsonLdDescription

FIXTURES = Path(__file__).parent / "fixtures"


def testIndeedMobilePageCarriesJobPosting() -> None:
    page = HTMLParser((FIXTURES / "indeed_view.html").read_text(encoding="utf-8"))
    assert len(jsonLdDescription(page)) >= 200


def testIndeedEmbeddedDescriptionUnescapes() -> None:
    html = 'x = {"sanitizedJobDescription":"\\u003cp>Vaga \\"remota\\" em Python\\u003c/p>","other":1}'
    assert indeedEmbeddedDescription(html) == '<p>Vaga "remota" em Python</p>'
    assert indeedEmbeddedDescription("<html>sem dados</html>") == ""
