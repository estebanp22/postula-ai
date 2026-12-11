import pytest

from app.connectors import parse_ats_url
from app.connectors.base import (
    GLOBAL,
    dedupe_hash,
    detect_countries,
    html_to_text,
    looks_remote,
    parse_epoch,
)


def test_html_to_text_unescapes_and_keeps_paragraphs():
    raw = (
        "&lt;p&gt;Buscamos &lt;strong&gt;analista&lt;/strong&gt;&lt;/p&gt;"
        "&lt;ul&gt;&lt;li&gt;SQL&lt;/li&gt;&lt;/ul&gt;"
    )
    assert html_to_text(raw) == "Buscamos analista\nSQL"


def test_html_to_text_handles_empty():
    assert html_to_text(None) == ""


@pytest.mark.parametrize(
    ("location", "expected"),
    [
        ("Bogotá, Colombia", ["CO"]),
        ("Remote - Medellín", ["CO"]),
        ("Madrid, España", ["ES"]),
        ("Lima, Perú", ["PE"]),
        ("Santiago, Chile", ["CL"]),
        ("Buenos Aires", ["AR"]),
        ("New York, USA", []),
    ],
)
def test_detect_countries(location, expected):
    assert detect_countries(location) == expected


def test_detect_countries_latam_expands_to_region():
    codes = detect_countries("Remote (LATAM)")
    assert {"CO", "AR", "CL", "PE", "MX"} <= set(codes)


def test_detect_countries_worldwide_is_global():
    assert detect_countries("Worldwide") == [GLOBAL]


def test_looks_remote():
    assert looks_remote("Remoto - Colombia")
    assert looks_remote("Remote, LATAM")
    assert not looks_remote("Bogotá, Colombia")


def test_dedupe_hash_ignores_case_accents_and_parentheses():
    a = dedupe_hash("Acmé Inc", "Data Analyst (Remote)")
    b = dedupe_hash("acme inc", "Data analyst")
    assert a == b
    assert a != dedupe_hash("acme inc", "Data engineer")


def test_parse_epoch_millis():
    assert parse_epoch(1_700_000_000_000, millis=True).year == 2023


@pytest.mark.parametrize(
    ("url", "expected"),
    [
        ("https://boards.greenhouse.io/acme", ("greenhouse", "acme")),
        ("https://job-boards.greenhouse.io/acme/jobs/123", ("greenhouse", "acme")),
        ("https://boards-api.greenhouse.io/v1/boards/acme/jobs", ("greenhouse", "acme")),
        ("https://jobs.lever.co/acme", ("lever", "acme")),
        ("jobs.lever.co/acme/1234-abcd", ("lever", "acme")),
        ("https://api.lever.co/v0/postings/acme?mode=json", ("lever", "acme")),
        ("https://jobs.ashbyhq.com/Acme", ("ashby", "Acme")),
        ("https://apply.workable.com/acme/", ("workable", "acme")),
        ("https://acme.workable.com", ("workable", "acme")),
        ("https://www.linkedin.com/jobs/view/1", None),
        ("https://jobs.lever.co/", None),
    ],
)
def test_parse_ats_url(url, expected):
    assert parse_ats_url(url) == expected
