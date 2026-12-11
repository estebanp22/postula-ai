from datetime import timedelta

import httpx
import respx
from sqlalchemy import func, select

from app.connectors.base import NormalizedJob
from app.models import Company, Job, Profile, SourceRun, User, utcnow
from app.services.ingest import DEFAULT_KEYWORDS, collect_keywords, sync_sources, upsert_jobs


def nj(source="lever", external_id="1", title="Data Analyst", company="Acme", **kw):
    return NormalizedJob(
        source=source,
        external_id=external_id,
        title=title,
        company_name=company,
        url=f"https://example.com/{source}/{external_id}",
        **kw,
    )


def test_upsert_creates_then_updates(db):
    stats = upsert_jobs(db, [nj(location="Bogotá")])
    db.commit()
    assert (stats.created, stats.updated) == (1, 0)

    stats = upsert_jobs(db, [nj(location="Medellín")])
    db.commit()
    assert (stats.created, stats.updated) == (0, 1)
    assert db.scalar(select(Job.location)) == "Medellín"


def test_upsert_skips_same_job_from_another_source(db):
    upsert_jobs(db, [nj(source="lever", external_id="1")])
    stats = upsert_jobs(
        db, [nj(source="remotive", external_id="99", title="Data analyst (Remote)")]
    )
    db.commit()
    assert stats.duplicates == 1
    assert db.scalar(select(func.count(Job.id))) == 1


def test_upsert_skips_duplicates_inside_batch(db):
    stats = upsert_jobs(db, [nj(external_id="1"), nj(external_id="2")])
    assert (stats.created, stats.duplicates) == (1, 1)


def test_collect_keywords_defaults_and_profiles(db):
    assert collect_keywords(db) == DEFAULT_KEYWORDS
    user = User(email="a@b.co", password_hash="x")
    user.profile = Profile(search_keywords=["Python", " python ", "SQL"])
    db.add(user)
    db.commit()
    assert collect_keywords(db) == ["Python", "SQL"]


@respx.mock
def test_sync_company_source_records_run_and_errors(db):
    db.add_all(
        [
            Company(name="Acme", ats="lever", slug="acme"),
            Company(name="Rota", ats="lever", slug="rota"),
        ]
    )
    db.commit()
    respx.get("https://api.lever.co/v0/postings/acme").mock(
        return_value=httpx.Response(
            200,
            json=[{"id": "x1", "text": "Dev", "hostedUrl": "https://jobs.lever.co/acme/x1"}],
        )
    )
    respx.get("https://api.lever.co/v0/postings/rota").mock(return_value=httpx.Response(404))

    with httpx.Client() as client:
        [result] = sync_sources(db, sources=["lever"], client=client)

    assert result.created == 1
    assert len(result.errors) == 1 and "Rota" in result.errors[0]
    run = db.scalar(select(SourceRun))
    assert run.created == 1 and "Rota" in run.error
    job = db.scalar(select(Job))
    assert job.company_id is not None


def test_sync_without_companies_is_skipped(db):
    with httpx.Client() as client:
        [result] = sync_sources(db, sources=["greenhouse"], client=client)
    assert result.skipped


@respx.mock
def test_remotive_respects_min_interval(db):
    db.add(SourceRun(source="remotive", started_at=utcnow() - timedelta(hours=1)))
    db.commit()
    route = respx.get("https://remotive.com/api/remote-jobs").mock(
        return_value=httpx.Response(200, json={"jobs": []})
    )
    with httpx.Client() as client:
        [result] = sync_sources(db, sources=["remotive"], keywords=["python"], client=client)
        assert result.skipped and route.call_count == 0
        [result] = sync_sources(
            db, sources=["remotive"], keywords=["python"], client=client, force=True
        )
    assert not result.skipped and route.call_count == 1
