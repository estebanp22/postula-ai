from app.ai import AIUnavailable
from app.main import app
from app.routers.cv import get_ai
from tests.conftest import register
from tests.test_api import add_job
from tests.test_api_cv import FACTS, fake_ai, no_ai, upload  # noqa: F401

JOB_DESC = "Buscamos analista con SQL, Python y Tableau. Inglés B2 requerido para el equipo."

AI_MATCH = {
    "requirements": [
        {"text": "SQL", "kind": "obligatorio", "status": "cumple", "evidence": "CV"},
        {"text": "Inglés B2", "kind": "obligatorio", "status": "cumple"},
        {"text": "Tableau", "kind": "deseable", "status": "no_cumple"},
    ],
    "strengths": ["SQL"],
    "gaps": ["Tableau"],
}
AI_CV = {
    "headline": "Analista de datos | SQL",
    "summary": "Analista con SQL e inglés C1",  # inglés inflado: se bloquea
    "skills": ["SQL", "Tableau"],  # Tableau no está en la ficha ni el CV
    "experiences": [{"index": 0, "bullets": ["Optimicé consultas SQL, reduciendo [¿cifra?]"]}],
}
AI_LETTER = {"paragraphs": ["Trabajo con SQL como analista.", "Me interesa Acme."]}


def test_analysis_without_ai_uses_keywords(client, auth, db, no_ai):  # noqa: F811
    client.put("/api/facts", json=FACTS, headers=auth)
    upload(client, auth)
    job = add_job(db, description=JOB_DESC)
    resp = client.post(f"/api/jobs/{job.id}/analysis", headers=auth)
    assert resp.status_code == 201, resp.text
    data = resp.json()
    assert data["method"] == "palabras_clave" and "palabras clave" in data["ai_error"]
    statuses = {r["text"]: r["status"] for r in data["requirements"]}
    assert statuses["sql"] == "cumple" and statuses["tableau"] == "no_cumple"
    assert any(r["category"] == "idioma" and r["status"] == "parcial" for r in data["requirements"])
    latest = client.get(f"/api/jobs/{job.id}/analysis", headers=auth).json()
    assert latest["id"] == data["id"] and latest["match_pct"] == data["match_pct"]


def test_analysis_with_ai_keeps_language_facts(client, auth, db, fake_ai):  # noqa: F811
    client.put("/api/facts", json=FACTS, headers=auth)
    job = add_job(db, description=JOB_DESC)
    fake_ai.responses.append(AI_MATCH)
    data = client.post(f"/api/jobs/{job.id}/analysis", headers=auth).json()
    assert data["method"] == "ia" and data["ai_error"] == ""
    lang = next(r for r in data["requirements"] if r["category"] == "idioma")
    assert lang["status"] == "parcial"  # ficha B1 frente a B2, no "cumple" como dijo la IA
    assert data["match_pct"] == 60


def test_analysis_falls_back_when_ai_fails(client, auth, db):
    class Broken:
        name = "roto"

        def chat(self, system, prompt, schema):
            raise AIUnavailable("Ollama no responde")

    app.dependency_overrides[get_ai] = lambda: Broken()
    try:
        job = add_job(db, description=JOB_DESC)
        data = client.post(f"/api/jobs/{job.id}/analysis", headers=auth).json()
    finally:
        app.dependency_overrides.pop(get_ai, None)
    assert data["method"] == "palabras_clave" and "Ollama no responde" in data["ai_error"]


def test_analysis_is_private_per_user(client, auth, db, no_ai):  # noqa: F811
    job = add_job(db, description=JOB_DESC)
    client.post(f"/api/jobs/{job.id}/analysis", headers=auth)
    other = register(client, "otra@example.com")
    assert client.get(f"/api/jobs/{job.id}/analysis", headers=other).json() is None
    assert client.get("/api/jobs/999/analysis", headers=auth).status_code == 404


def test_documents_require_cv_facts_and_ai(client, auth, db, no_ai):  # noqa: F811
    job = add_job(db, description=JOB_DESC)
    url = f"/api/jobs/{job.id}/documents"
    assert client.post(url, headers=auth).status_code == 409  # sin CV
    upload(client, auth)
    resp = client.post(url, headers=auth)
    assert resp.status_code == 409 and "Hechos fijos" in resp.json()["detail"]
    client.put("/api/facts", json=FACTS, headers=auth)
    assert client.post(url, headers=auth).status_code == 503  # sin IA
    empty = client.get(url, headers=auth).json()
    assert empty["cv"] is None and empty["letter"] is None


def test_generate_documents_blocks_invented_content(client, auth, db, fake_ai):  # noqa: F811
    client.put("/api/facts", json=FACTS, headers=auth)
    upload(client, auth, "Analista en Acme. Consultas SQL. Ingles intermedio. Tel +57 300 123 4567")
    job = add_job(db, company="Acme", description=JOB_DESC)
    fake_ai.responses += [AI_MATCH, AI_CV, AI_LETTER]
    resp = client.post(f"/api/jobs/{job.id}/documents", headers=auth)
    assert resp.status_code == 201, resp.text
    data = resp.json()
    cv = data["cv"]
    assert cv["summary"] == "" and cv["skills"] == ["SQL"]
    assert cv["experiences"][0]["company"] == "Acme" and cv["experiences"][0]["end"] == "Actual"
    assert len(cv["blocked"]) == 2
    assert cv["languages"][0].startswith("Inglés: B1")
    assert data["letter"]["greeting"].endswith("Acme:")
    assert data["letter"]["paragraphs"] == AI_LETTER["paragraphs"]
    assert "+57 300 123 4567" in data["contact"] and "EXPERIENCIA" in data["cv_text"]
    # La vacante nunca entra como fuente válida al validador: el prompt del CV la trae aparte.
    assert len(fake_ai.calls) == 3
    again = client.get(f"/api/jobs/{job.id}/documents", headers=auth).json()
    assert again["cv"] == cv and again["created_at"] == data["created_at"]


def test_generate_documents_reports_ai_failure(client, auth, db, fake_ai):  # noqa: F811
    client.put("/api/facts", json=FACTS, headers=auth)
    upload(client, auth)
    job = add_job(db, description=JOB_DESC)
    fake_ai.responses += [AI_MATCH]  # luego se queda sin respuestas
    resp = client.post(f"/api/jobs/{job.id}/documents", headers=auth)
    assert resp.status_code == 503
