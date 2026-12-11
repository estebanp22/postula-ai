from app.ai import FakeProvider
from app.cv.audit import AIReview, ai_review, extract_bullets, rule_audit
from app.cv.facts import FactSheet

GOOD_CV = """Ana Pérez
ana.perez@example.com · +57 300 123 4567

EXPERIENCIA
Analista de datos, Acme (2022-2024)
• Reduje 30% el tiempo de cierre mensual automatizando reportes mediante SQL y Python.
• Automaticé 12 tableros en Power BI usando modelos DAX, que consultan 40 personas a diario.
• Lideré la migración de 3 bases de datos a PostgreSQL a través de scripts versionados.

EDUCACIÓN
Ingeniería de Sistemas, Universidad Nacional, 2021

HABILIDADES
SQL, Python, Power BI

IDIOMAS
Español nativo, Inglés B1
"""

BAD_CV = """Juan
juanito_2000_1234@mail.com
Estado civil: soltero. Edad: 25 años.
Perfil: persona proactiva con trabajo en equipo, busco una oportunidad para crecer.
EXPERIENCIA
- Responsable de hacer reportes en Excel para el área de ventas de la empresa
- Apoyo en tareas administrativas y otras funciones asignadas por el jefe inmediato
"""

FACTS = FactSheet.model_validate(
    {
        "languages": [
            {"language": "Inglés", "level": "B1"},
            {"language": "Español", "level": "nativo"},
        ],
        "experiences": [
            {"company": "Acme", "title": "Analista", "start": "2019-01", "end": "2019-12"},
            {"company": "Globex", "title": "Analista", "start": "2021-01", "end": None},
        ],
        "skills": [{"name": "SQL", "years": 3}],
    }
)


def test_extract_bullets_supports_symbols():
    assert len(extract_bullets(GOOD_CV)) == 3
    assert extract_bullets("- uno dos tres\n* cuatro cinco") == ["uno dos tres", "cuatro cinco"]


def test_good_cv_scores_higher_than_bad_cv():
    good = rule_audit(GOOD_CV, FactSheet(), ["SQL", "Power BI", "Python"])
    bad = rule_audit(BAD_CV, FactSheet(), ["SQL", "Power BI", "Python"])
    assert good.score >= 80
    assert bad.score < 50
    by_key = {c.key: c for c in good.criteria}
    assert by_key["achievements"].score == 100
    assert by_key["keywords"].score == 100


def test_bad_cv_red_flags():
    audit = rule_audit(BAD_CV, FactSheet(), ["SQL"])
    messages = " | ".join(f.message for f in audit.red_flags)
    assert "datos personales" in messages
    assert "funciones en vez de logros" in messages
    assert "Frase genérica" in messages
    assert "correo" in messages
    assert audit.missing_keywords == ["SQL"]


def test_gap_between_jobs_is_flagged():
    audit = rule_audit(GOOD_CV, FACTS, [])
    assert any("Hueco de 12 meses" in f.message for f in audit.red_flags)


def test_ai_review_blocks_inflated_suggestions_after_one_fix_attempt():
    rules = rule_audit(BAD_CV, FACTS, ["SQL"])
    review = AIReview(
        summary="Faltan logros.",
        bullets=[
            {
                "original": rules.bullets[0],
                "action": "reescribir",
                "reason": "Describe funciones",
                "suggestion": "Automaticé [¿cifra?] reportes de ventas en Excel",
            },
            {
                "original": rules.bullets[1],
                "action": "reescribir",
                "reason": "Vago",
                "suggestion": "Lideré equipo con inglés avanzado y Tableau",
            },
        ],
    )
    fake = FakeProvider(review, {"suggestions": ["Coordiné tareas en inglés fluido"]})
    checked = ai_review(fake, BAD_CV, FACTS, rules, ["SQL"])
    assert checked.bullets[0].blocked == [] and checked.bullets[0].suggestion
    assert checked.bullets[1].blocked and checked.bullets[1].suggestion == ""
    assert len(fake.calls) == 2


def test_ai_review_accepts_fixed_suggestion():
    rules = rule_audit(BAD_CV, FACTS, [])
    review = AIReview(
        summary="ok",
        bullets=[
            {
                "original": "x",
                "action": "reescribir",
                "reason": "r",
                "suggestion": "Reduje 50% errores con Snowflake",
            }
        ],
    )
    fake = FakeProvider(review, {"suggestions": ["Reduje [¿cifra?] errores en reportes de Excel"]})
    checked = ai_review(fake, BAD_CV, FACTS, rules, [])
    assert checked.bullets[0].blocked == []
    assert "[¿cifra?]" in checked.bullets[0].suggestion
