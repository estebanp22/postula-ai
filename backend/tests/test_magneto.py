import httpx
import respx

from app.connectors.magneto import SITEMAP_URL, MagnetoConnector, parse_job_page

SITEMAP = b"""<?xml version="1.0" encoding="UTF-8"?>
<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">
  <url><loc>https://www.magneto365.com/co/empleos/auxiliar-de-logistica-itagui-1176091</loc>
       <lastmod>2026-12-10</lastmod></url>
  <url><loc>https://www.magneto365.com/co/empleos/desarrollador-full-stack-junior-1176089</loc>
       <lastmod>2026-12-10</lastmod></url>
  <url><loc>https://www.magneto365.com/co/empleos/analista-de-datos-senior-remoto-1176001</loc>
       <lastmod>2026-12-09</lastmod></url>
</urlset>"""

JSONLD_PAGE = """<html><head>
<script type="application/ld+json">{"@context":"https://schema.org","@type":"JobPosting",
"title":"Desarrollador Full Stack Junior","description":"<p>Buscamos desarrollador</p>",
"datePosted":"2026-12-10","hiringOrganization":{"@type":"Organization","name":"HYDROCARE S.A.S."},
"jobLocation":{"@type":"Place","address":{"addressLocality":"Medellín","addressCountry":"CO"}},
"baseSalary":{"currency":"COP","value":{"value":2800000}}}</script>
</head><body></body></html>"""

META_PAGE = """<html><head>
<meta property="og:title" content="Empleo como Analista de datos senior en Acme S.A. | Magneto">
<meta property="og:description" content="Analista con SQL y Power BI, trabajo remoto">
</head></html>"""


def test_parse_job_page_jsonld():
    url = "https://www.magneto365.com/co/empleos/desarrollador-full-stack-junior-1176089"
    job = parse_job_page(url, JSONLD_PAGE)
    assert job.external_id == "1176089" and job.company_name == "HYDROCARE S.A.S."
    assert job.location == "Medellín, CO" and job.countries == ["CO"]
    assert job.salary == "2800000 COP" and job.description == "Buscamos desarrollador"
    assert job.published_at is not None and job.language == "es"


def test_parse_job_page_meta_fallback():
    url = "https://www.magneto365.com/co/empleos/analista-de-datos-senior-remoto-1176001"
    job = parse_job_page(url, META_PAGE)
    assert job.title == "Analista de datos senior" and job.company_name == "Acme S.A."
    assert job.remote and job.countries == ["CO"]
    assert parse_job_page(url, "<html></html>") is None


@respx.mock
def test_search_reads_only_matching_pages():
    respx.get(SITEMAP_URL).mock(return_value=httpx.Response(200, content=SITEMAP))
    dev = respx.get(
        "https://www.magneto365.com/co/empleos/desarrollador-full-stack-junior-1176089"
    ).mock(return_value=httpx.Response(200, text=JSONLD_PAGE))
    data = respx.get(
        "https://www.magneto365.com/co/empleos/analista-de-datos-senior-remoto-1176001"
    ).mock(return_value=httpx.Response(200, text=META_PAGE))
    logistics = respx.get(
        "https://www.magneto365.com/co/empleos/auxiliar-de-logistica-itagui-1176091"
    ).mock(return_value=httpx.Response(200, text=""))
    with httpx.Client() as client:
        jobs = MagnetoConnector(delay=0).search(client, ["analista de datos"])
    assert [j.external_id for j in jobs] == ["1176089", "1176001"]  # más recientes primero
    assert dev.called and data.called and not logistics.called


@respx.mock
def test_search_respects_page_cap():
    respx.get(SITEMAP_URL).mock(return_value=httpx.Response(200, content=SITEMAP))
    route = respx.get(url__startswith="https://www.magneto365.com/co/empleos/").mock(
        return_value=httpx.Response(200, text=META_PAGE)
    )
    with httpx.Client() as client:
        MagnetoConnector(max_pages=1, delay=0).search(client, [])
    assert route.call_count == 1
