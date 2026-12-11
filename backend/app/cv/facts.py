"""Ficha de hechos fijos: datos verificables que la IA nunca puede cambiar."""

import re
from datetime import date
from typing import Literal

from pydantic import BaseModel, Field, field_validator, model_validator

CefrLevel = Literal["A1", "A2", "B1", "B2", "C1", "C2", "nativo"]
SkillLevel = Literal["basico", "intermedio", "avanzado", "experto"]

LEVEL_RANK: dict[str, int] = {"A1": 1, "A2": 2, "B1": 3, "B2": 4, "C1": 5, "C2": 6, "nativo": 7}
LEVEL_LABEL: dict[str, str] = {
    "A1": "A1 (básico)",
    "A2": "A2 (básico)",
    "B1": "B1 (intermedio)",
    "B2": "B2 (intermedio alto)",
    "C1": "C1 (avanzado)",
    "C2": "C2 (dominio)",
    "nativo": "nativo",
}

_YM = re.compile(r"^\d{4}-(0[1-9]|1[0-2])$")


def _check_ym(value: str | None) -> str | None:
    if value in (None, ""):
        return None
    if not _YM.match(value):
        raise ValueError("usa el formato AAAA-MM")
    return value


class LanguageFact(BaseModel):
    language: str = Field(min_length=2, max_length=40)
    level: CefrLevel


class ExperienceFact(BaseModel):
    company: str = Field(min_length=1, max_length=200)
    title: str = Field(min_length=1, max_length=200)
    start: str = Field(description="AAAA-MM")
    end: str | None = Field(None, description="AAAA-MM; vacío si es el empleo actual")
    location: str = ""

    @field_validator("start")
    @classmethod
    def _v_start(cls, v: str) -> str:
        if not v or not _YM.match(v):
            raise ValueError("usa el formato AAAA-MM")
        return v

    @field_validator("end")
    @classmethod
    def _v_end(cls, v: str | None) -> str | None:
        return _check_ym(v)

    @model_validator(mode="after")
    def _order(self) -> "ExperienceFact":
        if self.end and self.end < self.start:
            raise ValueError(f"{self.company}: la fecha de fin es anterior al inicio")
        return self

    def months(self, today: date | None = None) -> int:
        today = today or date.today()
        sy, sm = map(int, self.start.split("-"))
        ey, em = map(int, self.end.split("-")) if self.end else (today.year, today.month)
        return max(0, (ey - sy) * 12 + (em - sm) + 1)


class EducationFact(BaseModel):
    institution: str = Field(min_length=1, max_length=200)
    degree: str = Field(min_length=1, max_length=200)
    field: str = ""
    end_year: int | None = Field(None, ge=1950, le=2100)


class CertificationFact(BaseModel):
    name: str = Field(min_length=1, max_length=200)
    issuer: str = ""
    year: int | None = Field(None, ge=1950, le=2100)


class SkillFact(BaseModel):
    name: str = Field(min_length=1, max_length=80)
    years: float = Field(0, ge=0, le=60)
    level: SkillLevel = "intermedio"


class FactSheet(BaseModel):
    languages: list[LanguageFact] = []
    experiences: list[ExperienceFact] = []
    education: list[EducationFact] = []
    certifications: list[CertificationFact] = []
    skills: list[SkillFact] = []

    def experience_years(self, today: date | None = None) -> float:
        """Años de experiencia sin contar dos veces los periodos que se solapan."""
        months: set[tuple[int, int]] = set()
        today = today or date.today()
        for exp in self.experiences:
            y, m = map(int, exp.start.split("-"))
            for _ in range(exp.months(today)):
                months.add((y, m))
                m += 1
                if m > 12:
                    y, m = y + 1, 1
        return round(len(months) / 12, 1)

    def language_level(self, name: str) -> str | None:
        key = normalize_language(name)
        for lang in self.languages:
            if normalize_language(lang.language) == key:
                return lang.level
        return None

    def as_text(self) -> str:
        """Representación plana usada como fuente de verdad en el validador y los prompts."""
        lines = ["Idiomas:"]
        lines += [f"- {lang.language}: {LEVEL_LABEL[lang.level]}" for lang in self.languages]
        lines.append(f"Experiencia total: {self.experience_years()} años")
        for e in self.experiences:
            lines.append(f"- {e.title} en {e.company} ({e.start} a {e.end or 'actual'})")
        lines.append("Educación:")
        lines += [
            f"- {e.degree} {e.field}, {e.institution} {e.end_year or ''}" for e in self.education
        ]
        lines.append("Certificaciones:")
        lines += [f"- {c.name} {c.issuer} {c.year or ''}" for c in self.certifications]
        lines.append("Habilidades:")
        lines += [f"- {s.name}: {s.years} años, nivel {s.level}" for s in self.skills]
        return "\n".join(lines)


LANGUAGE_ALIASES: dict[str, tuple[str, ...]] = {
    "ingles": ("ingles", "english"),
    "espanol": ("espanol", "spanish", "castellano"),
    "portugues": ("portugues", "portuguese"),
    "frances": ("frances", "french"),
    "aleman": ("aleman", "german"),
    "italiano": ("italiano", "italian"),
    "chino": ("chino", "mandarin", "chinese"),
    "japones": ("japones", "japanese"),
}


def normalize_language(name: str) -> str:
    from app.connectors.base import strip_accents

    key = strip_accents(name).strip().lower()
    for canonical, aliases in LANGUAGE_ALIASES.items():
        if key in aliases:
            return canonical
    return key
