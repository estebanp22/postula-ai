from datetime import timedelta
from urllib.parse import urlparse

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import String, and_, case, func, or_, select
from sqlalchemy.dialects.postgresql import array
from sqlalchemy.orm import Session

from app.connectors import COMPANY_CONNECTORS, SEARCH_CONNECTORS
from app.connectors.base import (
    GLOBAL,
    dedupe_hash,
    detect_countries,
    detect_language,
    looks_remote,
)
from app.db import get_db
from app.models import Job, JobFit, Profile, SourceRun, User, utcnow
from app.schemas import (
    JobDetail,
    JobFitOut,
    JobListItem,
    JobPage,
    ManualJobIn,
    SourceInfo,
    SyncIn,
    SyncResultOut,
)
from app.security import current_user
from app.services.fit import ensure_fits
from app.services.ingest import sync_sources

router = APIRouter(prefix="/api/jobs", tags=["vacantes"])


def eligible_condition(home: str):
    """Vacantes a las que se puede aplicar desde `home`: en ese país o remotas abiertas a él.

    Una vacante remota sin país indicado cuenta como posible; si su ubicación nombra otro país
    (p. ej. "Remote - USA" o "Madrid"), no.
    """
    return or_(
        Job.countries.has_any(array([home.upper()], type_=String)),
        and_(
            Job.remote.is_(True),
            or_(
                Job.countries.has_any(array([GLOBAL], type_=String)),
                func.jsonb_array_length(Job.countries) == 0,
            ),
        ),
    )


@router.get("", response_model=JobPage)
def search_jobs(
    q: str = "",
    countries: str = Query("", description="Códigos ISO separados por coma, p. ej. CO,ES"),
    remote: bool | None = None,
    eligible: bool = Query(
        False, description="Solo vacantes a las que puedes aplicar desde tu país (ver perfil)"
    ),
    language: str = Query("", description='Idioma de la vacante: "es", "en" o "pt"'),
    spanish_first: bool = Query(True, description="Muestra primero las vacantes en español"),
    source: str = "",
    since_days: int | None = Query(None, ge=1, le=365),
    fits: bool = Query(False, description="Solo vacantes cuyo encaje supera el umbral del perfil"),
    min_fit: int | None = Query(None, ge=0, le=100, description="Umbral propio de encaje"),
    sort: str = Query("", description='"encaje" ordena por encaje, de mayor a menor'),
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    user: User = Depends(current_user),
    db: Session = Depends(get_db),
) -> JobPage:
    conds = []
    for word in q.split():
        pattern = f"%{word}%"
        conds.append(
            or_(
                Job.title.ilike(pattern),
                Job.description.ilike(pattern),
                Job.company_name.ilike(pattern),
            )
        )
    codes = [c.strip().upper() for c in countries.split(",") if c.strip()]
    if codes:
        conds.append(Job.countries.has_any(array([*codes, GLOBAL], type_=String)))
    if remote is not None:
        conds.append(Job.remote.is_(remote))
    profile = db.scalar(select(Profile).where(Profile.user_id == user.id))
    if eligible:
        conds.append(eligible_condition(profile.home_country if profile else "CO"))
    if fits or min_fit is not None or sort == "encaje":
        ensure_fits(db, user.id)
    if fits or min_fit is not None:
        threshold = min_fit if min_fit is not None else (profile.match_threshold if profile else 60)
        conds.append(JobFit.score >= threshold)
    if language:
        conds.append(Job.language == language)
    if source:
        conds.append(Job.source == source)
    if since_days:
        cutoff = utcnow() - timedelta(days=since_days)
        conds.append(
            or_(
                Job.published_at >= cutoff,
                and_(Job.published_at.is_(None), Job.fetched_at >= cutoff),
            )
        )
    where = and_(*conds) if conds else None
    fit_join = and_(JobFit.job_id == Job.id, JobFit.user_id == user.id)
    count_stmt = select(func.count(Job.id)).select_from(Job).outerjoin(JobFit, fit_join)
    stmt = select(Job, JobFit).outerjoin(JobFit, fit_join)
    if where is not None:
        count_stmt = count_stmt.where(where)
        stmt = stmt.where(where)
    total = db.scalar(count_stmt) or 0
    order = []
    if sort == "encaje":
        order.append(JobFit.score.desc().nulls_last())
    if spanish_first:
        order.append(case((Job.language == "es", 0), else_=1))
    rows = db.execute(
        stmt.order_by(*order, Job.published_at.desc().nulls_last(), Job.id.desc())
        .offset((page - 1) * page_size)
        .limit(page_size)
    ).all()
    items = [
        JobListItem.model_validate(job).model_copy(
            update={
                "fit": JobFitOut(score=fit.score, reasons=fit.reasons, missing=fit.missing)
                if fit
                else None
            }
        )
        for job, fit in rows
    ]
    return JobPage(items=items, total=total, page=page, page_size=page_size)


@router.get("/sources", response_model=list[SourceInfo])
def list_sources(_: User = Depends(current_user), db: Session = Depends(get_db)):
    out = []
    kinds = {
        **{s: "empresa" for s in COMPANY_CONNECTORS},
        **{s: "busqueda" for s in SEARCH_CONNECTORS},
    }
    for source, kind in kinds.items():
        last = db.scalar(
            select(SourceRun)
            .where(SourceRun.source == source)
            .order_by(SourceRun.started_at.desc())
            .limit(1)
        )
        out.append(
            SourceInfo(
                source=source,
                kind=kind,
                last_run_at=last.started_at if last else None,
                last_error=last.error if last else "",
            )
        )
    return out


@router.post("/sync", response_model=list[SyncResultOut])
def sync(body: SyncIn, _: User = Depends(current_user), db: Session = Depends(get_db)):
    valid = {*COMPANY_CONNECTORS, *SEARCH_CONNECTORS}
    unknown = [s for s in body.sources or [] if s not in valid]
    if unknown:
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_CONTENT, f"Fuentes desconocidas: {unknown}"
        )
    results = sync_sources(db, sources=body.sources, keywords=body.keywords, force=body.force)
    return [SyncResultOut(**r.__dict__) for r in results]


@router.post("/manual", response_model=JobDetail, status_code=status.HTTP_201_CREATED)
def add_manual_job(
    body: ManualJobIn, _: User = Depends(current_user), db: Session = Depends(get_db)
) -> Job:
    """Registra una vacante pegada a mano (LinkedIn, Indeed, Computrabajo...).

    La app nunca visita esos sitios: solo guarda lo que la persona copia.
    """
    url = str(body.url)
    existing = db.scalar(select(Job).where(Job.source == "manual", Job.external_id == url))
    if existing is not None:
        return existing
    host = (urlparse(url).hostname or "").removeprefix("www.")
    job = Job(
        source="manual",
        external_id=url,
        title=body.title.strip(),
        company_name=body.company_name.strip(),
        description=body.description.strip(),
        location=body.location.strip() or host,
        countries=detect_countries(body.location),
        remote=body.remote or looks_remote(body.location, body.title),
        language=detect_language(body.title, body.description),
        url=url,
        apply_url=url,
        dedupe_hash=dedupe_hash(body.company_name, body.title),
    )
    db.add(job)
    db.commit()
    db.refresh(job)
    return job


@router.get("/{job_id}", response_model=JobDetail)
def get_job(job_id: int, _: User = Depends(current_user), db: Session = Depends(get_db)) -> Job:
    job = db.get(Job, job_id)
    if job is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Vacante no encontrada")
    return job
