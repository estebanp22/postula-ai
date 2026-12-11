from app.ai import FakeProvider
from app.cv.facts import FactSheet
from app.cv.tailor import (
    AITailoredCv,
    ExperienceBullets,
    Requirement,
    ai_match,
    assemble_cv,
    cv_as_text,
    detect_language,
    enforce_facts,
    keyword_match,
    score,
    tailor_cv,
    write_letter,
)

FACTS = FactSheet.model_validate(
    {
        "languages": [
            {"language": "Inglés", "level": "B1"},
            {"language": "Español", "level": "nativo"},
        ],
        "experiences": [
            {"company": "Acme", "title": "Analista de datos", "start": "2022-01", "end": None},
            {"company": "Beta", "title": "Practicante", "start": "2020-06", "end": "2021-12"},
        ],
        "education": [{"institution": "UdeA", "degree": "Ingeniería", "field": "Sistemas"}],
        "certifications": [{"name": "PL-300", "issuer": "Microsoft", "year": 2023}],
        "skills": [
            {"name": "SQL", "years": 3, "level": "avanzado"},
            {"name": "Python", "years": 2, "level": "intermedio"},
            {"name": "Power BI", "years": 2, "level": "avanzado"},
        ],
    }
)
CV = "Analista de datos en Acme. Reportes en Power BI y SQL. Automaticé cargas con Python."
JOB_EN = """Data Analyst. We are looking for someone with experience in SQL, Python and Tableau.
Requirements: 3+ years of experience. English C1 is required. You will build dashboards."""


def test_detect_language():
    assert detect_language(JOB_EN) == "en"
    assert detect_language("Buscamos analista con experiencia en SQL para el equipo") == "es"


def test_score_weights_required_over_nice_to_have():
    reqs = [
        Requirement(text="SQL", kind="obligatorio", status="cumple"),
        Requirement(text="Tableau", kind="deseable", status="no_cumple"),
    ]
    assert score(reqs) == 67
    assert score([Requirement(text="Go", status="parcial")]) == 50
    assert score([]) == 0


def test_enforce_facts_overrides_language_claims():
    # La IA dice que cumple C1, pero la ficha dice B1: no cumple.
    req = Requirement(text="English C1", status="cumple", evidence="habla inglés")
    fixed = enforce_facts(req, FACTS)
    assert fixed.status == "no_cumple" and fixed.category == "idioma"
    assert enforce_facts(Requirement(text="Inglés B2"), FACTS).status == "parcial"
    assert enforce_facts(Requirement(text="Inglés intermedio"), FACTS).status == "cumple"
    assert enforce_facts(Requirement(text="Francés básico", status="cumple"), FACTS).status == (
        "no_cumple"
    )


def test_enforce_facts_checks_years_per_skill():
    assert enforce_facts(Requirement(text="5+ years of SQL"), FACTS).status == "no_cumple"
    assert enforce_facts(Requirement(text="3 años de SQL"), FACTS).status == "cumple"
    assert enforce_facts(Requirement(text="4 años de SQL"), FACTS).status == "parcial"
    # Sin habilidad nombrada se usa la experiencia total.
    assert enforce_facts(Requirement(text="2 años de experiencia"), FACTS).status == "cumple"


def test_keyword_match_without_ai():
    result = keyword_match(JOB_EN, FACTS, CV)
    by_text = {r.text: r.status for r in result.requirements}
    assert by_text["sql"] == "cumple" and by_text["python"] == "cumple"
    assert by_text["tableau"] == "no_cumple"
    assert any(r.category == "idioma" and r.status == "no_cumple" for r in result.requirements)
    assert result.method == "palabras_clave" and result.language == "en"
    assert 0 < result.match_pct < 100


def test_ai_match_applies_facts_over_model():
    fake = FakeProvider(
        {
            "requirements": [
                {"text": "SQL", "kind": "obligatorio", "status": "cumple", "evidence": "CV"},
                {"text": "English C1", "kind": "obligatorio", "status": "cumple"},
            ],
            "strengths": ["SQL"],
            "gaps": [],
        }
    )
    result = ai_match(fake, JOB_EN, FACTS, CV)
    assert [r.status for r in result.requirements] == ["cumple", "no_cumple"]
    assert result.match_pct == 50 and result.method == "ia"
    assert "B1" in fake.calls[0][1]  # la ficha va en el prompt


def ai_cv(**kw) -> AITailoredCv:
    base = {
        "headline": "Data Analyst | SQL · Power BI",
        "summary": "Analista de datos con experiencia en SQL y Power BI.",
        "skills": ["SQL", "Power BI"],
        "experiences": [
            ExperienceBullets(
                index=0, bullets=["Automaticé cargas con Python, ahorrando [¿cifra?]"]
            )
        ],
    }
    return AITailoredCv.model_validate({**base, **kw})


def test_assemble_cv_keeps_fixed_data_from_facts():
    cv = assemble_cv(ai_cv(), FACTS, CV, "es")
    assert [e.company for e in cv.experiences] == ["Acme", "Beta"]
    assert cv.experiences[0].end == "Actual" and cv.experiences[0].title == "Analista de datos"
    assert cv.experiences[0].bullets and cv.experiences[1].bullets == []
    assert len(cv.languages) == 2 and cv.languages[0].startswith("Inglés: B1")
    assert cv.certifications == ["PL-300, Microsoft, 2023"]
    assert cv.blocked == []


def test_assemble_cv_blocks_invented_content():
    raw = ai_cv(
        summary="Analista con inglés avanzado C1 y 8 años de experiencia",
        skills=["SQL", "Kubernetes"],
        experiences=[
            ExperienceBullets(index=0, bullets=["Reduje costos 45% con Snowflake", "Usé SQL"]),
            ExperienceBullets(index=7, bullets=["Empleo inventado"]),
        ],
    )
    cv = assemble_cv(raw, FACTS, CV, "en")
    assert cv.summary == ""
    assert cv.skills == ["SQL"]
    assert cv.experiences[0].bullets == ["Usé SQL"]
    assert len(cv.experiences) == 2 and cv.experiences[0].end == "Present"
    assert len(cv.blocked) == 3
    assert any("Kubernetes" in b for b in cv.blocked)


def test_tailor_cv_and_text_version():
    match = keyword_match(JOB_EN, FACTS, CV)
    fake = FakeProvider(ai_cv())
    cv = tailor_cv(fake, JOB_EN, "Data Analyst", FACTS, CV, match)
    assert "IDIOMA DE SALIDA: inglés" in fake.calls[0][1]
    text = cv_as_text(cv, "Ana Pérez", "ana@example.com")
    assert text.startswith("Ana Pérez") and "EXPERIENCE" in text and "• Automaticé" in text


def test_write_letter_retries_and_blocks_unsupported_claims():
    match = keyword_match("Buscamos analista de datos con SQL para el equipo", FACTS, CV)
    fake = FakeProvider(
        {"paragraphs": ["Tengo inglés nativo.", "Trabajo con SQL en Acme."]},
        {"paragraphs": ["Trabajo con SQL en Acme.", "Lideré 37 proyectos."]},
    )
    letter = write_letter(fake, "Analista SQL", "Analista", "Globant", "Ana", FACTS, CV, match)
    assert len(fake.calls) == 2 and "sin respaldo" in fake.calls[1][1]
    assert letter.paragraphs == ["Trabajo con SQL en Acme."]
    assert len(letter.blocked) == 1
    assert letter.greeting.startswith("Estimado equipo") and letter.closing.endswith("Ana")


def test_write_letter_in_english_without_problems():
    match = keyword_match(JOB_EN, FACTS, CV)
    fake = FakeProvider({"paragraphs": ["I build SQL reports at Acme."]})
    letter = write_letter(fake, JOB_EN, "Data Analyst", "Globant", "Ana", FACTS, CV, match)
    assert len(fake.calls) == 1 and letter.blocked == []
    assert letter.greeting == "Dear Globant hiring team,"
