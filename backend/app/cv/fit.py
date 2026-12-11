"""Encaje rápido de una vacante con la persona, sin IA.

Se calcula para cada vacante nueva y decide qué se muestra por defecto. Mira cuatro cosas:

- cargo (35 pts): el título coincide con lo que busca la persona (con sinónimos es/en);
- tecnologías (35 pts): cuántas de las que pide la vacante tiene la persona;
- seniority y años (15 pts): un "Senior 8+ años" no encaja con 2 años de experiencia;
- inglés (15 pts): el nivel que piden frente al de la ficha de hechos.

Lo que claramente descarta (muchos más años de los que tienes, inglés muy por encima o un cargo
de otra área) pone un tope al puntaje, para que no se cuele por tener tecnologías en común.
"""

import hashlib
import json
import re
from dataclasses import dataclass, field

from app.connectors.base import normalize_key
from app.cv.facts import LEVEL_RANK, FactSheet
from app.cv.validator import _LEVEL_WORDS, TECH_TERMS

# Grupos de sinónimos de cargos: si la búsqueda y el título caen en el mismo grupo, coinciden.
ROLE_GROUPS: dict[str, tuple[str, ...]] = {
    "desarrollo": (
        "desarrollador",
        "desarrolladora",
        "developer",
        "programador",
        "programadora",
        "software engineer",
        "ingeniero de software",
        "ingeniera de software",
        "ingeniero de desarrollo",
        "full stack",
        "fullstack",
        "backend",
        "back end",
        "frontend",
        "front end",
        "dev",
    ),
    "datos": (
        "analista de datos",
        "data analyst",
        "analista bi",
        "bi analyst",
        "business intelligence",
        "inteligencia de negocios",
        "analytics",
        "analista de informacion",
        "data engineer",
        "ingeniero de datos",
        "data scientist",
        "cientifico de datos",
        "power bi",
        "reporting",
    ),
}
# Palabras de cargo de otras áreas que delatan que la vacante no es de desarrollo ni datos.
OTHER_AREA = (
    "ventas",
    "sales",
    "vendedor",
    "asesor comercial",
    "call center",
    "contador",
    "contable",
    "enfermer",
    "conductor",
    "bodega",
    "operario",
    "mercaderista",
    "cocin",
    "mesero",
    "recepcionista",
    "abogado",
)
SENIOR = ("senior", "sr", "lead", "lider", "principal", "staff", "head", "manager", "arquitecto")
MID = ("semi senior", "semisenior", "ssr", "mid", "intermedio")
JUNIOR = ("junior", "jr", "trainee", "practicante", "pasante", "intern", "aprendiz", "entry")
_YEARS = re.compile(r"(?<!\d)(\d{1,2})\s*\+?\s*(?:a|-)?\s*(?:\d{1,2}\s*)?(?:anos|years|yrs)")


@dataclass
class Fit:
    score: int
    reasons: list[str] = field(default_factory=list)
    missing: list[str] = field(default_factory=list)


@dataclass
class Person:
    """Lo que se sabe de la persona para calcular el encaje."""

    keywords: list[str]
    skills: set[str]
    years: float
    english: int | None  # rango MCER (1 = A1 … 6 = C2, 7 = nativo) o None si no lo registró
    cv_text: str = ""

    def basis(self) -> str:
        """Huella de los datos usados: si cambia, se recalcula el encaje."""
        raw = json.dumps(
            [sorted(self.keywords), sorted(self.skills), round(self.years, 1), self.english],
            ensure_ascii=False,
        )
        return hashlib.sha1(raw.encode()).hexdigest()[:16]


def _has(blob: str, phrase: str) -> bool:
    return re.search(rf"(?<![a-z0-9+#.]){re.escape(phrase)}(?![a-z0-9+#])", blob) is not None


def person_from(
    keywords: list[str], profile_skills: list[str], profile_years: int, facts: FactSheet, cv: str
) -> Person:
    blob = normalize_key(
        " ".join([cv, facts.as_text(), *profile_skills, *(s.name for s in facts.skills)]),
        drop_parens=False,
    )
    skills = {t for t in TECH_TERMS if _has(blob, normalize_key(t, drop_parens=False))}
    years = facts.experience_years() if facts.experiences else float(profile_years)
    level = facts.language_level("ingles")
    return Person(
        keywords=[normalize_key(k) for k in keywords if k.strip()],
        skills=skills,
        years=years,
        english=LEVEL_RANK[level] if level else None,
        cv_text=cv,
    )


def _groups(text: str) -> set[str]:
    return {g for g, words in ROLE_GROUPS.items() if any(_has(text, w) for w in words)}


def _role(title: str, person: Person) -> tuple[int, str, bool]:
    """(puntos, motivo, es_de_otra_area)."""
    for kw in person.keywords:
        if kw and all(_has(title, w) for w in kw.split()):
            return 35, f'El cargo coincide con "{kw}"', False
    wanted = set().union(*(_groups(k) for k in person.keywords)) if person.keywords else set()
    wanted = wanted or set(ROLE_GROUPS)
    found = _groups(title)
    if found & wanted:
        return 28, "El cargo es del área que buscas", False
    if found:
        return 12, "El cargo es de un área cercana", False
    other = any(w in title for w in OTHER_AREA)
    return 0, "El cargo no es de lo que buscas", other


def _required_years(text: str) -> int | None:
    found = [int(m.group(1)) for m in _YEARS.finditer(text)]
    found = [y for y in found if 0 < y <= 20]
    return max(found) if found else None


def _seniority(title: str, text: str, person: Person) -> tuple[int, str, bool]:
    req = _required_years(text)
    if req is None:
        if any(_has(title, w) for w in SENIOR):
            req = 5
        elif any(_has(title, w) for w in MID):
            req = 3
        elif any(_has(title, w) for w in JUNIOR):
            req = 0
    if req is None:
        return 10, "", False
    have = person.years
    if have >= req:
        return (
            15,
            (f"Piden {req} años y tienes {have:g}" if req else "Es un cargo junior"),
            False,
        )
    if have >= req * 0.6:
        return 8, f"Piden {req} años; tienes {have:g}", False
    return 0, f"Piden {req} años; tienes {have:g}", req - have >= 3


def _english(text: str, job_language: str, person: Person) -> tuple[int, str, bool]:
    wanted = None
    for m in re.finditer(r"\b(ingles|english)\b", text):
        window = text[max(0, m.start() - 40) : m.end() + 50]
        levels = [rank for word, rank in _LEVEL_WORDS if _has(window, word)]
        wanted = max([wanted or 0, *levels]) or wanted or 3
    if wanted is None and job_language == "en":
        wanted = 4  # vacante escrita en inglés: se asume B2 para trabajar en ese idioma
    if wanted is None:
        return 15, "", False
    have = person.english
    label = {1: "A1", 2: "A2", 3: "B1", 4: "B2", 5: "C1", 6: "C2", 7: "nativo"}
    if have is None:
        return 4, "Piden inglés y no lo tienes en tus hechos fijos", False
    if have >= wanted:
        return 15, f"Piden inglés {label[wanted]}; tienes {label[have]}", False
    if have >= wanted - 1:
        return 7, f"Piden inglés {label[wanted]}; tienes {label[have]}", False
    return 0, f"Piden inglés {label[wanted]}; tienes {label[have]}", wanted - have >= 2


def score_job(title: str, description: str, language: str, person: Person) -> Fit:
    t = normalize_key(title, drop_parens=False)
    text = normalize_key(f"{title}\n{description}", drop_parens=False)
    reasons: list[str] = []

    role_pts, role_reason, other_area = _role(t, person)
    reasons.append(role_reason)

    asked = [term for term in TECH_TERMS if _has(text, normalize_key(term, drop_parens=False))]
    # Quita términos contenidos en otros más largos ("sql" dentro de "sql server").
    asked = [a for a in asked if not any(a != b and a in b for b in asked)]
    have = [a for a in asked if a in person.skills or any(a in s or s in a for s in person.skills)]
    missing = [a for a in asked if a not in have]
    if asked:
        skill_pts = round(35 * len(have) / len(asked))
        reasons.append(f"Tienes {len(have)} de {len(asked)} tecnologías que piden")
    else:
        skill_pts = 17
    sen_pts, sen_reason, too_senior = _seniority(t, text, person)
    eng_pts, eng_reason, english_gap = _english(text, language, person)
    reasons += [r for r in (sen_reason, eng_reason) if r]

    score = role_pts + skill_pts + sen_pts + eng_pts
    if other_area or role_pts == 0:
        score = min(score, 25)
    if too_senior:
        score = min(score, 35)
    if english_gap:
        score = min(score, 40)
    return Fit(score=max(0, min(100, score)), reasons=reasons, missing=missing[:8])
