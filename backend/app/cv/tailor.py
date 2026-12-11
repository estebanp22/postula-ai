"""Adaptación por vacante: compatibilidad, CV adaptado y carta, siempre con hechos fijos."""

import contextlib
import re
from typing import Literal

from pydantic import BaseModel, Field

from app.ai import AIError, Provider, generate
from app.connectors.base import strip_accents
from app.cv.facts import LEVEL_LABEL, LEVEL_RANK, FactSheet, normalize_language
from app.cv.validator import _LEVEL_WORDS, LANGUAGE_ALIASES, TECH_TERMS, validate

# --- Idioma de la vacante ------------------------------------------------------------------

_ES = {"de", "la", "el", "en", "con", "para", "los", "las", "experiencia", "requisitos", "que"}
_EN = {"the", "and", "with", "for", "you", "experience", "requirements", "our", "will", "of"}


def detect_language(text: str) -> Literal["es", "en"]:
    words = re.findall(r"[a-záéíóúñ]+", (text or "").lower())
    es = sum(w in _ES for w in words)
    en = sum(w in _EN for w in words)
    return "en" if en > es else "es"


def _norm(text: str) -> str:
    return strip_accents(text or "").lower()


# --- Análisis de compatibilidad --------------------------------------------------------------

Status = Literal["cumple", "parcial", "no_cumple"]


class Requirement(BaseModel):
    text: str
    kind: Literal["obligatorio", "deseable"] = "obligatorio"
    category: Literal["habilidad", "idioma", "experiencia", "educacion", "otro"] = "habilidad"
    status: Status = "no_cumple"
    evidence: str = Field("", description="Dato del CV o de la ficha que lo respalda")


class AIRequirements(BaseModel):
    requirements: list[Requirement]
    strengths: list[str] = []
    gaps: list[str] = []


class MatchResult(BaseModel):
    match_pct: int
    requirements: list[Requirement]
    strengths: list[str]
    gaps: list[str]
    language: Literal["es", "en"]
    method: Literal["ia", "palabras_clave"]


def score(requirements: list[Requirement]) -> int:
    if not requirements:
        return 0
    weight = {"obligatorio": 2, "deseable": 1}
    value = {"cumple": 1.0, "parcial": 0.5, "no_cumple": 0.0}
    total = sum(weight[r.kind] for r in requirements)
    got = sum(weight[r.kind] * value[r.status] for r in requirements)
    return round(100 * got / total)


def enforce_facts(req: Requirement, facts: FactSheet) -> Requirement:
    """Corrige con los hechos fijos lo que se puede verificar sin IA: idiomas y años."""
    text = _norm(req.text)
    for canonical, aliases in LANGUAGE_ALIASES.items():
        if any(re.search(rf"\b{a}\b", text) for a in aliases):
            wanted = max(
                (rank for word, rank in _LEVEL_WORDS if re.search(rf"\b{word}\b", text)),
                default=None,
            )
            have = facts.language_level(canonical)
            if have is None:
                status: Status = "no_cumple"
                evidence = "No tienes este idioma registrado"
            elif wanted is None or LEVEL_RANK[have] >= wanted:
                status, evidence = "cumple", f"Tu nivel: {LEVEL_LABEL[have]}"
            elif LEVEL_RANK[have] >= wanted - 1:
                status, evidence = "parcial", f"Tu nivel: {LEVEL_LABEL[have]}"
            else:
                status, evidence = "no_cumple", f"Tu nivel: {LEVEL_LABEL[have]}"
            return req.model_copy(
                update={"category": "idioma", "status": status, "evidence": evidence}
            )
    years = re.search(r"(\d+)\s*\+?\s*(?:anos|years)", text)
    if years:
        wanted_years = int(years.group(1))
        have_years = facts.experience_years()
        for skill in facts.skills:
            if re.search(rf"(?<![a-z0-9]){re.escape(_norm(skill.name))}(?![a-z0-9])", text):
                have_years = skill.years
                break
        if have_years >= wanted_years:
            status = "cumple"
        elif have_years >= wanted_years * 0.7:
            status = "parcial"
        else:
            status = "no_cumple"
        return req.model_copy(
            update={"status": status, "evidence": f"Tienes {have_years:g} años según tu ficha"}
        )
    return req


def keyword_match(job_text: str, facts: FactSheet, cv_text: str) -> MatchResult:
    """Compatibilidad sin IA: tecnologías que pide la vacante frente a las que tienes."""
    job = _norm(job_text)
    mine = _norm(cv_text + "\n" + facts.as_text())

    def has(blob: str, term: str) -> bool:
        return re.search(rf"(?<![a-z0-9+#.]){re.escape(term)}(?![a-z0-9+#])", blob) is not None

    reqs = [
        Requirement(
            text=term,
            kind="obligatorio",
            category="habilidad",
            status="cumple" if has(mine, term) else "no_cumple",
        )
        for term in TECH_TERMS
        if has(job, term)
    ]
    lang_lines = [
        line.strip()
        for line in re.split(r"[\n.;•]", job_text)
        if any(
            re.search(rf"\b{a}\b", _norm(line)) for als in LANGUAGE_ALIASES.values() for a in als
        )
    ]
    for line in lang_lines[:3]:
        reqs.append(enforce_facts(Requirement(text=line[:200], category="idioma"), facts))
    return MatchResult(
        match_pct=score(reqs),
        requirements=reqs,
        strengths=[r.text for r in reqs if r.status == "cumple"][:8],
        gaps=[r.text for r in reqs if r.status != "cumple"][:8],
        language=detect_language(job_text),
        method="palabras_clave",
    )


SYSTEM_MATCH = """Eres un reclutador técnico. Lees una vacante y la comparas con la ficha de
hechos y el CV de una persona. Extrae los requisitos reales (máximo 15), marca si son
obligatorios o deseables y evalúa cada uno: cumple, parcial o no_cumple. La evidencia debe
salir del CV o de la ficha; si no hay evidencia, es no_cumple. Nunca supongas habilidades."""


def ai_match(provider: Provider, job_text: str, facts: FactSheet, cv_text: str) -> MatchResult:
    prompt = f"""VACANTE:
{job_text[:8000]}

FICHA DE HECHOS:
{facts.as_text()}

CV:
{cv_text[:8000]}"""
    result = generate(provider, SYSTEM_MATCH, prompt, AIRequirements)
    reqs = [enforce_facts(r, facts) for r in result.requirements]
    return MatchResult(
        match_pct=score(reqs),
        requirements=reqs,
        strengths=result.strengths[:8],
        gaps=result.gaps[:8],
        language=detect_language(job_text),
        method="ia",
    )


# --- CV adaptado ------------------------------------------------------------------------------


class ExperienceBullets(BaseModel):
    index: int = Field(description="Posición del empleo en la ficha de hechos, desde 0")
    bullets: list[str]


class AITailoredCv(BaseModel):
    headline: str
    summary: str
    skills: list[str]
    experiences: list[ExperienceBullets]


class CvExperience(BaseModel):
    company: str
    title: str
    start: str
    end: str | None
    bullets: list[str]


class TailoredCv(BaseModel):
    language: Literal["es", "en"]
    headline: str
    summary: str
    skills: list[str]
    experiences: list[CvExperience]
    education: list[str]
    certifications: list[str]
    languages: list[str]
    blocked: list[str] = []


SYSTEM_CV = """Eres experto en CV para sistemas ATS. Adaptas el CV base de una persona a una
vacante concreta.

Reglas que nunca rompes:
- Usa solo información del CV base y de la ficha de hechos. No agregues tecnologías,
  empresas, cargos, títulos, certificaciones, cifras ni años que no estén ahí.
- No subas el nivel de ningún idioma ni habilidad. Si la vacante pide más, no lo menciones.
- Puedes reordenar, resumir, elegir qué destacar y usar el mismo término exacto que usa la
  vacante cuando la persona sí tiene esa habilidad (por ejemplo "Power BI").
- Viñetas con verbo fuerte en pasado y fórmula XYZ. Si falta una cifra escribe [¿cifra?].
- Máximo 5 viñetas por empleo, las más relevantes para la vacante primero.
- Escribe en el idioma indicado."""


def tailor_cv(
    provider: Provider,
    job_text: str,
    job_title: str,
    facts: FactSheet,
    cv_text: str,
    match: MatchResult,
) -> TailoredCv:
    lang = match.language
    exps = "\n".join(
        f"[{i}] {e.title} en {e.company} ({e.start} a {e.end or 'actual'})"
        for i, e in enumerate(facts.experiences)
    )
    prompt = f"""IDIOMA DE SALIDA: {"inglés" if lang == "en" else "español"}
CARGO: {job_title}

VACANTE:
{job_text[:6000]}

REQUISITOS QUE CUMPLE: {", ".join(match.strengths) or "ninguno identificado"}

FICHA DE HECHOS:
{facts.as_text()}

EMPLEOS (usa estos índices):
{exps or "sin empleos registrados"}

CV BASE:
{cv_text[:8000]}"""
    raw = generate(provider, SYSTEM_CV, prompt, AITailoredCv)
    return assemble_cv(raw, facts, cv_text, lang)


def assemble_cv(
    raw: AITailoredCv, facts: FactSheet, cv_text: str, lang: Literal["es", "en"]
) -> TailoredCv:
    """Arma el CV final: datos fijos desde la ficha; texto de la IA solo si pasa el validador."""
    blocked: list[str] = []

    def ok(text: str, where: str) -> bool:
        problems = validate(text, facts, cv_text)
        if problems:
            blocked.append(f"{where}: {problems[0].message}")
        return not problems

    headline = raw.headline if ok(raw.headline, "Titular") else ""
    summary = raw.summary if ok(raw.summary, "Resumen") else ""
    known = {_norm(s.name) for s in facts.skills}
    cv_norm = _norm(cv_text)
    skills = []
    for s in raw.skills:
        if _norm(s) in known or (_norm(s) in cv_norm and ok(s, "Habilidad")):
            skills.append(s)
        elif _norm(s) not in known:
            blocked.append(f'Habilidad "{s}" no está en tu ficha ni en tu CV')
    by_index = {e.index: e.bullets for e in raw.experiences}
    experiences = []
    for i, fact in enumerate(facts.experiences):
        bullets = [b for b in by_index.get(i, [])[:5] if ok(b, fact.company)]
        experiences.append(
            CvExperience(
                company=fact.company,
                title=fact.title,
                start=fact.start,
                end=fact.end,
                bullets=bullets,
            )
        )
    present = "Present" if lang == "en" else "Actual"
    experiences.sort(key=lambda e: (e.end or "9999-99", e.start), reverse=True)
    for e in experiences:
        e.end = e.end or present
    return TailoredCv(
        language=lang,
        headline=headline,
        summary=summary,
        skills=list(dict.fromkeys(skills)),
        experiences=experiences,
        education=[
            ", ".join(p for p in (ed.degree, ed.field, ed.institution, str(ed.end_year or "")) if p)
            for ed in facts.education
        ],
        certifications=[
            ", ".join(p for p in (c.name, c.issuer, str(c.year or "")) if p)
            for c in facts.certifications
        ],
        languages=[f"{lang_.language}: {LEVEL_LABEL[lang_.level]}" for lang_ in facts.languages],
        blocked=blocked,
    )


# --- Carta de presentación --------------------------------------------------------------------


class AILetter(BaseModel):
    paragraphs: list[str] = Field(description="3 o 4 párrafos, sin saludo ni firma")


class CoverLetter(BaseModel):
    language: Literal["es", "en"]
    greeting: str
    paragraphs: list[str]
    closing: str
    blocked: list[str] = []


SYSTEM_LETTER = """Escribes cartas de presentación breves (menos de 250 palabras), concretas y
sin clichés. Conecta 2 o 3 logros reales del CV con lo que pide la vacante y explica por qué
esa empresa. Mismas reglas: no inventes datos, cifras, tecnologías ni niveles de idioma; si
falta una cifra escribe [¿cifra?]. Escribe en el idioma indicado."""


def write_letter(
    provider: Provider,
    job_text: str,
    job_title: str,
    company: str,
    full_name: str,
    facts: FactSheet,
    cv_text: str,
    match: MatchResult,
) -> CoverLetter:
    lang = match.language
    prompt = f"""IDIOMA DE SALIDA: {"inglés" if lang == "en" else "español"}
CARGO: {job_title}
EMPRESA: {company}

VACANTE:
{job_text[:6000]}

FORTALEZAS FRENTE A LA VACANTE: {", ".join(match.strengths) or "-"}

FICHA DE HECHOS:
{facts.as_text()}

CV BASE:
{cv_text[:8000]}"""
    letter = generate(provider, SYSTEM_LETTER, prompt, AILetter)
    paragraphs, blocked = _validated_paragraphs(provider, letter.paragraphs, facts, cv_text, prompt)
    if lang == "en":
        greeting, closing = f"Dear {company} hiring team,", f"Best regards,\n{full_name}".strip()
    else:
        greeting = f"Estimado equipo de selección de {company}:"
        closing = f"Cordialmente,\n{full_name}".strip()
    return CoverLetter(
        language=lang, greeting=greeting, paragraphs=paragraphs, closing=closing, blocked=blocked
    )


def _validated_paragraphs(
    provider: Provider, paragraphs: list[str], facts: FactSheet, cv_text: str, prompt: str
) -> tuple[list[str], list[str]]:
    problems = {i: validate(p, facts, cv_text) for i, p in enumerate(paragraphs)}
    bad = {i: v for i, v in problems.items() if v}
    if bad:
        listing = "; ".join(v[0].message for v in bad.values())
        retry = f"{prompt}\n\nTu carta anterior tenía datos sin respaldo: {listing}. Reescríbela."
        with contextlib.suppress(AIError):
            paragraphs = generate(provider, SYSTEM_LETTER, retry, AILetter).paragraphs
    kept, blocked = [], []
    for p in paragraphs:
        v = validate(p, facts, cv_text)
        if v:
            blocked.append(v[0].message)
        else:
            kept.append(p)
    return kept, blocked


def cv_as_text(cv: TailoredCv, full_name: str, contact: str) -> str:
    """Versión en texto plano del CV adaptado (para copiar en formularios ATS)."""
    en = cv.language == "en"
    lines = [full_name, contact, cv.headline, "", cv.summary, ""]
    lines.append("EXPERIENCE" if en else "EXPERIENCIA")
    for e in cv.experiences:
        lines.append(f"{e.title} | {e.company} | {e.start} - {e.end}")
        lines += [f"• {b}" for b in e.bullets]
        lines.append("")
    if cv.skills:
        lines += ["SKILLS" if en else "HABILIDADES", ", ".join(cv.skills), ""]
    if cv.education:
        lines += ["EDUCATION" if en else "EDUCACIÓN", *cv.education, ""]
    if cv.certifications:
        lines += ["CERTIFICATIONS" if en else "CERTIFICACIONES", *cv.certifications, ""]
    if cv.languages:
        lines += ["LANGUAGES" if en else "IDIOMAS", *cv.languages]
    return "\n".join(line for line in lines if line is not None).strip()


__all__ = [
    "CoverLetter",
    "MatchResult",
    "TailoredCv",
    "ai_match",
    "cv_as_text",
    "detect_language",
    "keyword_match",
    "normalize_language",
    "tailor_cv",
    "write_letter",
]
