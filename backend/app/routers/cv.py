from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.ai import AIError, AIUnavailable, Provider, provider_or_none
from app.cv.audit import CheckedReview, ai_review, extract_facts, rule_audit
from app.cv.facts import FactSheet
from app.cv.validator import validate
from app.db import get_db
from app.models import CvAudit, FactSheetRecord, Profile, Resume, User, utcnow
from app.security import current_user

router = APIRouter(prefix="/api", tags=["cv"])


def get_ai() -> Provider | None:
    """Dependencia reemplazable en pruebas."""
    return provider_or_none()


def load_facts(db: Session, user: User) -> FactSheet:
    record = db.scalar(select(FactSheetRecord).where(FactSheetRecord.user_id == user.id))
    return FactSheet.model_validate(record.data) if record else FactSheet()


def _resume(db: Session, user: User, resume_id: int) -> Resume:
    resume = db.get(Resume, resume_id)
    if resume is None or resume.user_id != user.id:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "CV no encontrado")
    return resume


def _keywords(db: Session, user: User) -> list[str]:
    profile = db.scalar(select(Profile).where(Profile.user_id == user.id))
    if profile is None:
        return []
    return list(dict.fromkeys([*profile.search_keywords, *profile.skills]))


class FactSheetOut(FactSheet):
    total_experience_years: float = 0
    updated_at: str | None = None


@router.get("/facts", response_model=FactSheetOut)
def get_facts(user: User = Depends(current_user), db: Session = Depends(get_db)):
    record = db.scalar(select(FactSheetRecord).where(FactSheetRecord.user_id == user.id))
    sheet = FactSheet.model_validate(record.data) if record else FactSheet()
    return FactSheetOut(
        **sheet.model_dump(),
        total_experience_years=sheet.experience_years(),
        updated_at=record.updated_at.isoformat() if record else None,
    )


@router.put("/facts", response_model=FactSheetOut)
def put_facts(body: FactSheet, user: User = Depends(current_user), db: Session = Depends(get_db)):
    record = db.scalar(select(FactSheetRecord).where(FactSheetRecord.user_id == user.id))
    if record is None:
        record = FactSheetRecord(user_id=user.id)
        db.add(record)
    record.data = body.model_dump()
    record.updated_at = utcnow()
    db.commit()
    return FactSheetOut(
        **body.model_dump(),
        total_experience_years=body.experience_years(),
        updated_at=record.updated_at.isoformat(),
    )


@router.post("/resumes/{resume_id}/extract-facts", response_model=FactSheet)
def extract_facts_from_resume(
    resume_id: int,
    user: User = Depends(current_user),
    db: Session = Depends(get_db),
    ai: Provider | None = Depends(get_ai),
):
    """Sugiere una ficha a partir del CV. No la guarda: la persona la revisa primero."""
    resume = _resume(db, user, resume_id)
    if ai is None:
        raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, "La IA no está disponible")
    try:
        return extract_facts(ai, resume.raw_text)
    except (AIUnavailable, AIError) as exc:
        raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, str(exc)) from exc


class AuditOut(BaseModel):
    id: int
    resume_id: int
    score: int
    rules: dict
    ai_review: CheckedReview | None
    ai_model: str
    ai_error: str
    created_at: str


def _out(a: CvAudit) -> AuditOut:
    return AuditOut(
        id=a.id,
        resume_id=a.resume_id,
        score=a.score,
        rules=a.rules,
        ai_review=CheckedReview.model_validate(a.ai_review) if a.ai_review else None,
        ai_model=a.ai_model,
        ai_error=a.ai_error,
        created_at=a.created_at.isoformat(),
    )


@router.post(
    "/resumes/{resume_id}/audit", response_model=AuditOut, status_code=status.HTTP_201_CREATED
)
def audit_resume(
    resume_id: int,
    use_ai: bool = True,
    user: User = Depends(current_user),
    db: Session = Depends(get_db),
    ai: Provider | None = Depends(get_ai),
):
    resume = _resume(db, user, resume_id)
    facts = load_facts(db, user)
    keywords = _keywords(db, user)
    rules = rule_audit(resume.raw_text, facts, keywords)
    audit = CvAudit(resume_id=resume.id, score=rules.score, rules=rules.as_dict())
    if use_ai:
        if ai is None:
            audit.ai_error = "La IA no está disponible; se muestran solo las reglas"
        else:
            try:
                review = ai_review(ai, resume.raw_text, facts, rules, keywords)
                audit.ai_review = review.model_dump()
                audit.ai_model = getattr(ai, "model", ai.name)
            except (AIUnavailable, AIError) as exc:
                audit.ai_error = str(exc)
    db.add(audit)
    db.commit()
    return _out(audit)


@router.get("/resumes/{resume_id}/audits/latest", response_model=AuditOut | None)
def latest_audit(resume_id: int, user: User = Depends(current_user), db: Session = Depends(get_db)):
    _resume(db, user, resume_id)
    audit = db.scalar(
        select(CvAudit)
        .where(CvAudit.resume_id == resume_id)
        .order_by(CvAudit.created_at.desc(), CvAudit.id.desc())
        .limit(1)
    )
    return _out(audit) if audit else None


class CheckIn(BaseModel):
    text: str
    resume_id: int | None = None


class ViolationOut(BaseModel):
    kind: str
    message: str
    excerpt: str


@router.post("/facts/check", response_model=list[ViolationOut])
def check_text(body: CheckIn, user: User = Depends(current_user), db: Session = Depends(get_db)):
    """Revisa un texto (por ejemplo, una viñeta editada a mano) contra los hechos fijos."""
    source = _resume(db, user, body.resume_id).raw_text if body.resume_id else ""
    return [ViolationOut(**v.__dict__) for v in validate(body.text, load_facts(db, user), source)]


class AIStatus(BaseModel):
    provider: str
    model: str
    available: bool
    detail: str
    can_pull: bool = False
    pulling: bool = False


@router.get("/ai/status", response_model=AIStatus)
def ai_status(_: User = Depends(current_user)):
    import httpx

    from app.ai import pull_state
    from app.config import get_settings

    s = get_settings()
    backup = " Mientras tanto se usa Groq (nube)." if s.groq_api_key else ""
    if s.ai_provider == "off":
        return AIStatus(provider="off", model="", available=False, detail="IA apagada")
    if s.ai_provider == "groq":
        ok = bool(s.groq_api_key)
        return AIStatus(
            provider="groq",
            model=s.groq_model,
            available=ok,
            detail="Configurada" if ok else "Falta POSTULA_GROQ_API_KEY",
        )
    try:
        tags = httpx.get(f"{s.ollama_url.rstrip('/')}/api/tags", timeout=5).json()
    except (httpx.HTTPError, ValueError):
        return AIStatus(
            provider="ollama",
            model=s.ollama_model,
            available=bool(s.groq_api_key),
            detail="Ollama no responde." + backup,
        )
    names = {m.get("name") for m in tags.get("models", [])}
    has = s.ollama_model in names or f"{s.ollama_model}:latest" in names
    state = pull_state()
    if has:
        detail = "Lista"
    elif state["pulling"]:
        detail = "Descargando el modelo (unos 5 GB, puede tardar varios minutos)." + backup
    else:
        detail = (state["error"] + ". " if state["error"] else "") + (
            "Falta descargar el modelo." + backup
        )
    return AIStatus(
        provider="ollama",
        model=s.ollama_model,
        available=has or bool(s.groq_api_key),
        detail=detail,
        can_pull=not has and not state["pulling"],
        pulling=state["pulling"],
    )


@router.post("/ai/pull", status_code=status.HTTP_202_ACCEPTED, response_model=AIStatus)
def pull_model(user: User = Depends(current_user)):
    """Descarga el modelo local en segundo plano (equivale a `ollama pull`)."""
    from app.ai import start_model_pull
    from app.config import get_settings

    if get_settings().ai_provider != "ollama":
        raise HTTPException(status.HTTP_409_CONFLICT, "La IA local no está activada")
    start_model_pull()
    return ai_status(user)
