"""Capa de IA intercambiable: Ollama local por defecto, Groq opcional."""

import json
import threading
from typing import Protocol

import httpx
from pydantic import BaseModel, ValidationError

from app.config import get_settings


class AIError(Exception):
    """La IA respondió algo inutilizable."""


class AIUnavailable(AIError):
    """No hay proveedor de IA configurado o no responde."""


class Provider(Protocol):
    name: str

    def chat(self, system: str, prompt: str, schema: dict) -> str:
        """Devuelve el texto JSON generado por el modelo."""
        ...


class OllamaProvider:
    name = "ollama"

    def __init__(self, base_url: str, model: str, timeout: float) -> None:
        self.base_url = base_url.rstrip("/")
        self.model = model
        self.timeout = timeout

    def chat(self, system: str, prompt: str, schema: dict) -> str:
        body = {
            "model": self.model,
            "messages": [
                {"role": "system", "content": system},
                {"role": "user", "content": prompt},
            ],
            "stream": False,
            "think": False,
            "format": schema,
            "options": {"temperature": 0.2},
        }
        try:
            resp = httpx.post(f"{self.base_url}/api/chat", json=body, timeout=self.timeout)
        except httpx.HTTPError as exc:
            raise AIUnavailable(
                f"No pude conectar con Ollama en {self.base_url}. ¿Está corriendo?"
            ) from exc
        if resp.status_code == 404:
            raise AIUnavailable(
                f"Ollama no tiene el modelo {self.model}. Descárgalo con: ollama pull {self.model}"
            )
        if resp.status_code >= 400:
            raise AIUnavailable(f"Ollama respondió {resp.status_code}: {resp.text[:200]}")
        return resp.json().get("message", {}).get("content", "")


class GroqProvider:
    """API de Groq (compatible con OpenAI). Solo se usa si la persona la activa."""

    name = "groq"
    url = "https://api.groq.com/openai/v1/chat/completions"

    def __init__(self, api_key: str, model: str, timeout: float) -> None:
        self.api_key = api_key
        self.model = model
        self.timeout = timeout

    def chat(self, system: str, prompt: str, schema: dict) -> str:
        system = (
            f"{system}\n\nResponde solo con un objeto JSON válido que cumpla este esquema:\n"
            f"{json.dumps(schema, ensure_ascii=False)}"
        )
        body = {
            "model": self.model,
            "messages": [
                {"role": "system", "content": system},
                {"role": "user", "content": prompt},
            ],
            "temperature": 0.2,
            "response_format": {"type": "json_object"},
        }
        try:
            resp = httpx.post(
                self.url,
                json=body,
                headers={"Authorization": f"Bearer {self.api_key}"},
                timeout=self.timeout,
            )
        except httpx.HTTPError as exc:
            raise AIUnavailable("No pude conectar con Groq") from exc
        if resp.status_code == 429:
            raise AIUnavailable("Groq: se alcanzó el límite gratuito; intenta más tarde")
        if resp.status_code >= 400:
            raise AIUnavailable(f"Groq respondió {resp.status_code}: {resp.text[:200]}")
        return resp.json()["choices"][0]["message"]["content"]


class FakeProvider:
    """Proveedor de pruebas: devuelve respuestas predefinidas en orden."""

    name = "fake"

    def __init__(self, *responses: str | dict | BaseModel) -> None:
        self.responses = list(responses)
        self.calls: list[tuple[str, str]] = []

    def chat(self, system: str, prompt: str, schema: dict) -> str:
        self.calls.append((system, prompt))
        if not self.responses:
            raise AIError("FakeProvider sin respuestas")
        item = self.responses.pop(0)
        if isinstance(item, BaseModel):
            return item.model_dump_json()
        if isinstance(item, dict):
            return json.dumps(item, ensure_ascii=False)
        return item


def generate[T: BaseModel](provider: Provider, system: str, prompt: str, schema: type[T]) -> T:
    """Pide al modelo un JSON que cumpla `schema`; reintenta una vez si no lo cumple."""
    json_schema = schema.model_json_schema()
    text = provider.chat(system, prompt, json_schema)
    try:
        return schema.model_validate_json(_strip_fences(text))
    except ValidationError as exc:
        retry_prompt = (
            f"{prompt}\n\nTu respuesta anterior no cumplía el formato: {exc.errors()[:3]}. "
            "Responde de nuevo solo con el JSON correcto."
        )
        text = provider.chat(system, retry_prompt, json_schema)
        try:
            return schema.model_validate_json(_strip_fences(text))
        except ValidationError as exc2:
            raise AIError("La IA no devolvió un resultado con el formato esperado") from exc2


def _strip_fences(text: str) -> str:
    text = text.strip()
    if text.startswith("```"):
        text = text.split("\n", 1)[1] if "\n" in text else ""
        text = text.rsplit("```", 1)[0]
    return text.strip()


class FallbackProvider:
    """Usa la IA local y, si no está lista (sin modelo o apagada), la de la nube."""

    name = "ollama"

    def __init__(self, primary: Provider, backup: Provider) -> None:
        self.primary = primary
        self.backup = backup
        self.model = getattr(primary, "model", primary.name)

    def chat(self, system: str, prompt: str, schema: dict) -> str:
        try:
            out = self.primary.chat(system, prompt, schema)
            self.name, self.model = self.primary.name, getattr(self.primary, "model", "")
            return out
        except AIUnavailable:
            out = self.backup.chat(system, prompt, schema)
            self.name, self.model = self.backup.name, getattr(self.backup, "model", "")
            return out


def get_provider() -> Provider:
    """Dependencia de FastAPI; en pruebas se reemplaza con FakeProvider."""
    s = get_settings()
    if s.ai_provider == "ollama":
        local = OllamaProvider(s.ollama_url, s.ollama_model, s.ai_timeout)
        if s.groq_api_key:
            return FallbackProvider(local, GroqProvider(s.groq_api_key, s.groq_model, s.ai_timeout))
        return local
    if s.ai_provider == "groq":
        if not s.groq_api_key:
            raise AIUnavailable("Falta POSTULA_GROQ_API_KEY para usar Groq")
        return GroqProvider(s.groq_api_key, s.groq_model, s.ai_timeout)
    raise AIUnavailable("La IA está apagada (POSTULA_AI_PROVIDER=off)")


def provider_or_none() -> Provider | None:
    try:
        return get_provider()
    except AIUnavailable:
        return None


# --- Descarga del modelo local ---------------------------------------------------------------

_pull_state = {"pulling": False, "error": ""}
_pull_lock = threading.Lock()


def pull_state() -> dict:
    return dict(_pull_state)


def start_model_pull(post=None) -> bool:
    """Pide a Ollama que descargue el modelo en segundo plano. False si ya está descargando."""
    s = get_settings()
    with _pull_lock:
        if _pull_state["pulling"]:
            return False
        _pull_state.update(pulling=True, error="")

    post = post or httpx.post

    def run() -> None:
        try:
            resp = post(
                f"{s.ollama_url.rstrip('/')}/api/pull",
                json={"model": s.ollama_model, "stream": False},
                timeout=None,
            )
            if resp.status_code >= 400:
                _pull_state["error"] = f"Ollama respondió {resp.status_code}: {resp.text[:200]}"
        except httpx.HTTPError as exc:
            _pull_state["error"] = f"No pude conectar con Ollama: {exc}"
        finally:
            _pull_state["pulling"] = False

    threading.Thread(target=run, name="ollama-pull", daemon=True).start()
    return True
