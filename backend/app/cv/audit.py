"""Calificación de un CV: reglas deterministas + revisión por viñeta con IA."""

import re
from dataclasses import asdict, dataclass, field
from typing import Literal

from pydantic import BaseModel, Field

from app.ai import AIError, Provider, generate
from app.connectors.base import strip_accents
from app.cv.facts import FactSheet
from app.cv.validator import validate

# --- Vocabulario -------------------------------------------------------------------------

STRONG_VERBS = {
    # español
    "lidere",
    "lidero",
    "liderar",
    "dirigi",
    "cree",
    "creo",
    "disene",
    "desarrolle",
    "implemente",
    "automatice",
    "optimice",
    "reduje",
    "aumente",
    "incremente",
    "mejore",
    "construi",
    "lance",
    "migre",
    "negocie",
    "logre",
    "genere",
    "ahorre",
    "acelere",
    "transforme",
    "estandarice",
    "analice",
    "modele",
    "integre",
    "escale",
    "coordine",
    "capacite",
    "entregue",
    "redisene",
    "desplegue",
    "programe",
    "elabore",
    "estableci",
    "impulse",
    "simplifique",
    "consolide",
    "identifique",
    "resolvi",
    "documente",
    "visualice",
    "pronostique",
    "depure",
    "monitoree",
    # inglés
    "led",
    "built",
    "designed",
    "developed",
    "implemented",
    "automated",
    "optimized",
    "reduced",
    "increased",
    "improved",
    "launched",
    "migrated",
    "delivered",
    "created",
    "scaled",
    "streamlined",
    "analyzed",
    "modeled",
    "integrated",
    "deployed",
    "saved",
    "drove",
    "owned",
    "architected",
    "engineered",
    "accelerated",
    "established",
    "resolved",
    "spearheaded",
}

WEAK_PHRASES = (
    "responsable de",
    "encargado de",
    "encargada de",
    "apoyo en",
    "apoye en",
    "participe en",
    "ayude a",
    "ayude en",
    "funciones:",
    "tareas:",
    "colabore en",
    "estuve a cargo",
    "responsible for",
    "duties included",
    "helped with",
    "worked on",
    "assisted with",
)

CLICHES = (
    "proactivo",
    "proactiva",
    "trabajo en equipo",
    "orientado a resultados",
    "orientada a resultados",
    "busco una oportunidad",
    "busco oportunidad",
    "aprendizaje rapido",
    "facilidad de aprendizaje",
    "persona responsable",
    "team player",
    "hard worker",
    "excelentes relaciones interpersonales",
)

PERSONAL_DATA = {
    "edad": r"\bedad\b|\b\d{2}\s*anos de edad\b",
    "estado civil": r"\bestado civil\b|\bsoltero\b|\bsoltera\b|\bcasado\b|\bcasada\b",
    "fecha de nacimiento": r"\bfecha de nacimiento\b|\bnacido el\b|\bnacida el\b",
    "documento de identidad": r"\bc\.?\s?c\.?\s*\d{6,}|\bcedula\b|\bdni\b|\bpasaporte\b",
    "religión o política": r"\breligion\b|\bcatolic[oa]\b|\bpartido politico\b",
    "foto": r"\bfoto\b|\bfotografia\b",
}

SECTIONS = {
    "experiencia": ("experiencia", "experience", "historial laboral"),
    "educación": ("educacion", "formacion", "education", "estudios"),
    "habilidades": ("habilidades", "skills", "competencias", "conocimientos", "tecnologias"),
    "idiomas": ("idiomas", "languages"),
}

BULLET_RE = re.compile(r"^\s*(?:[•●▪◦‣\-\*–·]|\d+[.)])\s+(.*\S)")
METRIC_RE = re.compile(r"\d|%|\$|\bx\d|\bmillones\b|\bmil\b|\bmillion\b|\bthousand\b")
XYZ_RE = re.compile(
    r"\b(mediante|gracias a|a traves de|al |usando|utilizando|con el fin|by|through|using)\b"
)


def _norm(text: str) -> str:
    return strip_accents(text or "").lower()


def extract_bullets(text: str) -> list[str]:
    """Viñetas del CV. Si el PDF no conservó viñetas, usa líneas largas que parecen logros."""
    bullets = [m.group(1).strip() for line in text.splitlines() if (m := BULLET_RE.match(line))]
    if bullets:
        return bullets
    return [
        line.strip()
        for line in text.splitlines()
        if len(line.split()) >= 7 and not line.strip().endswith(":")
    ]


def _first_word(bullet: str) -> str:
    words = re.findall(r"[a-záéíóúñü]+", _norm(bullet))
    return words[0] if words else ""


# --- Resultado ---------------------------------------------------------------------------


@dataclass
class Criterion:
    key: str
    label: str
    weight: int
    score: int
    detail: str


@dataclass
class RedFlag:
    severity: Literal["alta", "media", "baja"]
    message: str
    fix: str
    excerpt: str = ""


@dataclass
class RuleAudit:
    score: int
    criteria: list[Criterion]
    red_flags: list[RedFlag]
    bullets: list[str]
    missing_keywords: list[str]
    stats: dict[str, float] = field(default_factory=dict)

    def as_dict(self) -> dict:
        return asdict(self)


def rule_audit(text: str, facts: FactSheet, keywords: list[str]) -> RuleAudit:
    norm = _norm(text)
    words = len(text.split())
    bullets = extract_bullets(text)
    n = max(1, len(bullets))
    flags: list[RedFlag] = []

    # 1. Lectura ATS: secciones y contacto
    missing_sections = [
        name for name, aliases in SECTIONS.items() if not any(a in norm for a in aliases)
    ]
    has_email = re.search(r"[\w.+-]+@[\w-]+\.[\w.]+", text) is not None
    has_phone = re.search(r"\+?\d[\d\s().-]{7,}\d", text) is not None
    ats_score = 100 - 15 * len(missing_sections) - (20 if not has_email else 0)
    ats_score -= 10 if not has_phone else 0
    ats_detail = (
        "Secciones completas"
        if not missing_sections
        else ("Faltan secciones: " + ", ".join(missing_sections))
    )
    if not has_email:
        flags.append(RedFlag("alta", "No encontré un correo de contacto", "Agrega tu correo"))

    # 2. Palabras clave
    wanted = [k for k in dict.fromkeys(k.strip() for k in keywords) if k]
    present = [k for k in wanted if _norm(k) in norm]
    missing = [k for k in wanted if k not in present]
    kw_score = round(100 * len(present) / len(wanted)) if wanted else 50
    kw_detail = (
        f"{len(present)} de {len(wanted)} palabras clave de tu búsqueda aparecen en el CV"
        if wanted
        else "Define palabras clave en tu perfil para medir este criterio"
    )

    # 3. Logros medibles
    with_metric = [b for b in bullets if METRIC_RE.search(_norm(b))]
    metric_ratio = len(with_metric) / n
    ach_score = round(min(1.0, metric_ratio / 0.6) * 100)

    # 4. Verbos fuertes y frases débiles
    strong = [b for b in bullets if _first_word(b) in STRONG_VERBS]
    weak = [b for b in bullets if any(p in _norm(b) for p in WEAK_PHRASES)]
    verb_ratio = len(strong) / n
    verb_score = max(0, round(min(1.0, verb_ratio / 0.7) * 100) - 10 * len(weak))
    for b in weak[:5]:
        flags.append(
            RedFlag(
                "media",
                "Describe funciones en vez de logros",
                "Empieza con un verbo de acción y di qué resultado lograste",
                b[:160],
            )
        )

    # 5. Fórmula XYZ: resultado medible + cómo se logró
    xyz = [b for b in with_metric if XYZ_RE.search(_norm(b))]
    xyz_score = round(min(1.0, (len(xyz) / n) / 0.5) * 100)

    # 6. Longitud y claridad
    long_bullets = [b for b in bullets if len(b.split()) > 35]
    if words > 1100:
        length_score = 40
        flags.append(
            RedFlag("media", "El CV parece tener más de 2 páginas", "Resume a 1 o 2 páginas")
        )
    elif words < 200:
        length_score = 50
        flags.append(RedFlag("media", "El CV es muy corto", "Agrega logros concretos"))
    else:
        length_score = 100
    length_score = max(0, length_score - 5 * len(long_bullets))

    # Banderas rojas adicionales
    for label, pattern in PERSONAL_DATA.items():
        m = re.search(pattern, norm)
        if m:
            flags.append(
                RedFlag(
                    "media",
                    f"Incluye datos personales innecesarios ({label})",
                    "Quítalos: no aportan y pueden generar sesgos",
                    norm[max(0, m.start() - 20) : m.end() + 20].strip(),
                )
            )
    for cliche in CLICHES:
        if cliche in norm:
            flags.append(
                RedFlag(
                    "baja",
                    f'Frase genérica: "{cliche}"',
                    "Reemplázala por un logro que lo demuestre",
                )
            )
    if re.search(r"\b(yo|mi|me)\b", norm):
        flags.append(
            RedFlag(
                "baja", "Usa primera persona", "Escribe en impersonal: 'Reduje…', no 'Yo reduje…'"
            )
        )
    email = re.search(r"([\w.+-]+)@", text)
    if email and (len(re.findall(r"\d", email.group(1))) >= 4 or "_" in email.group(1)):
        flags.append(
            RedFlag(
                "baja",
                "El correo puede verse poco profesional",
                "Usa nombre.apellido@…",
                email.group(0),
            )
        )
    flags += _gap_flags(facts)

    flag_penalty = sum({"alta": 25, "media": 10, "baja": 4}[f.severity] for f in flags)
    flag_score = max(0, 100 - flag_penalty)

    criteria = [
        Criterion("ats", "Lectura ATS (secciones y contacto)", 15, max(0, ats_score), ats_detail),
        Criterion("keywords", "Palabras clave", 20, kw_score, kw_detail),
        Criterion(
            "achievements",
            "Logros medibles",
            25,
            ach_score,
            f"{len(with_metric)} de {len(bullets)} viñetas tienen una cifra",
        ),
        Criterion(
            "verbs",
            "Verbos de acción",
            15,
            verb_score,
            f"{len(strong)} de {len(bullets)} viñetas empiezan con un verbo fuerte",
        ),
        Criterion(
            "xyz",
            "Fórmula XYZ de Google",
            10,
            xyz_score,
            f"{len(xyz)} viñetas dicen qué lograste, cuánto y cómo",
        ),
        Criterion("length", "Extensión y claridad", 5, length_score, f"{words} palabras"),
        Criterion("red_flags", "Sin banderas rojas", 10, flag_score, f"{len(flags)} encontradas"),
    ]
    total = round(sum(c.score * c.weight for c in criteria) / sum(c.weight for c in criteria))
    return RuleAudit(
        score=total,
        criteria=criteria,
        red_flags=sorted(flags, key=lambda f: ["alta", "media", "baja"].index(f.severity)),
        bullets=bullets,
        missing_keywords=missing,
        stats={"words": words, "bullets": len(bullets), "metric_ratio": round(metric_ratio, 2)},
    )


def _gap_flags(facts: FactSheet) -> list[RedFlag]:
    exps = sorted(facts.experiences, key=lambda e: e.start)
    out: list[RedFlag] = []
    for prev, nxt in zip(exps, exps[1:], strict=False):
        if not prev.end:
            continue
        py, pm = map(int, prev.end.split("-"))
        ny, nm = map(int, nxt.start.split("-"))
        gap = (ny - py) * 12 + (nm - pm) - 1
        if gap >= 6:
            out.append(
                RedFlag(
                    "media",
                    f"Hueco de {gap} meses entre {prev.company} y {nxt.company}",
                    "Explícalo en una línea (estudio, proyecto propio, freelance)",
                )
            )
    return out


# --- Revisión con IA ---------------------------------------------------------------------


class BulletDecision(BaseModel):
    original: str = Field(description="La viñeta tal como está en el CV; vacía si es nueva")
    action: Literal["dejar", "quitar", "reescribir", "agregar"]
    reason: str
    suggestion: str = Field(
        "",
        description="Texto propuesto. Usa [¿cifra?] donde falte un dato que la persona debe dar",
    )


class AIReview(BaseModel):
    summary: str = Field(description="Diagnóstico general en 2 o 3 frases")
    bullets: list[BulletDecision]
    extra_red_flags: list[str] = []


class ReviewedBullet(BulletDecision):
    blocked: list[str] = []


class CheckedReview(BaseModel):
    summary: str
    bullets: list[ReviewedBullet]
    extra_red_flags: list[str] = []


SYSTEM_REVIEW = """Eres un reclutador técnico senior y experto en CV para sistemas ATS.
Revisas CV de personas que buscan cargos de desarrollo de software y análisis de datos en
Latinoamérica y España. Escribe en el idioma del CV.

Reglas que nunca rompes:
- No inventes datos: ni cifras, ni tecnologías, ni empresas, ni certificaciones, ni años.
- No subas el nivel de un idioma ni de una habilidad por encima de la FICHA DE HECHOS.
- Si un logro necesita una cifra que no está en el CV, escribe [¿cifra?] en su lugar.
- Usa la fórmula XYZ de Google: "Logré X, medido por Y, haciendo Z".
- Empieza cada viñeta con un verbo fuerte en pasado (Automaticé, Reduje, Lideré...).
"""


def ai_review(
    provider: Provider, text: str, facts: FactSheet, rules: RuleAudit, keywords: list[str]
) -> CheckedReview:
    bullets = "\n".join(f"- {b}" for b in rules.bullets[:40])
    flags = "\n".join(f"- {f.message}" for f in rules.red_flags) or "- ninguna"
    prompt = f"""FICHA DE HECHOS (verdad inmutable):
{facts.as_text()}

PALABRAS CLAVE OBJETIVO: {", ".join(keywords) or "no definidas"}

BANDERAS ROJAS YA DETECTADAS:
{flags}

VIÑETAS DEL CV:
{bullets}

CV COMPLETO:
{text[:12000]}

Para cada viñeta decide: dejar, quitar o reescribir, con una razón breve. Si conviene
agregar algo que el CV o la ficha respaldan pero no se ve, usa "agregar". Señala en
extra_red_flags lo que un reclutador vería mal y las reglas no detectaron."""
    review = generate(provider, SYSTEM_REVIEW, prompt, AIReview)
    return check_review(provider, review, text, facts)


def check_review(
    provider: Provider, review: AIReview, text: str, facts: FactSheet
) -> CheckedReview:
    """Valida cada sugerencia; pide una corrección y bloquea lo que siga sin respaldo."""
    checked: list[ReviewedBullet] = []
    to_fix: list[tuple[int, list[str]]] = []
    for i, b in enumerate(review.bullets):
        problems = [v.message for v in validate(b.suggestion, facts, text)] if b.suggestion else []
        checked.append(ReviewedBullet(**b.model_dump(), blocked=problems))
        if problems:
            to_fix.append((i, problems))

    if to_fix:
        listing = "\n".join(
            f"{n + 1}. {checked[i].suggestion}\n   Problemas: {'; '.join(p)}"
            for n, (i, p) in enumerate(to_fix)
        )
        prompt = f"""FICHA DE HECHOS:
{facts.as_text()}

CV ORIGINAL:
{text[:8000]}

Estas sugerencias afirman cosas que no respalda la ficha ni el CV:
{listing}

Reescribe cada una sin esos datos. Donde falte una cifra usa [¿cifra?]. Devuelve la
lista en el mismo orden."""
        try:
            fixed = generate(provider, SYSTEM_REVIEW, prompt, _FixList)
            for (i, _), new_text in zip(to_fix, fixed.suggestions, strict=False):
                problems = [v.message for v in validate(new_text, facts, text)]
                checked[i] = ReviewedBullet(
                    **{**checked[i].model_dump(), "suggestion": new_text, "blocked": problems}
                )
        except AIError:
            pass

    for item in checked:
        if item.blocked:
            item.suggestion = ""
    return CheckedReview(
        summary=review.summary, bullets=checked, extra_red_flags=review.extra_red_flags
    )


class _FixList(BaseModel):
    suggestions: list[str]


# --- Extracción de hechos desde el CV ------------------------------------------------------

SYSTEM_EXTRACT = """Extraes datos verificables de un CV sin interpretar ni completar.
Si un dato no aparece explícito, déjalo vacío. Fechas en formato AAAA-MM. Para idiomas usa
el nivel MCER que el CV indique (A1-C2 o nativo); si dice "intermedio" usa B1, "avanzado" C1.
Para habilidades, años solo si el CV los dice; si no, 0."""


def extract_facts(provider: Provider, text: str) -> FactSheet:
    prompt = f"CV:\n{text[:12000]}\n\nDevuelve la ficha de hechos."
    return generate(provider, SYSTEM_EXTRACT, prompt, FactSheet)
