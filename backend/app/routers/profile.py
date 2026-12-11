import io

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile, status
from pypdf import PdfReader
from pypdf.errors import PdfReadError
from sqlalchemy import select, update
from sqlalchemy.orm import Session

from app.db import get_db
from app.models import Profile, Resume, User
from app.schemas import ProfileIn, ProfileOut, ResumeOut
from app.security import current_user

router = APIRouter(prefix="/api", tags=["perfil"])

MAX_PDF_BYTES = 5 * 1024 * 1024


def _clean_list(values: list[str]) -> list[str]:
    out: list[str] = []
    for v in values:
        v = v.strip()
        if v and v.lower() not in (o.lower() for o in out):
            out.append(v)
    return out


def _get_profile(db: Session, user: User) -> Profile:
    profile = db.scalar(select(Profile).where(Profile.user_id == user.id))
    if profile is None:
        profile = Profile(user_id=user.id)
        db.add(profile)
        db.flush()
    return profile


@router.get("/profile", response_model=ProfileOut)
def get_profile(user: User = Depends(current_user), db: Session = Depends(get_db)) -> Profile:
    profile = _get_profile(db, user)
    db.commit()
    return profile


@router.put("/profile", response_model=ProfileOut)
def put_profile(
    body: ProfileIn, user: User = Depends(current_user), db: Session = Depends(get_db)
) -> Profile:
    profile = _get_profile(db, user)
    data = body.model_dump()
    for key in ("skills", "languages", "search_keywords"):
        data[key] = _clean_list(data[key])
    data["target_countries"] = [c.upper() for c in _clean_list(data["target_countries"])]
    data["home_country"] = data["home_country"].upper()
    for key, value in data.items():
        setattr(profile, key, value)
    db.commit()
    db.refresh(profile)
    return profile


@router.get("/resumes", response_model=list[ResumeOut])
def list_resumes(user: User = Depends(current_user), db: Session = Depends(get_db)):
    return db.scalars(
        select(Resume).where(Resume.user_id == user.id).order_by(Resume.created_at.desc())
    ).all()


@router.post("/resumes", response_model=ResumeOut, status_code=status.HTTP_201_CREATED)
async def upload_resume(
    file: UploadFile = File(...),
    name: str = Form("CV base"),
    is_base: bool = Form(True),
    user: User = Depends(current_user),
    db: Session = Depends(get_db),
) -> Resume:
    content = await file.read()
    if len(content) > MAX_PDF_BYTES:
        raise HTTPException(status.HTTP_413_REQUEST_ENTITY_TOO_LARGE, "El PDF supera 5 MB")
    if not content.startswith(b"%PDF"):
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "El archivo debe ser un PDF")
    try:
        reader = PdfReader(io.BytesIO(content))
        text = "\n".join((page.extract_text() or "") for page in reader.pages).strip()
    except PdfReadError as exc:
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_CONTENT, "No se pudo leer el PDF"
        ) from exc
    if not text:
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_CONTENT,
            "El PDF no tiene texto seleccionable (¿es una imagen escaneada?)",
        )
    if is_base:
        db.execute(update(Resume).where(Resume.user_id == user.id).values(is_base=False))
    resume = Resume(
        user_id=user.id,
        name=name[:200],
        file_name=(file.filename or "cv.pdf")[:255],
        raw_text=text,
        is_base=is_base,
    )
    db.add(resume)
    db.commit()
    db.refresh(resume)
    return resume


@router.delete("/resumes/{resume_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_resume(
    resume_id: int, user: User = Depends(current_user), db: Session = Depends(get_db)
) -> None:
    resume = db.get(Resume, resume_id)
    if resume is None or resume.user_id != user.id:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "CV no encontrado")
    db.delete(resume)
    db.commit()
