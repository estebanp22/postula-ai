import re
from urllib.parse import urlparse

from app.connectors.ats import (
    AshbyConnector,
    GreenhouseConnector,
    LeverConnector,
    WorkableConnector,
)
from app.connectors.base import CompanyConnector, NormalizedJob, SearchConnector
from app.connectors.boards import (
    GetOnBoardConnector,
    HimalayasConnector,
    JobicyConnector,
    JoobleConnector,
    RemotiveConnector,
)
from app.connectors.magneto import MagnetoConnector
from app.connectors.mail_alerts import MailAlertsConnector

COMPANY_CONNECTORS: dict[str, CompanyConnector] = {
    c.source: c
    for c in (GreenhouseConnector(), LeverConnector(), AshbyConnector(), WorkableConnector())
}
SEARCH_CONNECTORS: dict[str, SearchConnector] = {
    c.source: c
    for c in (
        GetOnBoardConnector(),
        RemotiveConnector(),
        JobicyConnector(),
        HimalayasConnector(),
        JoobleConnector(),
        MagnetoConnector(),
        MailAlertsConnector(),
    )
}
ALL_SOURCES = [*COMPANY_CONNECTORS, *SEARCH_CONNECTORS]

# Fuentes cuyos términos prohíben automatizar: solo se registran vacantes pegadas a mano.
MANUAL_ONLY_HOSTS = (
    "linkedin.com",
    "indeed.com",
    "computrabajo.com",
    "elempleo.com",
    "infojobs.net",
)

_ATS_HOSTS = {
    "boards.greenhouse.io": "greenhouse",
    "job-boards.greenhouse.io": "greenhouse",
    "boards-api.greenhouse.io": "greenhouse",
    "jobs.lever.co": "lever",
    "api.lever.co": "lever",
    "jobs.ashbyhq.com": "ashby",
    "apply.workable.com": "workable",
}


def parse_ats_url(url: str) -> tuple[str, str] | None:
    """Detecta el ATS y el identificador de empresa a partir de una URL de empleos."""
    parsed = urlparse(url.strip() if "://" in url else f"https://{url.strip()}")
    host = (parsed.hostname or "").lower()
    parts = [p for p in parsed.path.split("/") if p]
    ats = _ATS_HOSTS.get(host)
    if ats is None:
        match = re.fullmatch(r"([a-z0-9-]+)\.workable\.com", host)
        if match and match.group(1) not in ("apply", "www"):
            return "workable", match.group(1)
        return None
    if host == "boards-api.greenhouse.io":
        # /v1/boards/{slug}/...
        if len(parts) >= 3 and parts[0] == "v1" and parts[1] == "boards":
            return ats, parts[2]
        return None
    if host == "api.lever.co":
        if len(parts) >= 3 and parts[1] == "postings":
            return ats, parts[2]
        return None
    if host == "apply.workable.com" and parts[:3] == ["api", "v1", "widget"]:
        return (ats, parts[4]) if len(parts) >= 5 else None
    if not parts:
        return None
    return ats, parts[0]


__all__ = [
    "ALL_SOURCES",
    "COMPANY_CONNECTORS",
    "MANUAL_ONLY_HOSTS",
    "SEARCH_CONNECTORS",
    "NormalizedJob",
    "parse_ats_url",
]
