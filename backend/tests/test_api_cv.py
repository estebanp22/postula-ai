import pytest

from app.ai import FakeProvider
from app.main import app
from app.routers.cv import get_ai
from tests.test_api import make_pdf

FACTS = {
    "languages": [{"language": "Inglés", "level": "B1"}],
    "experiences": [{"company": "Acme", "title": "Analista", "start": "2022-01", "end": None}],
    "education": [],
    "certifications": [],
    "skills": [{"name": "SQL", "years": 2, "level": "avanzado"}],
}


@pytest.fixture
def fake_ai():
    fake = FakeProvider()
    app.dependency_overrides[get_ai] = lambda: fake
    yield fake
    app.dependency_overrides.pop(get_ai, None)


@pytest.fixture
def no_ai():
    app.dependency_overrides[get_ai] = lambda: None
    yield
    app.dependency_overrides.pop(get_ai, None)


def upload(client, auth, text="Analista con SQL e Ingles intermedio"):
    resp = client.post(
        "/api/resumes",
        headers=auth,
        files={"file": ("cv.pdf", make_pdf(text), "application/pdf")},
    )
    assert resp.status_code == 201, resp.text
    return resp.json()["id"]


def test_facts_roundtrip(client, auth):
    empty = client.get("/api/facts", headers=auth).json()
    assert empty["languages"] == [] and empty["updated_at"] is None
    saved = client.put("/api/facts", json=FACTS, headers=auth)
    assert saved.status_code == 200
    assert saved.json()["total_experience_years"] > 0
    assert client.get("/api/facts", headers=auth).json()["languages"][0]["level"] == "B1"


def test_facts_reject_invalid_level_and_dates(client, auth):
    bad = {**FACTS, "languages": [{"language": "Inglés", "level": "experto"}]}
    assert client.put("/api/facts", json=bad, headers=auth).status_code == 422
    bad = {**FACTS, "experiences": [{"company": "A", "title": "B", "start": "2024"}]}
    assert client.put("/api/facts", json=bad, headers=auth).status_code == 422


def test_check_text_against_facts(client, auth):
    client.put("/api/facts", json=FACTS, headers=auth)
    resp = client.post("/api/facts/check", json={"text": "Inglés avanzado"}, headers=auth)
    assert [v["kind"] for v in resp.json()] == ["idioma"]


def test_audit_without_ai_returns_rules(client, auth, no_ai):
    rid = upload(client, auth)
    resp = client.post(f"/api/resumes/{rid}/audit", headers=auth)
    assert resp.status_code == 201
    data = resp.json()
    assert 0 <= data["score"] <= 100
    assert data["ai_review"] is None and "no está disponible" in data["ai_error"]
    latest = client.get(f"/api/resumes/{rid}/audits/latest", headers=auth).json()
    assert latest["id"] == data["id"]


def test_audit_with_ai_blocks_language_inflation(client, auth, fake_ai):
    client.put("/api/facts", json=FACTS, headers=auth)
    rid = upload(client, auth)
    fake_ai.responses += [
        {
            "summary": "Bien",
            "bullets": [
                {
                    "original": "Ingles intermedio",
                    "action": "reescribir",
                    "reason": "Encajar",
                    "suggestion": "Inglés avanzado (C1)",
                }
            ],
            "extra_red_flags": [],
        },
        {"suggestions": ["Inglés C1"]},
    ]
    data = client.post(f"/api/resumes/{rid}/audit", headers=auth).json()
    bullet = data["ai_review"]["bullets"][0]
    assert bullet["suggestion"] == ""
    assert "B1" in bullet["blocked"][0]


def test_extract_facts_suggests_without_saving(client, auth, fake_ai):
    rid = upload(client, auth)
    fake_ai.responses.append(FACTS)
    resp = client.post(f"/api/resumes/{rid}/extract-facts", headers=auth)
    assert resp.status_code == 200
    assert resp.json()["skills"][0]["name"] == "SQL"
    assert client.get("/api/facts", headers=auth).json()["skills"] == []


def test_extract_facts_without_ai(client, auth, no_ai):
    rid = upload(client, auth)
    assert client.post(f"/api/resumes/{rid}/extract-facts", headers=auth).status_code == 503


def test_audit_is_private(client, auth, no_ai):
    from tests.conftest import register

    rid = upload(client, auth)
    other = register(client, "otra@example.com")
    assert client.post(f"/api/resumes/{rid}/audit", headers=other).status_code == 404
