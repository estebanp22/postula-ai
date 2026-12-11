"""Magneto (magneto365.com), bolsa de empleo de Colombia.

No tiene API. Su robots.txt permite rastrear el sitio (salvo URLs con parámetros y /manager/)
y publica un sitemap con todas sus vacantes. Este conector, pensado para uso personal:

1. lee el sitemap de vacantes,
2. se queda con las URLs cuyo título (va en la URL) coincide con las palabras clave,
3. abre como mucho `max_pages` de esas páginas, una por segundo, y toma los datos
   estructurados (JSON-LD JobPosting) o, si no hay, las metaetiquetas.
"""

import json
import re
import time
from collections.abc import Iterable
from xml.etree import ElementTree

import httpx

from app.connectors.base import (
    NormalizedJob,
    detect_countries,
    html_to_text,
    looks_remote,
    normalize_key,
    parse_iso,
)

SITEMAP_URL = "https://sitemaps.magneto365.com/sitemap-jobs.xml"
# Cargos de desarrollo y datos que siempre se buscan, además de las palabras clave del perfil.
ROLE_WORDS = [
    "desarrollador",
    "developer",
    "programador",
    "ingeniero de software",
    "ingeniero de datos",
    "analista de datos",
    "cientifico de datos",
    "data",
    "full stack",
    "backend",
    "frontend",
    "business intelligence",
    "power bi",
    "python",
]
_JSONLD_RE = re.compile(
    r'<script[^>]+type="application/ld\+json"[^>]*>(.*?)</script>', re.IGNORECASE | re.DOTALL
)
_META_RE = re.compile(
    r'<meta[^>]+(?:property|name)="(og:title|og:description|description)"[^>]+content="([^"]*)"',
    re.IGNORECASE,
)
_OG_TITLE_RE = re.compile(r"^Empleo como (.+?) en (.+?) \| Magneto$")
_COUNTRY_BY_PATH = {"co": "CO", "cl": "CL", "pe": "PE", "mx": "MX", "ar": "AR", "ec": "EC"}


def _slug_tokens(url: str) -> set[str]:
    slug = url.rstrip("/").rsplit("/", 1)[-1]
    return set(normalize_key(slug.replace("-", " ")).split())


def _matches(tokens: set[str], phrases: list[set[str]]) -> bool:
    return any(p and p <= tokens for p in phrases)


def parse_sitemap(xml: bytes | str) -> list[tuple[str, str]]:
    """Devuelve (url, lastmod) de un sitemap urlset."""
    root = ElementTree.fromstring(xml)
    ns = {"s": "http://www.sitemaps.org/schemas/sitemap/0.9"}
    out = []
    for node in root.findall("s:url", ns) or root.findall("url"):
        loc = node.findtext("s:loc", default="", namespaces=ns) or node.findtext("loc", "")
        mod = node.findtext("s:lastmod", default="", namespaces=ns) or node.findtext("lastmod", "")
        if loc:
            out.append((loc.strip(), mod.strip()))
    return out


def _job_posting(html: str) -> dict | None:
    for block in _JSONLD_RE.findall(html):
        try:
            data = json.loads(block.strip())
        except ValueError:
            continue
        items = data if isinstance(data, list) else data.get("@graph", [data])
        for item in items:
            if isinstance(item, dict) and item.get("@type") == "JobPosting":
                return item
    return None


def parse_job_page(url: str, html: str) -> NormalizedJob | None:
    ext = re.search(r"-(\d+)/?$", url)
    if not ext:
        return None
    path_country = re.match(r"https?://[^/]+/([a-z]{2})/", url)
    country = _COUNTRY_BY_PATH.get(path_country.group(1)) if path_country else None
    posting = _job_posting(html)
    if posting:
        org = posting.get("hiringOrganization") or {}
        places = posting.get("jobLocation") or []
        places = places if isinstance(places, list) else [places]
        address = [
            ", ".join(
                str(v)
                for k, v in ((p.get("address") or {}) if isinstance(p, dict) else {}).items()
                if k in ("addressLocality", "addressRegion", "addressCountry") and v
            )
            for p in places
        ]
        location = "; ".join(a for a in address if a)
        title = html_to_text(posting.get("title") or "")
        company = org.get("name", "") if isinstance(org, dict) else str(org)
        description = html_to_text(posting.get("description") or "")
        remote = posting.get("jobLocationType") == "TELECOMMUTE"
        published = parse_iso(posting.get("datePosted"))
        salary = ""
        base = posting.get("baseSalary") or {}
        value = base.get("value") if isinstance(base, dict) else None
        if isinstance(value, dict) and (value.get("minValue") or value.get("value")):
            amount = value.get("value") or f"{value.get('minValue')}-{value.get('maxValue') or ''}"
            salary = f"{amount} {base.get('currency', '')}".strip()
    else:
        meta = {k.lower(): html_to_text(v) for k, v in _META_RE.findall(html)}
        og = _OG_TITLE_RE.match(meta.get("og:title", ""))
        if not og:
            return None
        title, company = og.group(1), og.group(2)
        description = meta.get("og:description") or meta.get("description", "")
        location, salary, published = "", "", None
        remote = False
    remote = remote or looks_remote(title, url)
    countries = detect_countries(location, title)
    if country and country not in countries:
        countries.append(country)
    return NormalizedJob(
        source="magneto",
        external_id=ext.group(1),
        title=title.strip(),
        company_name=company.strip(),
        url=url,
        apply_url=url,
        description=description,
        location=location or ("Remoto" if remote else "Colombia"),
        remote=remote,
        countries=countries,
        salary=salary,
        published_at=published,
        language="es",
    )


class MagnetoConnector:
    source = "magneto"

    def __init__(self, max_pages: int = 40, delay: float = 1.0) -> None:
        self.max_pages = max_pages
        self.delay = delay

    def search(self, client: httpx.Client, keywords: Iterable[str]) -> list[NormalizedJob]:
        resp = client.get(SITEMAP_URL, headers={"Accept": "application/xml"})
        resp.raise_for_status()
        phrases = [set(normalize_key(k).split()) for k in [*keywords, *ROLE_WORDS]]
        candidates = [
            (url, mod)
            for url, mod in parse_sitemap(resp.content)
            if "/empleos/" in url and "?" not in url and _matches(_slug_tokens(url), phrases)
        ]
        candidates.sort(key=lambda c: c[1], reverse=True)
        jobs: list[NormalizedJob] = []
        for i, (url, _) in enumerate(candidates[: self.max_pages]):
            if i and self.delay:
                time.sleep(self.delay)
            page = client.get(url, headers={"Accept": "text/html"})
            if page.status_code != 200:
                continue
            job = parse_job_page(url, page.text)
            if job is not None:
                jobs.append(job)
        return jobs
