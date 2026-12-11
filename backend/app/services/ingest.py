"""Sincroniza vacantes desde las fuentes, normaliza y evita duplicados."""

from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from datetime import timedelta

import httpx
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import get_settings
from app.connectors import COMPANY_CONNECTORS, SEARCH_CONNECTORS, NormalizedJob
from app.connectors.base import make_client
from app.models import Company, Job, Profile, SourceRun, utcnow

DEFAULT_KEYWORDS = ["python", "data analyst", "analista de datos", "developer", "desarrollador"]


@dataclass
class UpsertStats:
    fetched: int = 0
    created: int = 0
    updated: int = 0
    duplicates: int = 0


@dataclass
class SourceResult:
    source: str
    fetched: int = 0
    created: int = 0
    updated: int = 0
    duplicates: int = 0
    errors: list[str] = field(default_factory=list)
    skipped: str = ""


def upsert_jobs(
    db: Session, jobs: list[NormalizedJob], company_id: int | None = None
) -> UpsertStats:
    stats = UpsertStats(fetched=len(jobs))
    seen_hashes: set[str] = set()
    for nj in jobs:
        if not nj.title or not nj.url:
            continue
        existing = db.scalar(
            select(Job).where(Job.source == nj.source, Job.external_id == nj.external_id)
        )
        if existing is not None:
            _apply(existing, nj, company_id)
            stats.updated += 1
            seen_hashes.add(nj.dedupe_hash)
            continue
        dup = nj.dedupe_hash in seen_hashes or db.scalar(
            select(Job.id).where(Job.dedupe_hash == nj.dedupe_hash).limit(1)
        )
        if dup:
            stats.duplicates += 1
            continue
        job = Job(source=nj.source, external_id=nj.external_id)
        _apply(job, nj, company_id)
        db.add(job)
        seen_hashes.add(nj.dedupe_hash)
        stats.created += 1
    db.flush()
    return stats


def _apply(job: Job, nj: NormalizedJob, company_id: int | None) -> None:
    job.title = nj.title[:300]
    job.company_name = nj.company_name[:200]
    job.company_id = company_id if company_id is not None else job.company_id
    job.url = nj.url[:1000]
    job.apply_url = (nj.apply_url or "")[:1000]
    job.description = nj.description
    job.location = nj.location[:300]
    job.remote = nj.remote
    job.countries = nj.countries
    job.salary = nj.salary[:200]
    job.published_at = nj.published_at
    job.dedupe_hash = nj.dedupe_hash
    job.fetched_at = utcnow()


def collect_keywords(db: Session) -> list[str]:
    words: list[str] = []
    for kws in db.scalars(select(Profile.search_keywords)):
        for kw in kws or []:
            kw = kw.strip()
            if kw and kw.lower() not in (w.lower() for w in words):
                words.append(kw)
    return words or DEFAULT_KEYWORDS


def _recent_success(db: Session, source: str, hours: int) -> bool:
    last = db.scalar(
        select(SourceRun)
        .where(SourceRun.source == source, SourceRun.error == "")
        .order_by(SourceRun.started_at.desc())
        .limit(1)
    )
    return bool(last and last.started_at > utcnow() - timedelta(hours=hours))


def sync_sources(
    db: Session,
    sources: list[str] | None = None,
    keywords: list[str] | None = None,
    client: httpx.Client | None = None,
    force: bool = False,
) -> list[SourceResult]:
    settings = get_settings()
    wanted = sources or [*COMPANY_CONNECTORS, *SEARCH_CONNECTORS]
    kws = keywords or collect_keywords(db)
    own_client = client is None
    client = client or make_client()
    results: list[SourceResult] = []
    try:
        for source in wanted:
            result = SourceResult(source=source)
            if source in COMPANY_CONNECTORS:
                _sync_company_source(db, source, client, result, settings.sync_workers)
            elif source in SEARCH_CONNECTORS:
                if (
                    source == "remotive"
                    and not force
                    and _recent_success(db, source, settings.remotive_min_interval_hours)
                ):
                    result.skipped = (
                        f"Consultada hace menos de {settings.remotive_min_interval_hours} h"
                    )
                else:
                    try:
                        jobs = SEARCH_CONNECTORS[source].search(client, kws)
                        _add(result, upsert_jobs(db, jobs))
                    except (httpx.HTTPError, ValueError) as exc:
                        result.errors.append(f"{source}: {exc}")
            else:
                result.errors.append(f"Fuente desconocida: {source}")
            if not result.skipped:
                _record_run(db, result)
            db.commit()
            results.append(result)
    finally:
        if own_client:
            client.close()
    return results


def _sync_company_source(
    db: Session, source: str, client: httpx.Client, result: SourceResult, workers: int
) -> None:
    connector = COMPANY_CONNECTORS[source]
    companies = list(
        db.scalars(select(Company).where(Company.ats == source, Company.watch.is_(True)))
    )
    if not companies:
        result.skipped = "Sin empresas vigiladas"
        return

    def fetch(company: Company) -> tuple[Company, list[NormalizedJob] | Exception]:
        try:
            return company, connector.fetch_company(client, company.slug, company.name)
        except (httpx.HTTPError, ValueError, KeyError) as exc:
            return company, exc

    with ThreadPoolExecutor(max_workers=max(1, workers)) as pool:
        outcomes = list(pool.map(fetch, companies))
    for company, outcome in outcomes:
        if isinstance(outcome, Exception):
            result.errors.append(f"{company.name}: {outcome}")
            continue
        _add(result, upsert_jobs(db, outcome, company_id=company.id))


def _add(result: SourceResult, stats: UpsertStats) -> None:
    result.fetched += stats.fetched
    result.created += stats.created
    result.updated += stats.updated
    result.duplicates += stats.duplicates


def _record_run(db: Session, result: SourceResult) -> None:
    db.add(
        SourceRun(
            source=result.source,
            finished_at=utcnow(),
            fetched=result.fetched,
            created=result.created,
            updated=result.updated,
            duplicates=result.duplicates,
            error="\n".join(result.errors)[:4000],
        )
    )
