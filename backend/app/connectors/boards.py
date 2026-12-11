"""Conectores de bolsas de empleo con búsqueda por palabras clave: Remotive y Get on Board."""

from collections.abc import Iterable

import httpx

from app.connectors.base import (
    GLOBAL,
    NormalizedJob,
    detect_countries,
    html_to_text,
    parse_epoch,
    parse_iso,
)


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
            resp = client.get(self.base_url, params={"search": keyword, "limit": 100})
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

    def search(self, client: httpx.Client, keywords: Iterable[str]) -> list[NormalizedJob]:
        seen: dict[str, NormalizedJob] = {}
        for keyword in keywords:
            resp = client.get(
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
                )
        return list(seen.values())
