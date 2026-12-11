"""Validador de límites: revisa un texto generado contra los hechos fijos.

Bloquea lo que un modelo de lenguaje suele inventar para "encajar" en una vacante:
subir el nivel de un idioma, sumar años de experiencia, agregar tecnologías que la
persona no domina o poner cifras que no aparecen en su CV.
"""

import re
from dataclasses import dataclass

from app.connectors.base import strip_accents
from app.cv.facts import LANGUAGE_ALIASES, LEVEL_LABEL, LEVEL_RANK, FactSheet

PLACEHOLDER = re.compile(r"\[[^\]]*\]")

# Palabras que indican un nivel de idioma, de menor a mayor (rango MCER equivalente).
_LEVEL_WORDS: list[tuple[str, int]] = [
    ("a1", 1),
    ("a2", 2),
    ("basico", 2),
    ("basic", 2),
    ("elemental", 2),
    ("b1", 3),
    ("intermedio", 3),
    ("intermediate", 3),
    ("b2", 4),
    ("intermedio alto", 4),
    ("intermedio-alto", 4),
    ("upper intermediate", 4),
    ("upper-intermediate", 4),
    ("c1", 5),
    ("avanzado", 5),
    ("advanced", 5),
    ("fluido", 5),
    ("fluent", 5),
    ("fluency", 5),
    ("c2", 6),
    ("experto", 6),
    ("expert", 6),
    ("proficient", 6),
    ("bilingue", 6),
    ("bilingual", 6),
    ("dominio", 6),
    ("nativo", 7),
    ("native", 7),
    ("lengua materna", 7),
]

# Tecnologías y herramientas frecuentes en cargos de desarrollo y datos.
TECH_TERMS: tuple[str, ...] = (
    "python",
    "java",
    "javascript",
    "typescript",
    "c#",
    "c++",
    "golang",
    "rust",
    "kotlin",
    "swift",
    "php",
    "ruby",
    "scala",
    "sql",
    "nosql",
    "postgresql",
    "mysql",
    "sql server",
    "oracle",
    "mongodb",
    "redis",
    "elasticsearch",
    "snowflake",
    "bigquery",
    "redshift",
    "databricks",
    "spark",
    "pyspark",
    "hadoop",
    "airflow",
    "dbt",
    "kafka",
    "pandas",
    "numpy",
    "scikit-learn",
    "tensorflow",
    "pytorch",
    "keras",
    "power bi",
    "tableau",
    "looker",
    "qlik",
    "excel",
    "vba",
    "sas",
    "spss",
    "stata",
    "matlab",
    "aws",
    "azure",
    "gcp",
    "google cloud",
    "docker",
    "kubernetes",
    "terraform",
    "ansible",
    "jenkins",
    "github actions",
    "gitlab ci",
    "linux",
    "git",
    "react",
    "angular",
    "vue",
    "svelte",
    "next.js",
    "node.js",
    "nodejs",
    "express.js",
    "nestjs",
    "django",
    "flask",
    "fastapi",
    "spring",
    "spring boot",
    ".net",
    "laravel",
    "rails",
    "graphql",
    "api rest",
    "rest api",
    "microservicios",
    "microservices",
    "html",
    "css",
    "sass",
    "tailwind",
    "figma",
    "jira",
    "scrum",
    "kanban",
    "salesforce",
    "sap",
    "etl",
    "machine learning",
    "deep learning",
    "nlp",
    "llm",
    "selenium",
    "cypress",
    "playwright",
    "jest",
    "pytest",
    "android",
    "ios",
    "flutter",
    "react native",
    "power automate",
    "power apps",
    "dax",
    "m language",
    "alteryx",
    "knime",
    "excel avanzado",
)


@dataclass
class Violation:
    kind: str
    message: str
    excerpt: str = ""


def _norm(text: str) -> str:
    return strip_accents(text or "").lower()


def _has_term(blob: str, term: str) -> bool:
    pattern = r"(?<![a-z0-9+#.])" + re.escape(term) + r"(?![a-z0-9+#])"
    return re.search(pattern, blob) is not None


def _numbers(text: str) -> set[str]:
    found = set()
    for match in re.finditer(r"\d+(?:[.,]\d+)*", text):
        raw = match.group(0)
        found.add(raw.replace(",", "").replace(".", ""))
    return found


def validate(generated: str, facts: FactSheet, source_text: str) -> list[Violation]:
    """Devuelve las afirmaciones de `generated` que no respaldan los hechos ni el CV original.

    `source_text` es lo que la persona escribió (su CV); nunca debe incluir la vacante.
    """
    violations: list[Violation] = []
    clean = PLACEHOLDER.sub(" ", generated)
    text = _norm(clean)
    source = _norm(source_text + "\n" + facts.as_text())

    violations += _check_languages(text, facts)
    violations += _check_years(text, facts)

    for term in TECH_TERMS:
        if _has_term(text, term) and not _has_term(source, term):
            violations.append(
                Violation(
                    "habilidad",
                    f'"{term}" no aparece en tu CV ni en tus hechos fijos',
                    term,
                )
            )

    allowed_numbers = _numbers(source)
    # Los "N años" ya los revisa _check_years contra los hechos.
    without_years = _YEARS_RE.sub(" ", _norm(clean))
    for num in sorted(_numbers(without_years) - allowed_numbers):
        if len(num) == 4 and num.startswith(("19", "20")):
            continue  # un año; las fechas se controlan con los hechos fijos
        violations.append(
            Violation("cifra", f"La cifra {num} no está en tu CV; confírmala antes de usarla", num)
        )
    return violations


def _check_languages(text: str, facts: FactSheet) -> list[Violation]:
    out: list[Violation] = []
    for canonical, aliases in LANGUAGE_ALIASES.items():
        for alias in aliases:
            for match in re.finditer(rf"\b{alias}\b", text):
                window = text[max(0, match.start() - 30) : match.end() + 45]
                claimed = max(
                    (rank for word, rank in _LEVEL_WORDS if re.search(rf"\b{word}\b", window)),
                    default=None,
                )
                fact_level = facts.language_level(canonical)
                excerpt = window.strip()
                if fact_level is None:
                    out.append(
                        Violation(
                            "idioma",
                            f"Mencionas {alias} pero no está en tus idiomas registrados",
                            excerpt,
                        )
                    )
                elif claimed is not None and claimed > LEVEL_RANK[fact_level]:
                    out.append(
                        Violation(
                            "idioma",
                            f"El texto sube tu nivel de {alias}; tu nivel registrado es "
                            f"{LEVEL_LABEL[fact_level]}",
                            excerpt,
                        )
                    )
    return _dedupe(out)


_YEARS_RE = re.compile(r"(\d+(?:[.,]\d+)?)\s*\+?\s*(?:anos|years|yrs)\b")


def _check_years(text: str, facts: FactSheet) -> list[Violation]:
    out: list[Violation] = []
    total = facts.experience_years()
    for match in _YEARS_RE.finditer(text):
        claimed = float(match.group(1).replace(",", "."))
        window = text[max(0, match.start() - 40) : match.end() + 60]
        limit = total
        for skill in facts.skills:
            if _has_term(window, _norm(skill.name)):
                limit = skill.years
                break
        if claimed > limit + 0.5:
            out.append(
                Violation(
                    "experiencia",
                    f"El texto dice {match.group(1)} años; tus hechos respaldan {limit:g}",
                    window.strip(),
                )
            )
    return out


def _dedupe(items: list[Violation]) -> list[Violation]:
    seen: set[tuple[str, str]] = set()
    out = []
    for v in items:
        key = (v.kind, v.message)
        if key not in seen:
            seen.add(key)
            out.append(v)
    return out
