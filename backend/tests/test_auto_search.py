"""Búsqueda automática: nuevas fuentes, idioma, elegibilidad y empresas descubiertas."""

import httpx
import pytest
import respx
from sqlalchemy import select

from app.config import get_settings
from app.connectors.base import OTHER, NormalizedJob, detect_language
from app.connectors.boards import (
    GetOnBoardConnector,
    HimalayasConnector,
    JobicyConnector,
    JoobleConnector,
    _tag_batches,
)
from app.models import Company, Job
from app.services import scheduler
from app.services.ingest import discover_companies, restrict_unknown, sync_sources, upsert_jobs
from tests.test_api import add_job
from tests.test_connectors import GETONBOARD

JOBICY = {
    "jobs": [
        {
            "id": 77,
            "url": "https://jobicy.com/jobs/77-analista",
            "jobTitle": "Analista de datos",
            "companyName": "Globex",
            "jobGeo": "LATAM",
            "jobDescription": "<p>Buscamos analista con experiencia en SQL y Power BI</p>",
            "pubDate": "2026-12-10 08:00:00",
            "salaryMin": 2000,
            "salaryMax": 3000,
            "salaryCurrency": "USD",
        },
        {
            "id": 78,
            "url": "https://jobicy.com/jobs/78-dev",
            "jobTitle": "Backend Developer",
            "companyName": "Hooli",
            "jobGeo": "USA",
            "jobDescription": "<p>We are looking for a developer with experience</p>",
            "pubDate": "2026-12-09 08:00:00",
        },
    ]
}

HIMALAYAS = {
    "jobs": [
        {
            "guid": "himalayas-1",
            "title": "Data Engineer",
            "companyName": "Umbrella",
            "applicationLink": "https://himalayas.app/companies/umbrella/jobs/data?utm_source=api",
            "description": "<p>Work with our team on Python pipelines</p>",
            "locationRestrictions": [],
            "pubDate": 1_765_000_000,
            "minSalary": 50000,
            "maxSalary": 70000,
            "currency": "USD",
            "salaryPeriod": "year",
        },
        {
            "guid": "himalayas-2",
            "title": "Analista BI",
            "companyName": "Soylent",
            "applicationLink": "https://himalayas.app/companies/soylent/jobs/bi?utm_source=api",
            "description": "<p>Trabajo remoto para Colombia</p>",
            "locationRestrictions": ["Colombia", "Mexico"],
            "pubDate": "2026-12-08T10:00:00Z",
        },
    ]
}

JOOBLE = {
    "totalCount": 1,
    "jobs": [
        {
            "id": 555,
            "title": "Desarrollador Python",
            "location": "Medellín, Antioquia",
            "snippet": "Buscamos <b>desarrollador</b> con experiencia en Django",
            "salary": "",
            "source": "computrabajo",
            "type": "Tiempo completo",
            "link": "https://co.jooble.org/desc/555",
            "company": "Initrode",
            "updated": "2026-12-10T00:00:00",
        }
    ],
}


def test_detect_language():
    assert detect_language("Buscamos analista de datos con experiencia en SQL") == "es"
    assert detect_language("We are looking for a data analyst with experience") == "en"
    assert detect_language("Você vai trabalhar com dados, não perca esta vaga") == "pt"
    assert detect_language("", None) == ""


def test_tag_batches_respects_limit():
    batches = _tag_batches(["python", "sql", "x", "data analyst"] + ["a" * 70] * 3)
    assert batches[0].startswith("python,sql,data analyst")
    assert all(len(b) <= 140 for b in batches) and len(batches) == 3


@respx.mock
def test_jobicy():
    route = respx.get("https://jobicy.com/api/jobs").mock(
        return_value=httpx.Response(200, json=JOBICY)
    )
    with httpx.Client() as client:
        jobs = JobicyConnector().search(client, ["python", "sql"])
    assert route.call_count == 1 and route.calls[0].request.url.params["tag"] == "python,sql"
    latam, usa = jobs
    assert "CO" in latam.countries and latam.remote and latam.salary == "2000-3000 USD"
    assert latam.description.startswith("Buscamos analista")
    assert usa.countries == []  # "USA": se marcará como otro país al guardar


@respx.mock
def test_jobicy_without_results_is_not_an_error():
    respx.get("https://jobicy.com/api/jobs").mock(return_value=httpx.Response(400, json={}))
    with httpx.Client() as client:
        assert JobicyConnector().search(client, ["cobol"]) == []


@respx.mock
def test_himalayas():
    respx.get("https://himalayas.app/jobs/api/search").mock(
        return_value=httpx.Response(200, json=HIMALAYAS)
    )
    with httpx.Client() as client:
        worldwide, latam = HimalayasConnector().search(client, ["data"])
    assert worldwide.countries == ["GLOBAL"] and worldwide.published_at is not None
    assert worldwide.url.endswith("utm_source=api")  # su enlace, sin cambios
    assert worldwide.salary == "50000-70000 USD / year"
    assert latam.countries == ["CO", "MX"]


@respx.mock
def test_jooble_uses_country_keys():
    route = respx.post("https://co.jooble.org/api/clave-co").mock(
        return_value=httpx.Response(200, json=JOOBLE)
    )
    with httpx.Client() as client:
        [job] = JoobleConnector({"co": "clave-co", "zz": "x"}).search(client, ["python"])
    assert route.calls[0].request.content == b'{"keywords":"python","location":"","page":1}'
    assert job.external_id == "co-555" and job.countries == ["CO"]
    assert job.description == "Buscamos desarrollador con experiencia en Django"


@respx.mock
def test_jooble_daily_limit_is_reported():
    respx.post("https://co.jooble.org/api/k").mock(return_value=httpx.Response(429))
    with httpx.Client() as client, pytest.raises(httpx.HTTPStatusError, match="100 consultas"):
        JoobleConnector({"co": "k"}).search(client, ["python"])


@respx.mock
def test_getonboard_keeps_language():
    item = GETONBOARD["data"][0]
    data = {"data": [{**item, "attributes": {**item["attributes"], "lang": "es"}}]}
    respx.get("https://www.getonbrd.com/api/v0/search/jobs").mock(
        return_value=httpx.Response(200, json=data)
    )
    with httpx.Client() as client:
        [job] = GetOnBoardConnector().search(client, ["data"])
    assert job.language == "es"


def test_restrict_unknown():
    assert restrict_unknown([], True, "Remote") == []
    assert restrict_unknown([], True, "100% remote") == []
    assert restrict_unknown([], True, "Remote - USA") == [OTHER]
    assert restrict_unknown(["CO"], False, "Bogotá") == ["CO"]


def test_upsert_sets_language_and_unknown_country(db):
    upsert_jobs(
        db,
        [
            NormalizedJob(
                source="lever",
                external_id="1",
                title="Desarrollador",
                company_name="Acme",
                url="https://example.com/1",
                description="Buscamos desarrollador con experiencia en Python para el equipo",
                location="Remote - USA",
                remote=True,
            )
        ],
    )
    db.commit()
    job = db.scalar(select(Job))
    assert job.language == "es" and job.countries == [OTHER]


def test_discover_companies(db):
    db.add(Company(name="Ya", ats="lever", slug="ya"))
    db.commit()
    jobs = [
        NormalizedJob(
            "x", "1", "Dev", "Nueva", "https://x.com/1", apply_url="https://jobs.lever.co/nueva/abc"
        ),
        NormalizedJob("x", "2", "Dev 2", "Nueva", "https://jobs.lever.co/nueva/def"),
        NormalizedJob("x", "3", "Dev", "Ya", "https://jobs.lever.co/ya/1"),
        NormalizedJob("x", "4", "Dev", "Gh", "https://boards.greenhouse.io/gh/jobs/9"),
        NormalizedJob("x", "5", "Dev", "Otra", "https://www.linkedin.com/jobs/view/1"),
    ]
    added = discover_companies(db, jobs, limit=10)
    db.commit()
    assert [(c.ats, c.slug, c.auto) for c in added] == [
        ("lever", "nueva", True),
        ("greenhouse", "gh", True),
    ]
    assert discover_companies(db, jobs, limit=10) == []


@respx.mock
def test_sync_discovers_companies_then_reads_their_board(db, monkeypatch):
    monkeypatch.setattr(get_settings(), "jooble_keys", {})
    respx.get("https://jobicy.com/api/jobs").mock(
        return_value=httpx.Response(
            200,
            json={
                "jobs": [
                    {
                        "id": 1,
                        "url": "https://jobs.lever.co/globex/abc",
                        "jobTitle": "Analista",
                        "companyName": "Globex",
                        "jobGeo": "LATAM",
                    }
                ]
            },
        )
    )
    lever = respx.get("https://api.lever.co/v0/postings/globex").mock(
        return_value=httpx.Response(200, json=[])
    )
    with httpx.Client() as client:
        results = sync_sources(
            db, sources=["lever", "jobicy", "jooble"], keywords=["sql"], client=client
        )
    by_source = {r.source: r for r in results}
    assert [r.source for r in results] == ["jobicy", "jooble", "lever"]
    assert by_source["jobicy"].companies_added == 1
    assert "Jooble" in by_source["jooble"].skipped
    assert lever.called and not by_source["lever"].skipped


def test_scheduler_disabled_with_zero_hours():
    auto = scheduler.AutoSync(0)
    auto.start()
    assert auto._thread is None
    auto.stop()


def test_scheduler_runs_sync(monkeypatch):
    calls = []
    monkeypatch.setattr(scheduler, "sync_sources", lambda db: calls.append(db) or [])
    auto = scheduler.AutoSync(1, first_delay=0.01)
    auto.start()
    try:
        for _ in range(100):
            if calls:
                break
            import time

            time.sleep(0.02)
    finally:
        auto.stop()
    assert len(calls) == 1


# --- API de búsqueda ---


def test_eligible_filter_and_spanish_first(client, auth, db):
    add_job(db, "Remoto mundial", "A", ext="1", remote=True, countries=["GLOBAL"], language="en")
    add_job(db, "Remoto sin país", "B", ext="2", remote=True, countries=[], language="es")
    add_job(db, "Bogotá presencial", "C", ext="3", countries=["CO"], language="es")
    add_job(db, "Remoto USA", "D", ext="4", remote=True, countries=[OTHER], language="en")
    add_job(db, "Madrid presencial", "E", ext="5", countries=["ES"], language="es")
    add_job(db, "Remoto solo Argentina", "F", ext="6", remote=True, countries=["AR"], language="es")

    def titles(**params):
        resp = client.get("/api/jobs", params=params, headers=auth).json()
        return [j["title"] for j in resp["items"]]

    eligible = titles(eligible=True)
    assert set(eligible) == {"Remoto mundial", "Remoto sin país", "Bogotá presencial"}
    assert eligible[-1] == "Remoto mundial"  # español primero
    assert len(titles()) == 6
    assert set(titles(language="en")) == {"Remoto mundial", "Remoto USA"}

    profile = client.get("/api/profile", headers=auth).json()
    client.put("/api/profile", json={**profile, "home_country": "ar"}, headers=auth)
    assert "Remoto solo Argentina" in titles(eligible=True)
    assert "Bogotá presencial" not in titles(eligible=True)


def test_profile_home_country_validation(client, auth):
    profile = client.get("/api/profile", headers=auth).json()
    assert profile["home_country"] == "CO"
    bad = client.put("/api/profile", json={**profile, "home_country": "Colombia"}, headers=auth)
    assert bad.status_code == 422


def test_manual_job_detects_language(client, auth):
    body = {
        "url": "https://www.linkedin.com/jobs/view/42",
        "title": "Analista de datos",
        "company_name": "Acme",
        "description": "Buscamos analista con experiencia en SQL para el equipo",
    }
    assert client.post("/api/jobs/manual", json=body, headers=auth).json()["language"] == "es"


def test_sources_can_be_turned_off(db, monkeypatch):
    monkeypatch.setattr(get_settings(), "sources_off", ["magneto"])
    [result] = sync_sources(db, sources=["magneto"], keywords=["sql"])
    assert result.skipped == "Desactivada en la configuración"
