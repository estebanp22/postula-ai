"""Tipos y utilidades comunes a todos los conectores de vacantes."""

import hashlib
import html
import re
import time
import unicodedata
from collections.abc import Iterable
from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import Protocol

import httpx

from app.config import get_settings


@dataclass
class NormalizedJob:
    source: str
    external_id: str
    title: str
    company_name: str
    url: str
    description: str = ""
    location: str = ""
    remote: bool = False
    countries: list[str] = field(default_factory=list)
    salary: str = ""
    apply_url: str = ""
    published_at: datetime | None = None
    language: str = ""

    @property
    def dedupe_hash(self) -> str:
        if not self.company_name.strip():  # sin empresa no se puede comparar entre fuentes
            return dedupe_hash(f"{self.source}:{self.external_id}", self.title)
        return dedupe_hash(self.company_name, self.title)


class CompanyConnector(Protocol):
    """Conector que lee el tablero público de una empresa en un ATS."""

    source: str

    def fetch_company(
        self, client: httpx.Client, slug: str, company_name: str
    ) -> list[NormalizedJob]: ...


class SearchConnector(Protocol):
    """Conector que busca vacantes por palabras clave en una bolsa de empleo."""

    source: str

    def search(self, client: httpx.Client, keywords: Iterable[str]) -> list[NormalizedJob]: ...


def make_client() -> httpx.Client:
    settings = get_settings()
    return httpx.Client(
        timeout=settings.http_timeout,
        headers={"User-Agent": settings.http_user_agent, "Accept": "application/json"},
        follow_redirects=True,
    )


def polite_get(
    client: httpx.Client,
    url: str,
    params: dict | None = None,
    retries: int = 2,
    max_wait: float = 10.0,
    sleep=time.sleep,
) -> httpx.Response:
    """GET que respeta el límite de la fuente: ante 429 espera (Retry-After) y reintenta."""
    resp = client.get(url, params=params)
    for attempt in range(retries):
        if resp.status_code != 429:
            break
        try:
            wait = float(resp.headers.get("Retry-After", ""))
        except ValueError:
            wait = 2.0 * (attempt + 1)
        sleep(min(max(wait, 0.5), max_wait))
        resp = client.get(url, params=params)
    return resp


def strip_accents(text: str) -> str:
    return "".join(c for c in unicodedata.normalize("NFKD", text) if not unicodedata.combining(c))


def normalize_key(text: str, drop_parens: bool = True) -> str:
    text = strip_accents(text or "").lower()
    if drop_parens:
        text = re.sub(r"\(.*?\)", " ", text)
    text = re.sub(r"[^a-z0-9]+", " ", text)
    return " ".join(text.split())


def dedupe_hash(company_name: str, title: str) -> str:
    key = f"{normalize_key(company_name)}|{normalize_key(title)}"
    return hashlib.sha256(key.encode()).hexdigest()


_TAG_RE = re.compile(r"<[^>]+>")
_BLOCK_RE = re.compile(r"</?(p|div|br|li|ul|ol|h[1-6]|tr)[^>]*>", re.IGNORECASE)


def html_to_text(raw: str | None) -> str:
    """Convierte HTML (posiblemente escapado) en texto plano legible."""
    if not raw:
        return ""
    text = html.unescape(raw)
    if "&lt;" in raw and "<" in text:
        text = html.unescape(text)
    text = _BLOCK_RE.sub("\n", text)
    text = _TAG_RE.sub("", text)
    text = html.unescape(text)
    lines = (" ".join(line.split()) for line in text.splitlines())
    return "\n".join(line for line in lines if line)


# Códigos ISO de los países objetivo y las palabras que los delatan en una ubicación.
COUNTRY_PATTERNS: dict[str, tuple[str, ...]] = {
    "CO": ("colombia", "bogota", "medellin", "cali", "barranquilla", "bucaramanga"),
    "ES": ("spain", "espana", "madrid", "barcelona", "valencia", "sevilla", "malaga", "bilbao"),
    "AR": ("argentina", "buenos aires", "cordoba", "rosario", "mendoza"),
    "CL": ("chile", "santiago"),
    "PE": ("peru", "lima"),
    "MX": ("mexico", "cdmx", "guadalajara", "monterrey"),
    "UY": ("uruguay", "montevideo"),
    "EC": ("ecuador", "quito", "guayaquil"),
}
LATAM_WORDS = ("latam", "latin america", "latinoamerica", "south america", "americas")
LATAM_CODES = ["CO", "AR", "CL", "PE", "MX", "UY", "EC"]
GLOBAL_WORDS = ("worldwide", "anywhere", "global", "cualquier lugar")
GLOBAL = "GLOBAL"
# Ubicación conocida que no es ninguno de los países de arriba (p. ej. "Remote - USA").
OTHER = "OTRO"
REMOTE_WORDS = ("remote", "remoto", "remota", "teletrabajo", "anywhere", "work from home")


def detect_countries(*texts: str | None) -> list[str]:
    blob = " " + normalize_key(" ".join(t for t in texts if t), drop_parens=False) + " "
    found: list[str] = []
    for code, words in COUNTRY_PATTERNS.items():
        if any(f" {w} " in blob for w in words) and code not in found:
            found.append(code)
    if any(f" {w} " in blob for w in LATAM_WORDS):
        for code in LATAM_CODES:
            if code not in found:
                found.append(code)
    if any(f" {w} " in blob for w in GLOBAL_WORDS):
        found.append(GLOBAL)
    return found


def looks_remote(*texts: str | None) -> bool:
    blob = " " + normalize_key(" ".join(t for t in texts if t), drop_parens=False) + " "
    return any(f" {w} " in blob for w in REMOTE_WORDS)


_ES_WORDS = {"de", "la", "el", "en", "con", "para", "los", "las", "experiencia", "requisitos"}
_ES_WORDS |= {"que", "del", "una", "buscamos", "conocimientos", "trabajo", "equipo", "y"}
_EN_WORDS = {"the", "and", "with", "for", "you", "experience", "requirements", "our", "will"}
_EN_WORDS |= {"of", "to", "we", "are", "team", "work", "skills", "your"}
_PT_ONLY = {
    "voce",
    "nao",
    "vaga",
    "conhecimento",
    "trabalhar",
    "voces",
    "oportunidade",
    "desenvolvedor",
}


def detect_language(*texts: str | None) -> str:
    """Idioma aproximado de una vacante: "es", "en" o "pt" ("" si no hay texto)."""
    words = normalize_key(" ".join(t for t in texts if t)[:5000]).split()
    if not words:
        return ""
    es = sum(w in _ES_WORDS for w in words)
    en = sum(w in _EN_WORDS for w in words)
    pt = sum(w in _PT_ONLY for w in words)
    if pt >= 2 and pt * 2 > es:
        return "pt"
    return "en" if en > es else "es"


def parse_iso(value: str | None) -> datetime | None:
    if not value:
        return None
    try:
        dt = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        return None
    return dt if dt.tzinfo else dt.replace(tzinfo=UTC)


def parse_epoch(value: float | int | None, millis: bool = False) -> datetime | None:
    if value is None:
        return None
    try:
        seconds = float(value) / (1000 if millis else 1)
        return datetime.fromtimestamp(seconds, tz=UTC)
    except (TypeError, ValueError, OverflowError):
        return None
