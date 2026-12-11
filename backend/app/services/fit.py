"""Calcula y guarda el encaje de las vacantes con cada persona."""

from sqlalchemy import and_, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from app.cv.facts import FactSheet
from app.cv.fit import Person, person_from, score_job
from app.models import FactSheetRecord, Job, JobFit, Profile, Resume, User, utcnow
from app.services.ingest import DEFAULT_KEYWORDS


def person_for(db: Session, user_id: int) -> Person:
    profile = db.scalar(select(Profile).where(Profile.user_id == user_id))
    record = db.scalar(select(FactSheetRecord).where(FactSheetRecord.user_id == user_id))
    facts = FactSheet.model_validate(record.data) if record else FactSheet()
    resume = db.scalar(
        select(Resume)
        .where(Resume.user_id == user_id)
        .order_by(Resume.is_base.desc(), Resume.created_at.desc())
        .limit(1)
    )
    return person_from(
        (profile.search_keywords if profile else []) or DEFAULT_KEYWORDS,
        profile.skills if profile else [],
        profile.years_experience if profile else 0,
        facts,
        resume.raw_text if resume else "",
    )


def ensure_fits(db: Session, user_id: int, batch: int = 500) -> int:
    """Calcula el encaje de las vacantes sin calcular o calculadas con datos viejos."""
    person = person_for(db, user_id)
    basis = person.basis()
    done = 0
    while True:
        jobs = db.scalars(
            select(Job)
            .outerjoin(JobFit, and_(JobFit.job_id == Job.id, JobFit.user_id == user_id))
            .where((JobFit.id.is_(None)) | (JobFit.basis != basis))
            .order_by(Job.id)
            .limit(batch)
        ).all()
        if not jobs:
            break
        rows = []
        for job in jobs:
            fit = score_job(job.title, job.description, job.language, person)
            rows.append(
                {
                    "user_id": user_id,
                    "job_id": job.id,
                    "score": fit.score,
                    "reasons": fit.reasons,
                    "missing": fit.missing,
                    "basis": basis,
                    "computed_at": utcnow(),
                }
            )
        stmt = insert(JobFit).values(rows)
        db.execute(
            stmt.on_conflict_do_update(
                constraint="uq_job_fit_user_job",
                set_={
                    k: stmt.excluded[k]
                    for k in ("score", "reasons", "missing", "basis", "computed_at")
                },
            )
        )
        db.commit()
        done += len(rows)
    return done


def ensure_all(db: Session) -> None:
    for user_id in db.scalars(select(User.id)):
        ensure_fits(db, user_id)
