from __future__ import annotations

import io
import re

from pypdf import PdfReader
from pypdf.errors import PdfReadError

from app.models.profile import ProfileData
from app.services.ollama_client import OllamaUnavailable, generateStructured

MAX_PDF_BYTES = 15 * 1024 * 1024
# Keeps prompt + answer inside num_ctx 8192, which fits the 8 GB GPU without spilling to CPU.
MAX_PROMPT_CHARS = 14000

EMAIL_PATTERN = re.compile(r"[\w.+-]+@[\w-]+\.[\w.-]+")
PHONE_PATTERN = re.compile(r"(?:\+?55\s?)?\(?\d{2}\)?\s?9?\d{4}[-\s]?\d{4}")
LINKEDIN_PATTERN = re.compile(r"(?:https?://)?(?:[a-z]{2,3}\.)?linkedin\.com/in/[\w%-]+/?", re.IGNORECASE)

SYSTEM_PROMPT = (
    "Você extrai dados de currículos. Responda só com o JSON pedido. "
    "Copie as informações do texto sem inventar nada: campo ausente fica vazio. "
    "Mantenha o idioma original. Datas no formato que aparecem (ex.: 'mar 2021', '2019'). "
    "Em experiences, uma entrada por cargo, da mais recente para a mais antiga; "
    "endDate vazio quando o cargo é atual. skills são competências curtas (ex.: 'Python', 'Atendimento ao cliente')."
)


class PdfImportError(Exception):
    pass


def extractText(content: bytes) -> str:
    if len(content) > MAX_PDF_BYTES:
        raise PdfImportError("Arquivo grande demais (máx. 15 MB).")
    try:
        reader = PdfReader(io.BytesIO(content))
        pages = [page.extract_text() or "" for page in reader.pages]
    except (PdfReadError, ValueError) as error:
        raise PdfImportError("Não consegui ler esse PDF.") from error
    text = "\n".join(pages)
    text = re.sub(r"[ \t]+", " ", text)
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text.strip()


def contactFields(text: str) -> ProfileData:
    draft = ProfileData()
    if match := EMAIL_PATTERN.search(text):
        draft.email = match.group(0)
    if match := PHONE_PATTERN.search(text):
        draft.phone = match.group(0).strip()
    if match := LINKEDIN_PATTERN.search(text):
        url = match.group(0)
        draft.linkedinUrl = url if url.startswith("http") else f"https://{url}"
    return draft


async def parsePdf(content: bytes) -> tuple[ProfileData, str, bool, list[str]]:
    text = extractText(content)
    if len(text) < 80:
        raise PdfImportError("O PDF não tem texto selecionável (parece imagem escaneada).")

    warnings: list[str] = []
    contacts = contactFields(text)
    if len(text) > MAX_PROMPT_CHARS:
        warnings.append("Currículo longo: só o começo foi lido pela IA.")

    try:
        draft = await generateStructured(
            f"Texto do currículo:\n\n{text[:MAX_PROMPT_CHARS]}",
            ProfileData,
            system=SYSTEM_PROMPT,
        )
        usedAi = True
    except OllamaUnavailable as error:
        warnings.append(f"IA indisponível, só os contatos foram preenchidos. ({error})")
        draft = ProfileData()
        usedAi = False

    # Regex results are exact; the model sometimes reformats or drops them.
    for field in ("email", "phone", "linkedinUrl"):
        if getattr(contacts, field):
            setattr(draft, field, getattr(contacts, field))
    return draft, text, usedAi, warnings
