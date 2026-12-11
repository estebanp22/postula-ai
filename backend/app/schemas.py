from datetime import datetime

from pydantic import BaseModel, ConfigDict, EmailStr, Field, HttpUrl

from app.models import ApplicationLevel, ApplicationStatus


class ORM(BaseModel):
    model_config = ConfigDict(from_attributes=True)


# --- Autenticación ---
class Credentials(BaseModel):
    email: EmailStr
    password: str = Field(min_length=8, max_length=128)


class Token(BaseModel):
    access_token: str
    token_type: str = "bearer"


class UserOut(ORM):
    id: int
    email: str
    created_at: datetime


# --- Perfil ---
class ProfileIn(BaseModel):
    full_name: str = Field("", max_length=200)
    headline: str = Field("", max_length=300)
    years_experience: int = Field(0, ge=0, le=60)
    skills: list[str] = []
    languages: list[str] = []
    search_keywords: list[str] = []
    target_countries: list[str] = []
    home_country: str = Field("CO", pattern=r"^[A-Za-z]{2}$")
    remote_only: bool = True
    min_salary_usd: int | None = Field(None, ge=0)
    match_threshold: int = Field(60, ge=0, le=100)
    daily_limit: int = Field(15, ge=0, le=200)


class ProfileOut(ProfileIn, ORM):
    updated_at: datetime


class ResumeOut(ORM):
    id: int
    name: str
    file_name: str
    is_base: bool
    created_at: datetime
    raw_text: str


# --- Empresas ---
class CompanyIn(BaseModel):
    url: str = Field(description="URL del tablero de empleos de la empresa")
    name: str | None = Field(None, max_length=200)


class CompanyOut(ORM):
    id: int
    name: str
    ats: str
    slug: str
    watch: bool
    auto: bool = False


class CompanyPatch(BaseModel):
    watch: bool | None = None
    name: str | None = Field(None, max_length=200)


# --- Vacantes ---
class JobOut(ORM):
    id: int
    source: str
    company_name: str
    title: str
    location: str
    countries: list[str]
    language: str = ""
    remote: bool
    salary: str
    url: str
    apply_url: str
    published_at: datetime | None
    fetched_at: datetime


class JobDetail(JobOut):
    description: str


class JobFitOut(BaseModel):
    score: int
    reasons: list[str]
    missing: list[str]


class JobListItem(JobOut):
    fit: JobFitOut | None = None


class JobPage(BaseModel):
    items: list[JobListItem]
    total: int
    page: int
    page_size: int


class ManualJobIn(BaseModel):
    url: HttpUrl
    title: str = Field(min_length=2, max_length=300)
    company_name: str = Field(min_length=1, max_length=200)
    description: str = ""
    location: str = Field("", max_length=300)
    remote: bool = False


class SyncIn(BaseModel):
    sources: list[str] | None = None
    keywords: list[str] | None = None
    force: bool = False


class SyncResultOut(BaseModel):
    source: str
    fetched: int
    created: int
    updated: int
    duplicates: int
    errors: list[str]
    skipped: str
    companies_added: int = 0


class SourceInfo(BaseModel):
    source: str
    kind: str
    last_run_at: datetime | None
    last_error: str


# --- Postulaciones ---
class ApplicationIn(BaseModel):
    job_id: int
    status: ApplicationStatus = ApplicationStatus.POR_REVISAR
    notes: str = ""


class ApplicationPatch(BaseModel):
    status: ApplicationStatus | None = None
    level: ApplicationLevel | None = None
    notes: str | None = None
    event_note: str = ""


class ApplicationEventOut(ORM):
    id: int
    status: str
    note: str
    created_at: datetime


class ApplicationOut(ORM):
    id: int
    status: str
    level: str
    notes: str
    applied_at: datetime | None
    created_at: datetime
    updated_at: datetime
    job: JobOut


class ApplicationDetail(ApplicationOut):
    events: list[ApplicationEventOut]
