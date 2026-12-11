import httpx
import respx

from app.connectors.ats import (
    AshbyConnector,
    GreenhouseConnector,
    LeverConnector,
    WorkableConnector,
)
from app.connectors.boards import GetOnBoardConnector, RemotiveConnector

GREENHOUSE = {
    "jobs": [
        {
            "id": 101,
            "title": "Senior Python Developer",
            "location": {"name": "Remote - LATAM"},
            "absolute_url": "https://boards.greenhouse.io/acme/jobs/101",
            "first_published": "2026-12-01T10:00:00-05:00",
            "updated_at": "2026-12-05T10:00:00-05:00",
            "company_name": "Acme",
            "content": "&lt;p&gt;Python y SQL&lt;/p&gt;",
        }
    ]
}

LEVER = [
    {
        "id": "abc-123",
        "text": "Data Analyst",
        "hostedUrl": "https://jobs.lever.co/acme/abc-123",
        "applyUrl": "https://jobs.lever.co/acme/abc-123/apply",
        "createdAt": 1_765_000_000_000,
        "categories": {"location": "Bogotá", "allLocations": ["Bogotá", "Medellín"]},
        "workplaceType": "remote",
        "descriptionPlain": "Analiza datos.",
        "lists": [{"text": "Requisitos", "content": "<li>SQL</li><li>Power BI</li>"}],
        "salaryRange": {"min": 2000, "max": 3000, "currency": "USD", "interval": "per-month"},
        "country": "CO",
    }
]

ASHBY = {
    "jobs": [
        {
            "id": "a1",
            "title": "Backend Engineer",
            "location": "Madrid",
            "secondaryLocations": [{"location": "Barcelona"}],
            "isRemote": False,
            "isListed": True,
            "workplaceType": "Hybrid",
            "descriptionPlain": "FastAPI",
            "publishedAt": "2026-12-02T00:00:00Z",
            "jobUrl": "https://jobs.ashbyhq.com/acme/a1",
            "applyUrl": "https://jobs.ashbyhq.com/acme/a1/application",
            "compensation": {"compensationTierSummary": "€40K – €55K"},
        },
        {"id": "hidden", "title": "Oculta", "isListed": False, "jobUrl": "x"},
    ]
}

WORKABLE = {
    "name": "Acme SL",
    "jobs": [
        {
            "title": "Analista de datos",
            "shortcode": "ABC123",
            "url": "https://apply.workable.com/j/ABC123",
            "application_url": "https://apply.workable.com/j/ABC123/apply",
            "telecommuting": True,
            "city": "Valencia",
            "country": "Spain",
            "published_on": "2026-12-03",
            "description": "<p>Excel y SQL</p>",
            "locations": [{"countryCode": "ES", "city": "Valencia"}],
        }
    ],
}

REMOTIVE = {
    "jobs": [
        {
            "id": 9,
            "url": "https://remotive.com/remote-jobs/software-dev/python-9",
            "title": "Python Engineer",
            "company_name": "Globex",
            "publication_date": "2026-12-04T08:00:00",
            "candidate_required_location": "Worldwide",
            "salary": "$60k",
            "description": "<p>Django</p>",
        }
    ]
}

GETONBOARD = {
    "data": [
        {
            "id": "data-analyst-initech-bogota",
            "type": "job",
            "attributes": {
                "title": "Data Analyst",
                "description": "<p>SQL avanzado</p>",
                "remote": True,
                "remote_modality": "fully_remote",
                "countries": ["Colombia"],
                "published_at": 1_765_000_000,
                "min_salary": 1500,
                "max_salary": 2500,
                "company": {"data": {"id": 5, "attributes": {"name": "Initech"}}},
            },
            "links": {"public_url": "https://www.getonbrd.com/jobs/data-analyst-initech-bogota"},
        }
    ]
}


@respx.mock
def test_greenhouse():
    respx.get("https://boards-api.greenhouse.io/v1/boards/acme/jobs").mock(
        return_value=httpx.Response(200, json=GREENHOUSE)
    )
    with httpx.Client() as client:
        jobs = GreenhouseConnector().fetch_company(client, "acme", "Acme")
    [job] = jobs
    assert job.external_id == "101"
    assert job.description == "Python y SQL"
    assert job.remote is True
    assert "CO" in job.countries
    assert job.published_at.year == 2026


@respx.mock
def test_lever():
    respx.get("https://api.lever.co/v0/postings/acme").mock(
        return_value=httpx.Response(200, json=LEVER)
    )
    with httpx.Client() as client:
        [job] = LeverConnector().fetch_company(client, "acme", "Acme")
    assert job.title == "Data Analyst"
    assert job.remote is True
    assert job.countries == ["CO"]
    assert "Power BI" in job.description
    assert job.salary.startswith("2000-3000 USD")
    assert job.apply_url.endswith("/apply")


@respx.mock
def test_ashby_skips_unlisted():
    respx.get("https://api.ashbyhq.com/posting-api/job-board/acme").mock(
        return_value=httpx.Response(200, json=ASHBY)
    )
    with httpx.Client() as client:
        jobs = AshbyConnector().fetch_company(client, "acme", "Acme")
    assert [j.external_id for j in jobs] == ["a1"]
    assert jobs[0].countries == ["ES"]
    assert jobs[0].salary == "€40K – €55K"


@respx.mock
def test_workable():
    respx.get("https://apply.workable.com/api/v1/widget/accounts/acme").mock(
        return_value=httpx.Response(200, json=WORKABLE)
    )
    with httpx.Client() as client:
        [job] = WorkableConnector().fetch_company(client, "acme", "Acme")
    assert job.company_name == "Acme SL"
    assert job.remote is True
    assert job.countries == ["ES"]
    assert job.description == "Excel y SQL"


@respx.mock
def test_remotive_dedupes_across_keywords():
    route = respx.get("https://remotive.com/api/remote-jobs").mock(
        return_value=httpx.Response(200, json=REMOTIVE)
    )
    with httpx.Client() as client:
        jobs = RemotiveConnector().search(client, ["python", "django"])
    assert route.call_count == 2
    assert len(jobs) == 1
    assert jobs[0].countries == ["GLOBAL"]
    assert jobs[0].remote is True


@respx.mock
def test_getonboard():
    respx.get("https://www.getonbrd.com/api/v0/search/jobs").mock(
        return_value=httpx.Response(200, json=GETONBOARD)
    )
    with httpx.Client() as client:
        [job] = GetOnBoardConnector().search(client, ["data"])
    assert job.company_name == "Initech"
    assert job.countries == ["CO"]
    assert job.remote is True
    assert job.salary == "1500-2500 USD"
    assert job.url.startswith("https://www.getonbrd.com/jobs/")
