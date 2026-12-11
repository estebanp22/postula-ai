from app.connectors.base import dedupe_hash
from app.models import Job
from tests.conftest import register


def make_pdf(text: str) -> bytes:
    """Construye un PDF válido de una página con el texto dado."""
    stream = f"BT /F1 12 Tf 10 50 Td ({text}) Tj ET".encode()
    objects = [
        b"<</Type/Catalog/Pages 2 0 R>>",
        b"<</Type/Pages/Kids[3 0 R]/Count 1>>",
        b"<</Type/Page/Parent 2 0 R/MediaBox[0 0 300 100]/Contents 4 0 R"
        b"/Resources<</Font<</F1 5 0 R>>>>>>",
        b"<</Length %d>>stream\n" % len(stream) + stream + b"\nendstream",
        b"<</Type/Font/Subtype/Type1/BaseFont/Helvetica>>",
    ]
    out = b"%PDF-1.4\n"
    offsets = []
    for i, obj in enumerate(objects, start=1):
        offsets.append(len(out))
        out += b"%d 0 obj\n" % i + obj + b"\nendobj\n"
    xref = len(out)
    out += b"xref\n0 %d\n0000000000 65535 f \n" % (len(objects) + 1)
    out += b"".join(b"%010d 00000 n \n" % o for o in offsets)
    out += b"trailer<</Size %d/Root 1 0 R>>\nstartxref\n%d\n%%%%EOF" % (len(objects) + 1, xref)
    return out


MINI_PDF = make_pdf("Ana Analista SQL")


def add_job(db, title="Data Analyst", company="Acme", source="lever", ext="1", **kw):
    job = Job(
        source=source,
        external_id=ext,
        title=title,
        company_name=company,
        url=f"https://example.com/{ext}",
        dedupe_hash=dedupe_hash(company, title),
        **kw,
    )
    db.add(job)
    db.commit()
    return job


# --- auth ---
def test_register_login_me(client):
    headers = register(client, "Ana@Example.com")
    assert client.get("/api/auth/me", headers=headers).json()["email"] == "ana@example.com"
    ok = client.post(
        "/api/auth/login", json={"email": "ana@example.com", "password": "clave-segura-1"}
    )
    assert ok.status_code == 200
    bad = client.post(
        "/api/auth/login", json={"email": "ana@example.com", "password": "otra-clave-9"}
    )
    assert bad.status_code == 401


def test_register_duplicate_and_short_password(client):
    register(client)
    dup = client.post(
        "/api/auth/register", json={"email": "ana@example.com", "password": "clave-segura-1"}
    )
    assert dup.status_code == 409
    short = client.post("/api/auth/register", json={"email": "b@example.com", "password": "123"})
    assert short.status_code == 422


def test_requires_token(client):
    assert client.get("/api/jobs").status_code == 401
    assert client.get("/api/jobs", headers={"Authorization": "Bearer basura"}).status_code == 401


# --- perfil ---
def test_profile_roundtrip_cleans_lists(client, auth):
    body = {
        "full_name": "Ana",
        "headline": "Analista de datos",
        "years_experience": 3,
        "skills": ["SQL", "sql", " Python "],
        "search_keywords": ["analista de datos"],
        "target_countries": ["co", "es"],
        "remote_only": True,
        "match_threshold": 70,
    }
    resp = client.put("/api/profile", json=body, headers=auth)
    assert resp.status_code == 200
    data = client.get("/api/profile", headers=auth).json()
    assert data["skills"] == ["SQL", "Python"]
    assert data["target_countries"] == ["CO", "ES"]
    assert data["match_threshold"] == 70


def test_resume_upload_extracts_text(client, auth):
    resp = client.post(
        "/api/resumes",
        headers=auth,
        files={"file": ("cv.pdf", MINI_PDF, "application/pdf")},
        data={"name": "CV base"},
    )
    assert resp.status_code == 201, resp.text
    assert "Ana Analista SQL" in resp.json()["raw_text"]
    assert len(client.get("/api/resumes", headers=auth).json()) == 1


def test_resume_rejects_non_pdf(client, auth):
    resp = client.post(
        "/api/resumes", headers=auth, files={"file": ("cv.txt", b"hola", "text/plain")}
    )
    assert resp.status_code == 422


# --- empresas ---
def test_add_company_from_url(client, auth):
    resp = client.post("/api/companies", json={"url": "https://jobs.lever.co/acme"}, headers=auth)
    assert resp.status_code == 201
    assert resp.json() | {"id": 0} == {
        "id": 0,
        "name": "Acme",
        "ats": "lever",
        "slug": "acme",
        "watch": True,
        "auto": False,
    }
    again = client.post("/api/companies", json={"url": "jobs.lever.co/acme/123"}, headers=auth)
    assert again.json()["id"] == resp.json()["id"]
    bad = client.post(
        "/api/companies", json={"url": "https://linkedin.com/company/x"}, headers=auth
    )
    assert bad.status_code == 422


# --- vacantes ---
def test_search_filters(client, auth, db):
    add_job(db, "Data Analyst", "Acme", ext="1", countries=["CO"], remote=True, description="SQL")
    add_job(db, "Backend Python", "Globex", ext="2", countries=["ES"], remote=False)
    add_job(db, "Python Engineer", "Initech", ext="3", countries=["GLOBAL"], remote=True)

    def ids(**params):
        resp = client.get("/api/jobs", params=params, headers=auth)
        assert resp.status_code == 200
        return sorted(j["company_name"] for j in resp.json()["items"])

    assert ids() == ["Acme", "Globex", "Initech"]
    assert ids(q="python") == ["Globex", "Initech"]
    assert ids(q="sql analyst") == ["Acme"]
    assert ids(countries="CO") == ["Acme", "Initech"]
    assert ids(remote="true") == ["Acme", "Initech"]
    assert ids(countries="ES", remote="false") == ["Globex"]


def test_search_pagination(client, auth, db):
    for i in range(5):
        add_job(db, f"Dev {i}", f"Empresa {i}", ext=str(i))
    page = client.get("/api/jobs", params={"page": 2, "page_size": 2}, headers=auth).json()
    assert page["total"] == 5 and len(page["items"]) == 2


def test_manual_job_is_idempotent(client, auth):
    body = {
        "url": "https://www.linkedin.com/jobs/view/123",
        "title": "Analista BI",
        "company_name": "Bancolombia",
        "location": "Medellín, remoto",
    }
    first = client.post("/api/jobs/manual", json=body, headers=auth)
    assert first.status_code == 201
    data = first.json()
    assert data["source"] == "manual" and data["countries"] == ["CO"] and data["remote"]
    second = client.post("/api/jobs/manual", json=body, headers=auth)
    assert second.json()["id"] == data["id"]


def test_sync_rejects_unknown_source(client, auth):
    resp = client.post("/api/jobs/sync", json={"sources": ["linkedin"]}, headers=auth)
    assert resp.status_code == 422


def test_sources_listing(client, auth):
    sources = {s["source"] for s in client.get("/api/jobs/sources", headers=auth).json()}
    assert sources == {
        "greenhouse",
        "lever",
        "ashby",
        "workable",
        "remotive",
        "getonboard",
        "jobicy",
        "himalayas",
        "jooble",
        "magneto",
        "correo",
    }


# --- postulaciones ---
def test_application_lifecycle(client, auth, db):
    job = add_job(db)
    created = client.post("/api/applications", json={"job_id": job.id}, headers=auth)
    assert created.status_code == 201
    app_id = created.json()["id"]
    assert created.json()["status"] == "por_revisar"
    assert (
        client.post("/api/applications", json={"job_id": job.id}, headers=auth).status_code == 409
    )

    sent = client.patch(
        f"/api/applications/{app_id}",
        json={"status": "enviada", "event_note": "Enviada por la web"},
        headers=auth,
    ).json()
    assert sent["status"] == "enviada" and sent["applied_at"]
    interview = client.patch(
        f"/api/applications/{app_id}", json={"status": "entrevista"}, headers=auth
    ).json()
    assert [e["status"] for e in interview["events"]] == ["por_revisar", "enviada", "entrevista"]

    listed = client.get("/api/applications", headers=auth).json()
    assert listed[0]["job"]["title"] == "Data Analyst"
    assert client.delete(f"/api/applications/{app_id}", headers=auth).status_code == 204


def test_applications_are_private(client, auth, db):
    job = add_job(db)
    app_id = client.post("/api/applications", json={"job_id": job.id}, headers=auth).json()["id"]
    other = register(client, "otra@example.com")
    assert client.get(f"/api/applications/{app_id}", headers=other).status_code == 404
    assert client.get("/api/applications", headers=other).json() == []


def test_invalid_status_rejected(client, auth, db):
    job = add_job(db)
    app_id = client.post("/api/applications", json={"job_id": job.id}, headers=auth).json()["id"]
    resp = client.patch(f"/api/applications/{app_id}", json={"status": "volando"}, headers=auth)
    assert resp.status_code == 422
