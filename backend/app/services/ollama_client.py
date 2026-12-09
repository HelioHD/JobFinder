from __future__ import annotations

import json
import logging
from typing import TypeVar

import httpx
from pydantic import BaseModel, ValidationError

from app.config import getSettings

logger = logging.getLogger("jobfinder.ollama")

ModelT = TypeVar("ModelT", bound=BaseModel)


class OllamaUnavailable(Exception):
    pass


async def isAvailable() -> bool:
    settings = getSettings()
    try:
        async with httpx.AsyncClient(timeout=3.0) as client:
            response = await client.get(f"{settings.ollamaUrl}/api/tags")
            response.raise_for_status()
            names = {model["name"] for model in response.json().get("models", [])}
            return settings.ollamaModel in names
    except (httpx.HTTPError, ValueError):
        return False


def requireAllFields(schema: dict) -> dict:
    # With optional fields the model tends to return empty lists instead of extracting them.
    def walk(node: object) -> None:
        if isinstance(node, dict):
            if node.get("type") == "object" and "properties" in node:
                node["required"] = list(node["properties"])
                for prop in node["properties"].values():
                    prop.pop("default", None)
            for value in node.values():
                walk(value)
        elif isinstance(node, list):
            for value in node:
                walk(value)

    walk(schema)
    return schema


async def generateStructured(prompt: str, schema: type[ModelT], *, system: str = "", timeout: float = 300.0) -> ModelT:
    """Asks the local model for JSON constrained to the pydantic schema."""
    settings = getSettings()
    payload = {
        "model": settings.ollamaModel,
        "prompt": prompt,
        "system": system,
        "format": requireAllFields(schema.model_json_schema()),
        "stream": False,
        "think": False,
        "options": {"temperature": 0, "num_ctx": 8192},
    }
    try:
        async with httpx.AsyncClient(timeout=timeout) as client:
            response = await client.post(f"{settings.ollamaUrl}/api/generate", json=payload)
            response.raise_for_status()
    except httpx.HTTPError as error:
        raise OllamaUnavailable(f"Ollama não respondeu em {settings.ollamaUrl}: {error}") from error

    raw = response.json().get("response", "")
    try:
        return schema.model_validate(json.loads(raw))
    except (json.JSONDecodeError, ValidationError) as error:
        logger.warning("ollama returned invalid JSON: %s", raw[:500])
        raise OllamaUnavailable(f"O modelo devolveu uma resposta inválida: {error}") from error
