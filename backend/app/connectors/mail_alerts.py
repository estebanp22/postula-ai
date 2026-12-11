"""Vacantes desde los correos de alerta de LinkedIn, Indeed, Computrabajo y Magneto.

La app nunca visita esos sitios: lee, por IMAP y en el buzón de la persona, la etiqueta donde
su filtro de Gmail guarda las alertas, y registra cada vacante con su enlace para aplicar a mano.
"""

import contextlib
import email
import imaplib
import re
from collections.abc import Iterable
from datetime import UTC, datetime, timedelta
from email.message import Message
from email.utils import parsedate_to_datetime
from html.parser import HTMLParser
from urllib.parse import parse_qs, unquote, urlparse

import httpx

from app.connectors.base import NormalizedJob, detect_countries, looks_remote

# Textos de enlaces que no son el título de una vacante.
_GENERIC = re.compile(
    r"^(ver|see|view|apply|aplicar|postular|postularme|guardar|save|más|more|todas?|all|"
    r"empleo|empleos|jobs?|vacantes?|alerta|alert|unsubscribe|cancelar|configurar|ayuda|help)\b",
    re.IGNORECASE,
)


def canonical_job(url: str) -> tuple[str, str, str] | None:
    """(plataforma, id, url limpia) si el enlace apunta a una vacante; si no, None."""
    url = unquote(url.strip())
    parsed = urlparse(url)
    host = (parsed.hostname or "").lower()
    query = parse_qs(parsed.query)
    for key in ("url", "u", "dest", "redirect"):  # enlaces de seguimiento que envuelven otro
        if key in query and query[key][0].startswith("http"):
            inner = canonical_job(query[key][0])
            if inner:
                return inner
    if host.endswith("linkedin.com"):
        m = re.search(r"/jobs/view/(?:[^/]*?-)?(\d{6,})", parsed.path)
        if m:
            return "linkedin", m.group(1), f"https://www.linkedin.com/jobs/view/{m.group(1)}/"
    if "indeed." in host:
        jk = (query.get("jk") or query.get("vjk") or [""])[0]
        if re.fullmatch(r"[0-9a-f]{16}", jk):
            country = host.split(".")[0] if host.count(".") >= 2 else "www"
            country = "www" if country in ("www", "indeed") else country
            return "indeed", jk, f"https://{country}.indeed.com/viewjob?jk={jk}"
    if host.endswith("computrabajo.com"):
        m = re.search(r"/ofertas-de-trabajo/[^/?#]*-([0-9A-F]{20,40})", parsed.path, re.I)
        if m:
            return "computrabajo", m.group(1).upper(), f"https://{host}{parsed.path}"
    if host.endswith("magneto365.com"):
        m = re.search(r"/empleos/[^/?#]*-(\d+)$", parsed.path)
        if m:
            return "magneto", m.group(1), f"https://www.magneto365.com{parsed.path}"
    return None


class _LinkCollector(HTMLParser):
    """Junta cada enlace con su texto y las líneas de texto que lo siguen."""

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.links: list[dict] = []
        self._href: str | None = None
        self._text: list[str] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag == "a":
            self._href = dict(attrs).get("href") or ""
            self._text = []

    def handle_endtag(self, tag: str) -> None:
        if tag == "a" and self._href is not None:
            text = " ".join(" ".join(self._text).split())
            self.links.append({"href": self._href, "text": text, "after": []})
            self._href = None

    def handle_data(self, data: str) -> None:
        text = " ".join(data.split())
        if not text:
            return
        if self._href is not None:
            self._text.append(text)
        elif self.links and len(self.links[-1]["after"]) < 4:
            self.links[-1]["after"].append(text)


def jobs_from_html(html: str, received: datetime | None = None) -> list[NormalizedJob]:
    parser = _LinkCollector()
    parser.feed(html)
    found: dict[tuple[str, str], NormalizedJob] = {}
    for link in parser.links:
        job = canonical_job(link["href"])
        if job is None:
            continue
        platform, job_id, url = job
        title = link["text"]
        after = [t for t in link["after"] if not _GENERIC.match(t) and t not in ("·", "|", "-")]
        key = (platform, job_id)
        current = found.get(key)
        if not title or _GENERIC.match(title) or len(title) > 150:
            if current is None:
                title = ""
            else:
                continue
        if current is not None and current.title:
            continue
        company = after[0] if after else ""
        location = after[1] if len(after) > 1 else ""
        if " · " in company and not location:
            company, location = (p.strip() for p in company.split(" · ", 1))
        found[key] = NormalizedJob(
            source=platform,
            external_id=job_id,
            title=title,
            company_name=company[:200],
            url=url,
            apply_url=url,
            location=location[:300],
            remote=looks_remote(title, location),
            countries=detect_countries(location),
            published_at=received,
        )
    return [j for j in found.values() if j.title]


def _html_part(msg: Message) -> str:
    for part in msg.walk() if msg.is_multipart() else [msg]:
        if part.get_content_type() == "text/html":
            payload = part.get_payload(decode=True) or b""
            return payload.decode(part.get_content_charset() or "utf-8", errors="replace")
    return ""


class MailAlertsConnector:
    """Lee la etiqueta de alertas por IMAP. Sin correo configurado, la fuente se salta."""

    source = "correo"

    def __init__(self, imap_factory=None) -> None:
        self.imap_factory = imap_factory

    def configured(self) -> bool:
        from app.config import get_settings

        s = get_settings()
        return bool(s.imap_user and s.imap_password)

    def search(self, client: httpx.Client, keywords: Iterable[str]) -> list[NormalizedJob]:
        from app.config import get_settings

        s = get_settings()
        factory = self.imap_factory or (lambda: imaplib.IMAP4_SSL(s.imap_host, 993))
        imap = factory()
        jobs: dict[tuple[str, str], NormalizedJob] = {}
        try:
            imap.login(s.imap_user, s.imap_password)
            status, _ = imap.select(f'"{s.imap_label}"', readonly=True)
            if status != "OK":
                raise ValueError(f'No existe la etiqueta "{s.imap_label}" en el correo')
            since = (datetime.now(UTC) - timedelta(days=s.imap_days)).strftime("%d-%b-%Y")
            _, data = imap.search(None, "SINCE", since)
            for num in (data[0] or b"").split()[-s.imap_max_messages :]:
                _, parts = imap.fetch(num, "(RFC822)")
                raw = next((p[1] for p in parts if isinstance(p, tuple)), b"")
                msg = email.message_from_bytes(raw)
                try:
                    received = parsedate_to_datetime(msg.get("Date", ""))
                except (TypeError, ValueError):
                    received = None
                for job in jobs_from_html(_html_part(msg), received):
                    jobs.setdefault((job.source, job.external_id), job)
        except imaplib.IMAP4.error as exc:
            raise ValueError(f"Correo: {exc}") from exc
        finally:
            with contextlib.suppress(Exception):
                imap.logout()
        return list(jobs.values())
