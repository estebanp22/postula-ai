from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app.db import get_db
from app.models import Application, ApplicationEvent, ApplicationStatus, Job, User, utcnow
from app.schemas import ApplicationDetail, ApplicationIn, ApplicationOut, ApplicationPatch
from app.security import current_user

router = APIRouter(prefix="/api/applications", tags=["postulaciones"])


def _own(db: Session, user: User, application_id: int) -> Application:
    app = db.scalar(
        select(Application)
        .options(selectinload(Application.events), selectinload(Application.job))
        .where(Application.id == application_id, Application.user_id == user.id)
    )
    if app is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Postulación no encontrada")
    return app


@router.get("", response_model=list[ApplicationOut])
def list_applications(
    status_filter: ApplicationStatus | None = None,
    user: User = Depends(current_user),
    db: Session = Depends(get_db),
):
    stmt = (
        select(Application)
        .options(selectinload(Application.job))
        .where(Application.user_id == user.id)
        .order_by(Application.updated_at.desc())
    )
    if status_filter:
        stmt = stmt.where(Application.status == status_filter)
    return db.scalars(stmt).all()


@router.post("", response_model=ApplicationDetail, status_code=status.HTTP_201_CREATED)
def create_application(
    body: ApplicationIn, user: User = Depends(current_user), db: Session = Depends(get_db)
):
    if db.get(Job, body.job_id) is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Vacante no encontrada")
    existing = db.scalar(
        select(Application.id).where(
            Application.user_id == user.id, Application.job_id == body.job_id
        )
    )
    if existing:
        raise HTTPException(status.HTTP_409_CONFLICT, "Ya tienes esta vacante en tu registro")
    app = Application(user_id=user.id, job_id=body.job_id, status=body.status, notes=body.notes)
    if body.status == ApplicationStatus.ENVIADA:
        app.applied_at = utcnow()
    app.events.append(ApplicationEvent(status=body.status, note="Creada"))
    db.add(app)
    db.commit()
    return _own(db, user, app.id)


@router.get("/{application_id}", response_model=ApplicationDetail)
def get_application(
    application_id: int, user: User = Depends(current_user), db: Session = Depends(get_db)
):
    return _own(db, user, application_id)


@router.patch("/{application_id}", response_model=ApplicationDetail)
def patch_application(
    application_id: int,
    body: ApplicationPatch,
    user: User = Depends(current_user),
    db: Session = Depends(get_db),
):
    app = _own(db, user, application_id)
    if body.notes is not None:
        app.notes = body.notes
    if body.level is not None:
        app.level = body.level
    if body.status is not None and body.status != app.status:
        app.status = body.status
        if body.status == ApplicationStatus.ENVIADA and app.applied_at is None:
            app.applied_at = utcnow()
        app.events.append(ApplicationEvent(status=body.status, note=body.event_note))
    elif body.event_note:
        app.events.append(ApplicationEvent(status=app.status, note=body.event_note))
    app.updated_at = utcnow()
    db.commit()
    db.expire_all()
    return _own(db, user, application_id)


@router.delete("/{application_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_application(
    application_id: int, user: User = Depends(current_user), db: Session = Depends(get_db)
) -> None:
    db.delete(_own(db, user, application_id))
    db.commit()
