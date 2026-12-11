from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.connectors import parse_ats_url
from app.db import get_db
from app.models import Company, User
from app.schemas import CompanyIn, CompanyOut, CompanyPatch
from app.security import current_user

router = APIRouter(prefix="/api/companies", tags=["empresas"])


@router.get("", response_model=list[CompanyOut])
def list_companies(_: User = Depends(current_user), db: Session = Depends(get_db)):
    return db.scalars(select(Company).order_by(Company.name)).all()


@router.post("", response_model=CompanyOut, status_code=status.HTTP_201_CREATED)
def add_company(body: CompanyIn, _: User = Depends(current_user), db: Session = Depends(get_db)):
    parsed = parse_ats_url(body.url)
    if parsed is None:
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_CONTENT,
            "No reconozco esa URL. Usa el tablero de Greenhouse, Lever, Ashby o Workable, "
            "por ejemplo https://jobs.lever.co/empresa",
        )
    ats, slug = parsed
    existing = db.scalar(select(Company).where(Company.ats == ats, Company.slug == slug))
    if existing is not None:
        return existing
    company = Company(name=(body.name or slug.replace("-", " ").title())[:200], ats=ats, slug=slug)
    db.add(company)
    db.commit()
    db.refresh(company)
    return company


@router.patch("/{company_id}", response_model=CompanyOut)
def patch_company(
    company_id: int,
    body: CompanyPatch,
    _: User = Depends(current_user),
    db: Session = Depends(get_db),
):
    company = db.get(Company, company_id)
    if company is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Empresa no encontrada")
    for key, value in body.model_dump(exclude_none=True).items():
        setattr(company, key, value)
    db.commit()
    db.refresh(company)
    return company


@router.delete("/{company_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_company(
    company_id: int, _: User = Depends(current_user), db: Session = Depends(get_db)
) -> None:
    company = db.get(Company, company_id)
    if company is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Empresa no encontrada")
    db.delete(company)
    db.commit()
