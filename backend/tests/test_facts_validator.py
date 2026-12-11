from datetime import date

import pytest
from pydantic import ValidationError

from app.cv.facts import ExperienceFact, FactSheet
from app.cv.validator import validate

FACTS = FactSheet.model_validate(
    {
        "languages": [
            {"language": "Español", "level": "nativo"},
            {"language": "Inglés", "level": "B1"},
        ],
        "experiences": [
            {"company": "Acme", "title": "Analista de datos", "start": "2022-01", "end": "2023-12"},
            {"company": "Globex", "title": "Analista BI", "start": "2024-01", "end": None},
        ],
        "skills": [
            {"name": "SQL", "years": 3, "level": "avanzado"},
            {"name": "Python", "years": 1, "level": "intermedio"},
            {"name": "Power BI", "years": 2, "level": "avanzado"},
        ],
    }
)
CV = "Analista de datos. Reduje 30% el tiempo de reportes con SQL y Power BI. Python básico."


def kinds(text: str) -> list[str]:
    return [v.kind for v in validate(text, FACTS, CV)]


def test_experience_dates_are_validated():
    with pytest.raises(ValidationError):
        ExperienceFact(company="A", title="B", start="2024-13")
    with pytest.raises(ValidationError):
        ExperienceFact(company="A", title="B", start="2024-05", end="2023-01")


def test_total_experience_counts_overlaps_once():
    sheet = FactSheet.model_validate(
        {
            "experiences": [
                {"company": "A", "title": "x", "start": "2020-01", "end": "2020-12"},
                {"company": "B", "title": "y", "start": "2020-07", "end": "2021-06"},
            ]
        }
    )
    assert sheet.experience_years(date(2026, 1, 1)) == 1.5


def test_language_alias_lookup():
    assert FACTS.language_level("english") == "B1"
    assert FACTS.language_level("Francés") is None


def test_rephrasing_with_known_facts_is_allowed():
    assert kinds("Reduje 30% el tiempo de reportes automatizando consultas SQL en Power BI") == []
    assert kinds("Inglés intermedio (B1)") == []
    assert kinds("Más de 2 años creando tableros en Power BI") == []


@pytest.mark.parametrize(
    "text",
    ["Inglés avanzado", "English: fluent", "Bilingüe español-inglés", "Inglés C1"],
)
def test_inflated_english_is_blocked(text):
    assert "idioma" in kinds(text)


def test_unregistered_language_is_blocked():
    assert "idioma" in kinds("Francés intermedio")


def test_inflated_years_are_blocked():
    assert "experiencia" in kinds("5 años de experiencia en Python")
    assert "experiencia" in kinds("Más de 8 años de experiencia como analista")


def test_new_technology_is_blocked():
    assert "habilidad" in kinds("Desarrollé modelos en Tableau y Snowflake")


def test_invented_number_is_blocked_but_placeholder_is_not():
    assert "cifra" in kinds("Aumenté 45% las ventas con SQL")
    assert kinds("Aumenté [¿cifra?] las ventas con SQL") == []
