import httpx
import pytest
from sqlalchemy import select

from app.ai import AIUnavailable, FakeProvider, FallbackProvider
from app.connectors.base import polite_get
from app.cv.facts import FactSheet
from app.cv.fit import Person, person_from, score_job
from app.models import JobFit
from app.services.fit import ensure_fits
from tests.test_api import add_job

FACTS = FactSheet.model_validate(
    {
        "languages": [{"language": "Inglés", "level": "B1"}],
        "experiences": [
            {"company": "Acme", "title": "Analista", "start": "2024-01", "end": "2026-01"}
        ],
        "skills": [{"name": "SQL", "years": 2, "level": "avanzado"}],
    }
)
CV = "Analista de datos. SQL, Power BI, Python y Excel."


@pytest.fixture
def person() -> Person:
    return person_from(["analista de datos", "desarrollador junior"], ["Power BI"], 0, FACTS, CV)


def test_person_from_facts_and_cv(person):
    assert {"sql", "power bi", "python", "excel"} <= person.skills
    assert 2 <= person.years <= 2.1 and person.english == 3


def test_good_fit(person):
    fit = score_job(
        "Analista de Datos Jr",
        "Buscamos analista con SQL y Power BI. 1 año de experiencia. Inglés intermedio.",
        "es",
        person,
    )
    assert fit.score >= 85
    assert fit.reasons[0] == 'El cargo coincide con "analista de datos"'
    assert fit.missing == []


def test_same_area_synonym(person):
    fit = score_job("BI Analyst", "Reporting with Power BI and SQL", "es", person)
    assert 60 <= fit.score < 100 and "área" in fit.reasons[0]


def test_too_senior_is_capped(person):
    fit = score_job(
        "Senior Data Analyst", "8+ years of experience with SQL and Python", "es", person
    )
    assert fit.score <= 35 and any("8 años" in r for r in fit.reasons)


def test_english_gap_is_capped(person):
    fit = score_job("Data Analyst", "SQL. Advanced English C2 required.", "es", person)
    assert fit.score <= 40


def test_job_in_english_assumes_b2(person):
    fit = score_job("Data Analyst", "We use SQL and Power BI every day", "en", person)
    assert any("B2" in r for r in fit.reasons) and fit.score < 100


def test_other_area_is_low(person):
    fit = score_job("Asesor comercial de ventas", "Ventas por teléfono, Excel básico", "es", person)
    assert fit.score <= 25


def test_missing_technologies(person):
    fit = score_job("Desarrollador Junior", "Java, Spring Boot, SQL", "es", person)
    assert set(fit.missing) == {"java", "spring boot"}


def test_basis_changes_with_data(person):
    other = person_from(["analista de datos"], [], 0, FACTS, CV)
    assert person.basis() != other.basis()


def test_ensure_fits_and_api(client, auth, db):
    client.put(
        "/api/profile",
        json={
            **client.get("/api/profile", headers=auth).json(),
            "search_keywords": ["analista de datos"],
        },
        headers=auth,
    )
    client.put("/api/facts", json=FACTS.model_dump(), headers=auth)
    add_job(db, "Analista de datos", "A", ext="1", description="SQL y Power BI")
    add_job(db, "Mesero", "B", ext="2", description="Atención de mesas")
    add_job(db, "Senior Data Analyst", "C", ext="3", description="10+ years SQL")

    resp = client.get("/api/jobs", params={"fits": True, "sort": "encaje"}, headers=auth).json()
    assert [j["title"] for j in resp["items"]] == ["Analista de datos"]
    assert resp["items"][0]["fit"]["score"] >= 60
    everything = client.get("/api/jobs", params={"sort": "encaje"}, headers=auth).json()
    scores = [j["fit"]["score"] for j in everything["items"]]
    assert scores == sorted(scores, reverse=True) and len(scores) == 3
    low = client.get("/api/jobs", params={"min_fit": 0}, headers=auth).json()
    assert low["total"] == 3

    # Cambiar los datos recalcula; sin cambios no se recalcula nada.
    user_id = db.scalar(select(JobFit.user_id))
    assert ensure_fits(db, user_id) == 0
    client.put("/api/facts", json={**FACTS.model_dump(), "experiences": []}, headers=auth)
    assert ensure_fits(db, user_id) == 3


def test_polite_get_waits_on_429():
    calls = []
    waits = []

    def handler(request):
        calls.append(request)
        if len(calls) == 1:
            return httpx.Response(429, headers={"Retry-After": "3"})
        return httpx.Response(200, json={"ok": True})

    with httpx.Client(transport=httpx.MockTransport(handler)) as client:
        resp = polite_get(client, "https://x.test/api", sleep=waits.append)
    assert resp.status_code == 200 and waits == [3.0] and len(calls) == 2


def test_fallback_provider_uses_cloud_when_local_missing():
    class Missing:
        name = "ollama"
        model = "qwen3:8b"

        def chat(self, system, prompt, schema):
            raise AIUnavailable("Ollama no tiene el modelo")

    cloud = FakeProvider('{"ok": 1}')
    cloud.model = "gpt-oss"
    fb = FallbackProvider(Missing(), cloud)
    assert fb.chat("s", "p", {}) == '{"ok": 1}'
    assert fb.name == "fake" and fb.model == "gpt-oss"


def test_pull_model_endpoint(client, auth, monkeypatch):
    import app.ai as ai

    posted = []
    monkeypatch.setattr(
        ai.httpx, "post", lambda *a, **k: posted.append((a, k)) or httpx.Response(200)
    )
    monkeypatch.setattr(ai.httpx, "get", lambda *a, **k: httpx.Response(200, json={"models": []}))
    monkeypatch.setattr(ai.get_settings(), "ai_provider", "ollama")
    resp = client.post("/api/ai/pull", headers=auth)
    assert resp.status_code == 202
    import time

    for _ in range(50):
        if posted:
            break
        time.sleep(0.02)
    (args, kwargs) = posted[0]
    assert args[0].endswith("/api/pull") and kwargs["json"]["stream"] is False
