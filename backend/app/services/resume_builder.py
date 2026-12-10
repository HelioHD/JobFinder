from __future__ import annotations

import html
import io
import re

from docx import Document
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml.ns import qn
from docx.shared import Pt, RGBColor

from app.models.profile import CandidateProfile
from app.models.resume import ReadabilityCheck, ResumeDocument, ResumeEducation, ResumeExperience
from app.services.dedup import normalizeText, stripAccents
from app.services.pdf_import import extractText

# Headings most ATS parsers recognize; fancy names ("Minha jornada") get misfiled.
HEADINGS = {
    "summary": "Resumo",
    "experiences": "Experiência profissional",
    "education": "Formação acadêmica",
    "skills": "Competências",
    "certifications": "Certificações",
    "languages": "Idiomas",
}
PLACEHOLDER = "[PREENCHER"
BULLET_PREFIX = re.compile(r"^\s*[•\-–*·]\s*")


def fileName(fullName: str, extension: str) -> str:
    base = re.sub(r"[^\w]+", "-", stripAccents(fullName.strip()), flags=re.ASCII).strip("-") or "curriculo"
    return f"curriculo-{base}.{extension}".lower()


def period(start: str, end: str) -> str:
    if not start and not end:
        return ""
    return f"{start or '?'} – {end or 'atual'}"


def splitBullets(description: str) -> list[str]:
    lines = [BULLET_PREFIX.sub("", line).strip() for line in description.splitlines()]
    lines = [line for line in lines if line]
    if len(lines) == 1 and len(lines[0]) > 160:
        lines = [part.strip() for part in re.split(r"(?<=[.;])\s+", lines[0]) if part.strip()]
    return lines


def fromProfile(profile: CandidateProfile) -> ResumeDocument:
    contacts = [value for value in (profile.location, profile.phone, profile.email, profile.linkedinUrl, profile.portfolioUrl) if value]
    return ResumeDocument(
        fullName=profile.fullName,
        headline=profile.headline,
        contacts=contacts,
        summary=profile.summary,
        skills=list(profile.skills),
        experiences=[
            ResumeExperience(
                title=item.title,
                company=item.company,
                location=item.location,
                period=period(item.startDate, item.endDate),
                bullets=splitBullets(item.description),
            )
            for item in profile.experiences
        ],
        education=[
            ResumeEducation(
                degree=" em ".join(part for part in (item.degree, item.field) if part),
                school=item.school,
                period=period(item.startDate, item.endDate) if item.startDate or item.endDate else "",
            )
            for item in profile.education
        ],
        certifications=[" – ".join(part for part in (c.name, c.issuer, c.date) if part) for c in profile.certifications],
        languages=[f"{lang.name} ({lang.level})" if lang.level else lang.name for lang in profile.languages],
    )


def experienceLine(item: ResumeExperience) -> str:
    return " | ".join(part for part in (item.company, item.location, item.period) if part)


def toPlainText(resume: ResumeDocument) -> str:
    lines = [resume.fullName, resume.headline, " | ".join(resume.contacts)]
    if resume.summary:
        lines += ["", HEADINGS["summary"].upper(), resume.summary]
    if resume.experiences:
        lines += ["", HEADINGS["experiences"].upper()]
        for item in resume.experiences:
            lines += [item.title, experienceLine(item)] + [f"• {bullet}" for bullet in item.bullets] + [""]
    if resume.education:
        lines += ["", HEADINGS["education"].upper()]
        lines += [" | ".join(part for part in (e.degree, e.school, e.period) if part) for e in resume.education]
    if resume.skills:
        lines += ["", HEADINGS["skills"].upper(), ", ".join(resume.skills)]
    if resume.certifications:
        lines += ["", HEADINGS["certifications"].upper()] + resume.certifications
    if resume.languages:
        lines += ["", HEADINGS["languages"].upper(), ", ".join(resume.languages)]
    return "\n".join(line for line in lines if line is not None).strip()


def section(title: str, body: str) -> str:
    return f"<section><h2>{html.escape(title)}</h2>{body}</section>"


def toHtml(resume: ResumeDocument) -> str:
    e = html.escape
    parts = [f"<h1>{e(resume.fullName)}</h1>"]
    if resume.headline:
        parts.append(f'<p class="headline">{e(resume.headline)}</p>')
    if resume.contacts:
        parts.append(f'<p class="contacts">{" | ".join(e(c) for c in resume.contacts)}</p>')
    if resume.summary:
        parts.append(section(HEADINGS["summary"], "".join(f"<p>{e(p)}</p>" for p in resume.summary.split("\n") if p.strip())))
    if resume.experiences:
        items = []
        for item in resume.experiences:
            bullets = "".join(f"<li>{e(b)}</li>" for b in item.bullets)
            items.append(
                f'<div class="item"><h3>{e(item.title)}</h3><p class="meta">{e(experienceLine(item))}</p>'
                f"{f'<ul>{bullets}</ul>' if bullets else ''}</div>"
            )
        parts.append(section(HEADINGS["experiences"], "".join(items)))
    if resume.education:
        rows = "".join(
            f'<div class="item"><h3>{e(item.degree or item.school)}</h3>'
            f'<p class="meta">{e(" | ".join(p for p in (item.school if item.degree else "", item.period) if p))}</p></div>'
            for item in resume.education
        )
        parts.append(section(HEADINGS["education"], rows))
    if resume.skills:
        parts.append(section(HEADINGS["skills"], f"<p>{e(', '.join(resume.skills))}</p>"))
    if resume.certifications:
        parts.append(section(HEADINGS["certifications"], "<ul>" + "".join(f"<li>{e(c)}</li>" for c in resume.certifications) + "</ul>"))
    if resume.languages:
        parts.append(section(HEADINGS["languages"], f"<p>{e(', '.join(resume.languages))}</p>"))
    return f"""<!DOCTYPE html><html lang="pt-BR"><head><meta charset="utf-8"><title>{e(resume.fullName)}</title>
<style>
@page {{ size: A4; margin: 16mm 18mm; }}
body {{ font-family: Arial, Helvetica, sans-serif; font-size: 10.5pt; line-height: 1.38; color: #111; margin: 0; }}
h1 {{ font-size: 20pt; margin: 0 0 2pt; }}
.headline {{ font-size: 11.5pt; font-weight: bold; margin: 0 0 3pt; }}
.contacts {{ margin: 0 0 6pt; color: #333; }}
h2 {{ font-size: 11pt; text-transform: uppercase; letter-spacing: .04em; border-bottom: 1px solid #111;
      padding-bottom: 2pt; margin: 12pt 0 5pt; }}
h3 {{ font-size: 10.5pt; margin: 0; }}
.item {{ margin-bottom: 7pt; break-inside: avoid; }}
.meta {{ margin: 0 0 2pt; color: #333; }}
p {{ margin: 0 0 4pt; }}
ul {{ margin: 2pt 0 0; padding-left: 14pt; }}
li {{ margin-bottom: 1.5pt; }}
</style></head><body>{''.join(parts)}</body></html>"""


async def toPdf(resume: ResumeDocument) -> bytes:
    from playwright.async_api import async_playwright

    async with async_playwright() as playwright:
        browser = await playwright.chromium.launch(headless=True)
        try:
            page = await browser.new_page()
            await page.set_content(toHtml(resume), wait_until="load")
            return await page.pdf(format="A4", print_background=False, prefer_css_page_size=True)
        finally:
            await browser.close()


def styleRun(run, *, size: float, bold: bool = False, color: RGBColor | None = None) -> None:  # noqa: ANN001
    run.font.name = "Arial"
    run._element.rPr.rFonts.set(qn("w:eastAsia"), "Arial")
    run.font.size = Pt(size)
    run.bold = bold
    if color:
        run.font.color.rgb = color


def addParagraph(doc, text: str, *, size: float = 10.5, bold: bool = False, after: float = 3, color=None, style=None):  # noqa: ANN001
    paragraph = doc.add_paragraph(style=style)
    paragraph.paragraph_format.space_after = Pt(after)
    paragraph.paragraph_format.space_before = Pt(0)
    styleRun(paragraph.add_run(text), size=size, bold=bold, color=color)
    return paragraph


def addHeading(doc, text: str) -> None:  # noqa: ANN001
    # A real Word heading style, so parsers that read document structure find the sections.
    paragraph = doc.add_heading(level=2)
    paragraph.paragraph_format.space_before = Pt(10)
    paragraph.paragraph_format.space_after = Pt(4)
    styleRun(paragraph.add_run(text.upper()), size=11, bold=True, color=RGBColor(0x11, 0x11, 0x11))


def toDocx(resume: ResumeDocument) -> bytes:
    doc = Document()
    for sectionPart in doc.sections:
        sectionPart.left_margin = sectionPart.right_margin = Pt(51)
        sectionPart.top_margin = sectionPart.bottom_margin = Pt(45)
    gray = RGBColor(0x33, 0x33, 0x33)
    title = addParagraph(doc, resume.fullName, size=20, bold=True, after=2)
    title.alignment = WD_ALIGN_PARAGRAPH.LEFT
    if resume.headline:
        addParagraph(doc, resume.headline, size=11.5, bold=True, after=2)
    if resume.contacts:
        addParagraph(doc, " | ".join(resume.contacts), color=gray, after=6)
    if resume.summary:
        addHeading(doc, HEADINGS["summary"])
        for paragraph in resume.summary.split("\n"):
            if paragraph.strip():
                addParagraph(doc, paragraph.strip())
    if resume.experiences:
        addHeading(doc, HEADINGS["experiences"])
        for item in resume.experiences:
            addParagraph(doc, item.title, bold=True, after=0)
            addParagraph(doc, experienceLine(item), color=gray, after=2)
            for bullet in item.bullets:
                addParagraph(doc, bullet, after=1, style="List Bullet")
            doc.paragraphs[-1].paragraph_format.space_after = Pt(6)
    if resume.education:
        addHeading(doc, HEADINGS["education"])
        for item in resume.education:
            addParagraph(doc, item.degree or item.school, bold=True, after=0)
            meta = " | ".join(p for p in (item.school if item.degree else "", item.period) if p)
            if meta:
                addParagraph(doc, meta, color=gray, after=4)
    if resume.skills:
        addHeading(doc, HEADINGS["skills"])
        addParagraph(doc, ", ".join(resume.skills))
    if resume.certifications:
        addHeading(doc, HEADINGS["certifications"])
        for certification in resume.certifications:
            addParagraph(doc, certification, after=1, style="List Bullet")
    if resume.languages:
        addHeading(doc, HEADINGS["languages"])
        addParagraph(doc, ", ".join(resume.languages))
    buffer = io.BytesIO()
    doc.save(buffer)
    return buffer.getvalue()


def docxText(content: bytes) -> str:
    return "\n".join(paragraph.text for paragraph in Document(io.BytesIO(content)).paragraphs)


def checkExtracted(resume: ResumeDocument, text: str, label: str) -> list[str]:
    """Reads the file back the way a parser would and confirms the content survived, in order."""
    issues = []
    plain = normalizeText(text)
    if resume.fullName and not plain.startswith(normalizeText(resume.fullName)[:20]):
        issues.append(f"{label}: o nome não é a primeira coisa lida no arquivo.")
    for contact in resume.contacts:
        if "@" in contact and contact.lower() not in text.lower():
            issues.append(f"{label}: o e-mail não foi lido no arquivo.")
    positions = []
    for key in ("summary", "experiences", "education", "skills", "certifications", "languages"):
        if not getattr(resume, key):
            continue
        position = plain.find(normalizeText(HEADINGS[key]))
        if position < 0:
            issues.append(f"{label}: o título “{HEADINGS[key]}” não foi lido.")
        else:
            positions.append(position)
    if positions != sorted(positions):
        issues.append(f"{label}: as seções saem fora de ordem na leitura.")
    for item in resume.experiences:
        if item.company and normalizeText(item.company) not in plain:
            issues.append(f"{label}: a empresa “{item.company}” não foi lida.")
    return issues


async def checkReadability(resume: ResumeDocument) -> ReadabilityCheck:
    pdfText = extractText(await toPdf(resume))
    issues = checkExtracted(resume, pdfText, "PDF") + checkExtracted(resume, docxText(toDocx(resume)), "Word")
    if PLACEHOLDER in toPlainText(resume):
        issues.append("Ainda há campos [PREENCHER] no texto: complete ou apague antes de enviar.")
    if not resume.fullName:
        issues.append("Falta o nome.")
    if not any("@" in contact for contact in resume.contacts):
        issues.append("Falta o e-mail nos contatos.")
    return ReadabilityCheck(ok=not issues, issues=issues, extractedText=pdfText)
