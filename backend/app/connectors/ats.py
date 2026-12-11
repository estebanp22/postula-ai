"""Conectores de tableros públicos de ATS: Greenhouse, Lever, Ashby y Workable.

Todos son de solo lectura y no requieren autenticación. Ninguno se usa para enviar
postulaciones: esas APIs exigen la clave privada de la empresa.
"""

import httpx

from app.connectors.base import (
    NormalizedJob,
    detect_countries,
    html_to_text,
    looks_remote,
    parse_epoch,
    parse_iso,
)


class GreenhouseConnector:
    source = "greenhouse"
    base_url = "https://boards-api.greenhouse.io/v1/boards"

    def fetch_company(
        self, client: httpx.Client, slug: str, company_name: str
    ) -> list[NormalizedJob]:
        resp = client.get(f"{self.base_url}/{slug}/jobs", params={"content": "true"})
        resp.raise_for_status()
        jobs = []
        for item in resp.json().get("jobs", []):
            location = (item.get("location") or {}).get("name", "") or ""
            description = html_to_text(item.get("content"))
            jobs.append(
                NormalizedJob(
                    source=self.source,
                    external_id=str(item["id"]),
                    title=item.get("title", "").strip(),
                    company_name=item.get("company_name") or company_name,
                    url=item.get("absolute_url", ""),
                    apply_url=item.get("absolute_url", ""),
                    description=description,
                    location=location,
                    remote=looks_remote(location, item.get("title")),
                    countries=detect_countries(location),
                    published_at=parse_iso(item.get("first_published") or item.get("updated_at")),
                )
            )
        return jobs


class LeverConnector:
    source = "lever"
    base_url = "https://api.lever.co/v0/postings"

    def fetch_company(
        self, client: httpx.Client, slug: str, company_name: str
    ) -> list[NormalizedJob]:
        resp = client.get(f"{self.base_url}/{slug}", params={"mode": "json"})
        resp.raise_for_status()
        jobs = []
        for item in resp.json():
            cats = item.get("categories") or {}
            locations = cats.get("allLocations") or [cats.get("location") or ""]
            location = " / ".join(loc for loc in locations if loc)
            parts = [item.get("descriptionPlain") or html_to_text(item.get("description"))]
            for block in item.get("lists") or []:
                parts.append(block.get("text", ""))
                parts.append(html_to_text(block.get("content")))
            parts.append(item.get("additionalPlain") or "")
            salary = ""
            rng = item.get("salaryRange") or {}
            if rng.get("min") or rng.get("max"):
                salary = f"{rng.get('min', '')}-{rng.get('max', '')} {rng.get('currency', '')}"
                salary = f"{salary} {rng.get('interval', '')}".strip()
            countries = detect_countries(location)
            if item.get("country") and item["country"] not in countries:
                countries.append(item["country"])
            jobs.append(
                NormalizedJob(
                    source=self.source,
                    external_id=str(item["id"]),
                    title=item.get("text", "").strip(),
                    company_name=company_name,
                    url=item.get("hostedUrl", ""),
                    apply_url=item.get("applyUrl", ""),
                    description="\n\n".join(p.strip() for p in parts if p and p.strip()),
                    location=location,
                    remote=item.get("workplaceType") == "remote" or looks_remote(location),
                    countries=countries,
                    salary=salary,
                    published_at=parse_epoch(item.get("createdAt"), millis=True),
                )
            )
        return jobs


class AshbyConnector:
    source = "ashby"
    base_url = "https://api.ashbyhq.com/posting-api/job-board"

    def fetch_company(
        self, client: httpx.Client, slug: str, company_name: str
    ) -> list[NormalizedJob]:
        resp = client.get(f"{self.base_url}/{slug}", params={"includeCompensation": "true"})
        resp.raise_for_status()
        jobs = []
        for item in resp.json().get("jobs", []):
            if item.get("isListed") is False:
                continue
            locations = [item.get("location") or ""]
            locations += [s.get("location", "") for s in item.get("secondaryLocations") or []]
            location = " / ".join(loc for loc in locations if loc)
            comp = item.get("compensation") or {}
            jobs.append(
                NormalizedJob(
                    source=self.source,
                    external_id=str(item.get("id") or item.get("jobUrl")),
                    title=item.get("title", "").strip(),
                    company_name=company_name,
                    url=item.get("jobUrl", ""),
                    apply_url=item.get("applyUrl", ""),
                    description=item.get("descriptionPlain")
                    or html_to_text(item.get("descriptionHtml")),
                    location=location,
                    remote=bool(item.get("isRemote")) or item.get("workplaceType") == "Remote",
                    countries=detect_countries(location),
                    salary=comp.get("compensationTierSummary") or "",
                    published_at=parse_iso(item.get("publishedAt")),
                )
            )
        return jobs


class WorkableConnector:
    source = "workable"
    base_url = "https://apply.workable.com/api/v1/widget/accounts"

    def fetch_company(
        self, client: httpx.Client, slug: str, company_name: str
    ) -> list[NormalizedJob]:
        resp = client.get(f"{self.base_url}/{slug}", params={"details": "true"})
        resp.raise_for_status()
        data = resp.json()
        name = data.get("name") or company_name
        jobs = []
        for item in data.get("jobs", []):
            parts = [item.get("city"), item.get("state"), item.get("country")]
            location = ", ".join(p for p in parts if p)
            codes = [
                loc.get("countryCode")
                for loc in item.get("locations") or []
                if loc.get("countryCode")
            ]
            countries = detect_countries(location)
            for code in codes:
                if code not in countries:
                    countries.append(code)
            jobs.append(
                NormalizedJob(
                    source=self.source,
                    external_id=str(item.get("shortcode") or item.get("url")),
                    title=item.get("title", "").strip(),
                    company_name=name,
                    url=item.get("url") or item.get("shortlink", ""),
                    apply_url=item.get("application_url", ""),
                    description=html_to_text(item.get("description")),
                    location=location,
                    remote=bool(item.get("telecommuting")) or looks_remote(location),
                    countries=countries,
                    published_at=parse_iso(item.get("published_on") or item.get("created_at")),
                )
            )
        return jobs
