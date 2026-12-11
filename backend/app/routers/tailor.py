from datetime import datetime

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.ai import AIError, AIUnavailable, Provider
from app.cv.facts import FactSheet
from app.cv.tailor import (
    CoverLetter,
    MatchResult,
    TailoredCv,
    ai_match,
    cv_as_text,
    keyword_match,
    tailor_cv,
    write_letter,
)
from app.db import get_db
from app.models import Job, JobAnalysis, Profile, Resume, TailoredDocument, User
from app.routers.cv import get_ai, load_facts
from app.security import current_user

router = APIRouter(prefix="/api", tags=["adaptacion"])


class AnalysisOut(MatchResult):
    id: int
    job_id: int
    ai_model: str
    created_at: datetime
    ai_error: str = ""


class DocumentsOut(BaseModel):
    job_id: int
    cv: TailoredCv | None
    letter: CoverLetter | None
    cv_text: str = ""
    full_name: str = ""
    contact: str = ""
    created_at: datetime | None = None
    ai_model: str = ""


def _job(db: Session, job_id: int) -> Job:
    job = db.get(Job, job_id)
    if job is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Vacante no encontrada")
    return job


def _base_cv(db: Session, user: User) -> Resume | None:
    return db.scalar(
        select(Resume)
        .where(Resume.user_id == user.id)
        .order_by(Resume.is_base.desc(), Resume.created_at.desc())
        .limit(1)
    )


def _job_text(job: Job) -> str:
    return f"{job.title}\n{job.company_name}\n{job.location}\n\n{job.description}"


def _analysis_out(a: JobAnalysis, ai_error: str = "") -> AnalysisOut:
    return AnalysisOut(
        **a.result,
        id=a.id,
        job_id=a.job_id,
        ai_model=a.ai_model,
        created_at=a.created_at,
        ai_error=ai_error,
    )


def _analyze(
    db: Session, user: User, job: Job, ai: Provider | None
) -> tuple[JobAnalysis, MatchResult, str]:
    facts = load_facts(db, user)
    resume = _base_cv(db, user)
    cv_text = resume.raw_text if resume else ""
    ai_error = ""
    result: MatchResult | None = None
    model = ""
    if ai is not None:
        try:
            result = ai_match(ai, _job_text(job), facts, cv_text)
            model = getattr(ai, "model", ai.name)
        except (AIUnavailable, AIError) as exc:
            ai_error = f"{exc}. Se usó la comparación por palabras clave."
    else:
        ai_error = "La IA no está disponible; se usó la comparación por palabras clave."
    if result is None:
        result = keyword_match(_job_text(job), facts, cv_text)
    record = JobAnalysis(
        user_id=user.id,
        job_id=job.id,
        match_pct=result.match_pct,
        result=result.model_dump(),
        ai_model=model,
    )
    db.add(record)
    db.commit()
    return record, result, ai_error


@router.post(
    "/jobs/{job_id}/analysis", response_model=AnalysisOut, status_code=status.HTTP_201_CREATED
)
def analyze_job(
    job_id: int,
    user: User = Depends(current_user),
    db: Session = Depends(get_db),
    ai: Provider | None = Depends(get_ai),
):
    record, _, ai_error = _analyze(db, user, _job(db, job_id), ai)
    return _analysis_out(record, ai_error)


@router.get("/jobs/{job_id}/analysis", response_model=AnalysisOut | None)
def latest_analysis(job_id: int, user: User = Depends(current_user), db: Session = Depends(get_db)):
    _job(db, job_id)
    record = db.scalar(
        select(JobAnalysis)
        .where(JobAnalysis.job_id == job_id, JobAnalysis.user_id == user.id)
        .order_by(JobAnalysis.created_at.desc(), JobAnalysis.id.desc())
        .limit(1)
    )
    return _analysis_out(record) if record else None


def _profile(db: Session, user: User) -> Profile | None:
    return db.scalar(select(Profile).where(Profile.user_id == user.id))


def _contact(user: User, resume: Resume | None) -> str:
    import re

    phone = ""
    if resume:
        m = re.search(r"\+?\d[\d\s().-]{7,}\d", resume.raw_text)
        phone = m.group(0).strip() if m else ""
    return " · ".join(p for p in (user.email, phone) if p)


@router.post(
    "/jobs/{job_id}/documents", response_model=DocumentsOut, status_code=status.HTTP_201_CREATED
)
def generate_documents(
    job_id: int,
    user: User = Depends(current_user),
    db: Session = Depends(get_db),
    ai: Provider | None = Depends(get_ai),
):
    """Genera el CV adaptado y la carta para la vacante, a partir del CV base."""
    job = _job(db, job_id)
    resume = _base_cv(db, user)
    if resume is None:
        raise HTTPException(status.HTTP_409_CONFLICT, "Primero sube tu CV base en tu perfil")
    facts: FactSheet = load_facts(db, user)
    if not facts.experiences:
        raise HTTPException(
            status.HTTP_409_CONFLICT,
            "Registra tus empleos en Hechos fijos antes de adaptar el CV",
        )
    if ai is None:
        raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, "La IA no está disponible")
    _, match, _ = _analyze(db, user, job, ai)
    profile = _profile(db, user)
    full_name = (profile.full_name if profile else "") or ""
    try:
        cv = tailor_cv(ai, _job_text(job), job.title, facts, resume.raw_text, match)
        letter = write_letter(
            ai,
            _job_text(job),
            job.title,
            job.company_name,
            full_name,
            facts,
            resume.raw_text,
            match,
        )
    except (AIUnavailable, AIError) as exc:
        raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, str(exc)) from exc
    model = getattr(ai, "model", ai.name)
    db.add_all(
        [
            TailoredDocument(
                user_id=user.id, job_id=job.id, kind="cv", content=cv.model_dump(), ai_model=model
            ),
            TailoredDocument(
                user_id=user.id,
                job_id=job.id,
                kind="carta",
                content=letter.model_dump(),
                ai_model=model,
            ),
        ]
    )
    db.commit()
    return latest_documents(job_id, user, db)


@router.get("/jobs/{job_id}/documents", response_model=DocumentsOut)
def latest_documents(
    job_id: int, user: User = Depends(current_user), db: Session = Depends(get_db)
):
    _job(db, job_id)

    def latest(kind: str) -> TailoredDocument | None:
        return db.scalar(
            select(TailoredDocument)
            .where(
                TailoredDocument.job_id == job_id,
                TailoredDocument.user_id == user.id,
                TailoredDocument.kind == kind,
            )
            .order_by(TailoredDocument.created_at.desc(), TailoredDocument.id.desc())
            .limit(1)
        )

    cv_doc, letter_doc = latest("cv"), latest("carta")
    profile = _profile(db, user)
    full_name = (profile.full_name if profile else "") or user.email
    contact = _contact(user, _base_cv(db, user))
    cv = TailoredCv.model_validate(cv_doc.content) if cv_doc else None
    return DocumentsOut(
        job_id=job_id,
        cv=cv,
        letter=CoverLetter.model_validate(letter_doc.content) if letter_doc else None,
        cv_text=cv_as_text(cv, full_name, contact) if cv else "",
        full_name=full_name,
        contact=contact,
        created_at=cv_doc.created_at if cv_doc else None,
        ai_model=cv_doc.ai_model if cv_doc else "",
    )
