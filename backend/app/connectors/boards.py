"""Conectores de bolsas de empleo con búsqueda por palabras clave.

Remotive, Get on Board, Jobicy y Himalayas no piden clave. Jooble es opcional: pide una clave
gratuita por país.
"""

import time
from collections.abc import Iterable

import httpx

from app.connectors.base import (
    GLOBAL,
    NormalizedJob,
    detect_countries,
    html_to_text,
    looks_remote,
    parse_epoch,
    parse_iso,
    polite_get,
)

# Tope de palabras clave por fuente en cada búsqueda, para respetar los límites de cada API.
MAX_KEYWORDS = 8


class RemotiveConnector:
    """API pública de Remotive.

    Sus términos piden citar a Remotive y enlazar la oferta original, no consultar
    con demasiada frecuencia y no redistribuir las vacantes a otros sitios.
    """

    source = "remotive"
    base_url = "https://remotive.com/api/remote-jobs"

    def search(self, client: httpx.Client, keywords: Iterable[str]) -> list[NormalizedJob]:
        seen: dict[str, NormalizedJob] = {}
        for keyword in keywords:
            resp = polite_get(client, self.base_url, params={"search": keyword, "limit": 100})
            resp.raise_for_status()
            for item in resp.json().get("jobs", []):
                job_id = str(item["id"])
                if job_id in seen:
                    continue
                location = item.get("candidate_required_location") or ""
                countries = detect_countries(location)
                if not countries and not location:
                    countries = [GLOBAL]
                seen[job_id] = NormalizedJob(
                    source=self.source,
                    external_id=job_id,
                    title=item.get("title", "").strip(),
                    company_name=item.get("company_name", ""),
                    url=item.get("url", ""),
                    apply_url=item.get("url", ""),
                    description=html_to_text(item.get("description")),
                    location=location,
                    remote=True,
                    countries=countries,
                    salary=item.get("salary") or "",
                    published_at=parse_iso(item.get("publication_date")),
                )
        return list(seen.values())


class GetOnBoardConnector:
    """API pública de Get on Board (bolsa tech de Latinoamérica).

    Formato de respuesta tipo JSON:API: data[].attributes. El parseo es defensivo
    porque la documentación pública no detalla todos los campos.
    """

    source = "getonboard"
    base_url = "https://www.getonbrd.com/api/v0/search/jobs"
    # Su límite es de 20 consultas cada 5 segundos por IP.
    pause = 0.5

    def search(self, client: httpx.Client, keywords: Iterable[str]) -> list[NormalizedJob]:
        seen: dict[str, NormalizedJob] = {}
        for i, keyword in enumerate(list(keywords)[: MAX_KEYWORDS * 2]):
            if i and self.pause:
                time.sleep(self.pause)
            resp = polite_get(
                client,
                self.base_url,
                params={"query": keyword, "per_page": 100, "page": 1, "expand": '["company"]'},
            )
            resp.raise_for_status()
            for item in resp.json().get("data", []):
                job_id = str(item.get("id"))
                if not job_id or job_id in seen:
                    continue
                attrs = item.get("attributes") or {}
                company = ((attrs.get("company") or {}).get("data") or {}).get("attributes") or {}
                country_names = attrs.get("countries") or []
                location = ", ".join(country_names)
                modality = attrs.get("remote_modality") or ""
                remote = bool(attrs.get("remote")) or modality in ("fully_remote", "remote_local")
                salary = ""
                if attrs.get("min_salary") or attrs.get("max_salary"):
                    salary = f"{attrs.get('min_salary') or ''}-{attrs.get('max_salary') or ''} USD"
                published = attrs.get("published_at")
                published_at = (
                    parse_epoch(published)
                    if isinstance(published, int | float)
                    else parse_iso(published)
                )
                url = (item.get("links") or {}).get("public_url") or ""
                seen[job_id] = NormalizedJob(
                    source=self.source,
                    external_id=job_id,
                    title=(attrs.get("title") or "").strip(),
                    company_name=company.get("name", ""),
                    url=url,
                    apply_url=url,
                    description=html_to_text(
                        "\n".join(
                            str(attrs.get(k) or "")
                            for k in ("description", "projects", "functions", "desirable")
                        )
                    ),
                    location=location or ("Remoto" if remote else ""),
                    remote=remote,
                    countries=detect_countries(location),
                    salary=salary,
                    published_at=published_at,
                    language=attrs.get("lang") or "",
                )
        return list(seen.values())


def _salary(low: object, high: object, currency: object = "USD", period: object = "") -> str:
    if not low and not high:
        return ""
    text = f"{low or ''}-{high or ''} {currency or ''}".strip()
    return f"{text} / {period}" if period else text


def _remote_countries(location: str) -> list[str]:
    """Países de una vacante remota según su restricción; sin restricción, para todo el mundo."""
    if not location.strip():
        return [GLOBAL]
    return detect_countries(location)


class JobicyConnector:
    """API pública de Jobicy (remoto). Pide citar a Jobicy y enlazar su página de la oferta."""

    source = "jobicy"
    base_url = "https://jobicy.com/api/jobs"

    def search(self, client: httpx.Client, keywords: Iterable[str]) -> list[NormalizedJob]:
        seen: dict[str, NormalizedJob] = {}
        for tag in _tag_batches(list(keywords)[: MAX_KEYWORDS * 2]):
            resp = polite_get(client, self.base_url, params={"tag": tag, "count": 100})
            if resp.status_code == 400:  # sin resultados o etiqueta no válida
                continue
            resp.raise_for_status()
            for item in resp.json().get("jobs", []):
                job_id = str(item.get("id") or "")
                if not job_id or job_id in seen:
                    continue
                geo = item.get("jobGeo") or ""
                geo = ", ".join(geo) if isinstance(geo, list) else str(geo)
                countries = detect_countries(geo)
                if not countries and (not geo or "anywhere" in geo.lower()):
                    countries = [GLOBAL]
                url = item.get("url") or ""
                seen[job_id] = NormalizedJob(
                    source=self.source,
                    external_id=job_id,
                    title=html_to_text(item.get("jobTitle")).strip(),
                    company_name=item.get("companyName") or "",
                    url=url,
                    apply_url=url,
                    description=html_to_text(item.get("jobDescription") or item.get("jobExcerpt")),
                    location=geo or "Remoto",
                    remote=True,
                    countries=countries,
                    salary=_salary(
                        item.get("salaryMin"), item.get("salaryMax"), item.get("salaryCurrency")
                    ),
                    published_at=parse_iso(item.get("pubDate")),
                )
        return list(seen.values())


def _tag_batches(keywords: list[str], limit: int = 140) -> list[str]:
    """Agrupa palabras clave con coma (OR en Jobicy) sin pasar de `limit` caracteres."""
    batches: list[str] = []
    current = ""
    for kw in (k.strip().replace(",", " ") for k in keywords):
        if len(kw) < 2:
            continue
        candidate = f"{current},{kw}" if current else kw
        if len(candidate) > limit and current:
            batches.append(current)
            candidate = kw
        current = candidate[:limit]
    if current:
        batches.append(current)
    return batches


class HimalayasConnector:
    """API pública de Himalayas (remoto). Pide citar a Himalayas y usar su enlace para aplicar."""

    source = "himalayas"
    base_url = "https://himalayas.app/jobs/api/search"

    def search(self, client: httpx.Client, keywords: Iterable[str]) -> list[NormalizedJob]:
        seen: dict[str, NormalizedJob] = {}
        for keyword in list(keywords)[:MAX_KEYWORDS]:
            resp = polite_get(client, self.base_url, params={"q": keyword, "page": 1})
            resp.raise_for_status()
            for item in resp.json().get("jobs", []):
                job_id = str(item.get("guid") or item.get("applicationLink") or "")
                if not job_id or job_id in seen:
                    continue
                restrictions = item.get("locationRestrictions") or []
                location = ", ".join(
                    r if isinstance(r, str) else str(r.get("name", "")) for r in restrictions
                )
                published = item.get("pubDate")
                link = item.get("applicationLink") or ""
                seen[job_id] = NormalizedJob(
                    source=self.source,
                    external_id=job_id[:200],
                    title=(item.get("title") or "").strip(),
                    company_name=item.get("companyName") or "",
                    url=link,
                    apply_url=link,
                    description=html_to_text(item.get("description") or item.get("excerpt")),
                    location=location or "Remoto, cualquier país",
                    remote=True,
                    countries=_remote_countries(location),
                    salary=_salary(
                        item.get("minSalary"),
                        item.get("maxSalary"),
                        item.get("currency"),
                        item.get("salaryPeriod") or "",
                    ),
                    published_at=(
                        parse_epoch(published)
                        if isinstance(published, int | float)
                        else parse_iso(published)
                    ),
                )
        return list(seen.values())


# Supuesto: cada país de Jooble tiene su subdominio (co.jooble.org, es.jooble.org…), como
# uk.jooble.org y de.jooble.org en su documentación. La clave de cada país se pide gratis en
# https://{país}.jooble.org/api/about y permite 100 consultas al día.
JOOBLE_COUNTRIES = {"co": "CO", "es": "ES", "ar": "AR", "cl": "CL", "pe": "PE", "mx": "MX"}


class JoobleConnector:
    """API de Jooble (agregador). Opcional: solo se usa con claves configuradas por país."""

    source = "jooble"

    def __init__(self, keys: dict[str, str] | None = None) -> None:
        self.keys = keys

    def _keys(self) -> dict[str, str]:
        if self.keys is not None:
            return self.keys
        from app.config import get_settings

        return get_settings().jooble_keys

    def search(self, client: httpx.Client, keywords: Iterable[str]) -> list[NormalizedJob]:
        seen: dict[str, NormalizedJob] = {}
        kws = list(keywords)[:MAX_KEYWORDS]
        for country, key in self._keys().items():
            country = country.lower()
            code = JOOBLE_COUNTRIES.get(country)
            if code is None or not key:
                continue
            for keyword in kws:
                resp = client.post(
                    f"https://{country}.jooble.org/api/{key}",
                    json={"keywords": keyword, "location": "", "page": 1},
                )
                if resp.status_code == 429:
                    raise httpx.HTTPStatusError(
                        "Jooble: se agotaron las 100 consultas diarias de la clave",
                        request=resp.request,
                        response=resp,
                    )
                resp.raise_for_status()
                for item in resp.json().get("jobs", []):
                    job_id = f"{country}-{item.get('id')}"
                    if item.get("id") is None or job_id in seen:
                        continue
                    location = item.get("location") or ""
                    snippet = html_to_text(item.get("snippet"))
                    title = html_to_text(item.get("title")).strip()
                    remote = looks_remote(title, location, item.get("type"))
                    countries = detect_countries(location) or [code]
                    if code not in countries:
                        countries.append(code)
                    seen[job_id] = NormalizedJob(
                        source=self.source,
                        external_id=job_id,
                        title=title,
                        company_name=item.get("company") or "",
                        url=item.get("link") or "",
                        apply_url=item.get("link") or "",
                        description=snippet,
                        location=location,
                        remote=remote,
                        countries=countries,
                        salary=item.get("salary") or "",
                        published_at=parse_iso(item.get("updated")),
                    )
        return list(seen.values())
