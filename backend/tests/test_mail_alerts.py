from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText

import pytest

from app.config import get_settings
from app.connectors.mail_alerts import MailAlertsConnector, canonical_job, jobs_from_html
from app.services.ingest import sync_sources

LINKEDIN_HTML = """
<table>
 <tr><td><a href="https://www.linkedin.com/comm/jobs/view/4012345678/?trackingId=abc&refId=x">
   Analista de datos</a></td></tr>
 <tr><td>Bancolombia · Medellín, Antioquia, Colombia (Remoto)</td></tr>
 <tr><td><a href="https://www.linkedin.com/comm/jobs/view/4012345678/?trk=apply">
   Ver empleo</a></td></tr>
 <tr><td><a href="https://www.linkedin.com/comm/jobs/view/4099999999/">
   Desarrollador Python</a></td></tr>
 <tr><td>Globant</td></tr><tr><td>Bogotá, Colombia</td></tr>
 <tr><td><a href="https://www.linkedin.com/comm/jobs/search/?keywords=analista">
   Ver todos los empleos</a></td></tr>
 <tr><td><a href="https://www.linkedin.com/comm/psettings/email-unsubscribe">
   Cancelar suscripción</a></td></tr>
</table>
"""

INDEED_HTML = """
<a href="https://co.indeed.com/rc/clk/dl?jk=0123456789abcdef&from=ja&tk=1">Data Analyst Jr</a>
<p>Rappi</p><p>Bogotá, Cundinamarca</p>
<a href="https://click.indeed.com/track?url=https%3A%2F%2Fco.indeed.com%2Fviewjob%3Fjk%3Dfedcba9876543210">
Desarrollador Backend</a><p>Nequi</p><p>Remoto</p>
"""

COMPUTRABAJO_HTML = """
<a href="https://co.computrabajo.com/ofertas-de-trabajo/oferta-de-trabajo-de-analista-bi-en-bogota-dc-1A2B3C4D5E6F7A8B9C0D1E2F3A4B5C6D?utm_source=alerta">
Analista BI</a><span>Empresa confidencial</span><span>Bogotá, D.C.</span>
"""


def test_canonical_job_links():
    assert canonical_job("https://www.linkedin.com/comm/jobs/view/4012345678/?x=1") == (
        "linkedin",
        "4012345678",
        "https://www.linkedin.com/jobs/view/4012345678/",
    )
    assert canonical_job("https://co.indeed.com/viewjob?jk=0123456789abcdef")[2] == (
        "https://co.indeed.com/viewjob?jk=0123456789abcdef"
    )
    assert canonical_job("https://www.linkedin.com/comm/jobs/search/?keywords=a") is None
    assert canonical_job("https://www.magneto365.com/co/empleos/analista-1176001")[1] == "1176001"


def test_linkedin_alert():
    jobs = jobs_from_html(LINKEDIN_HTML)
    assert [(j.title, j.company_name) for j in jobs] == [
        ("Analista de datos", "Bancolombia"),
        ("Desarrollador Python", "Globant"),
    ]
    first, second = jobs
    assert first.location.startswith("Medellín") and first.remote and first.countries == ["CO"]
    assert second.location == "Bogotá, Colombia" and first.source == "linkedin"


def test_indeed_and_computrabajo_alerts():
    indeed = jobs_from_html(INDEED_HTML)
    assert [(j.title, j.company_name, j.external_id) for j in indeed] == [
        ("Data Analyst Jr", "Rappi", "0123456789abcdef"),
        ("Desarrollador Backend", "Nequi", "fedcba9876543210"),
    ]
    assert indeed[1].remote
    [ct] = jobs_from_html(COMPUTRABAJO_HTML)
    assert ct.source == "computrabajo" and ct.title == "Analista BI"
    assert "?" not in ct.url and ct.countries == ["CO"]


def _message(html: str) -> bytes:
    msg = MIMEMultipart("alternative")
    msg["From"] = "LinkedIn <jobalerts-noreply@linkedin.com>"
    msg["Date"] = "Thu, 10 Dec 2026 08:00:00 -0500"
    msg.attach(MIMEText("texto plano", "plain"))
    msg.attach(MIMEText(html, "html", "utf-8"))
    return msg.as_bytes()


class FakeImap:
    def __init__(self, messages: list[bytes], label_ok: bool = True) -> None:
        self.messages = messages
        self.label_ok = label_ok
        self.selected = None
        self.logged_out = False

    def login(self, user, password):
        return "OK", [b""]

    def select(self, mailbox, readonly=False):
        self.selected = (mailbox, readonly)
        return ("OK" if self.label_ok else "NO"), [b""]

    def search(self, charset, *criteria):
        return "OK", [" ".join(str(i + 1) for i in range(len(self.messages))).encode()]

    def fetch(self, num, parts):
        return "OK", [(b"1 (RFC822)", self.messages[int(num) - 1]), b")"]

    def logout(self):
        self.logged_out = True


@pytest.fixture
def mail_settings(monkeypatch):
    s = get_settings()
    monkeypatch.setattr(s, "imap_user", "yo@example.com")
    monkeypatch.setattr(s, "imap_password", "clave-de-aplicacion")
    return s


def test_reads_label_readonly(mail_settings):
    imap = FakeImap([_message(LINKEDIN_HTML), _message(INDEED_HTML)])
    jobs = MailAlertsConnector(lambda: imap).search(None, [])
    assert imap.selected == ('"Postula/Alertas"', True) and imap.logged_out
    assert len(jobs) == 4 and jobs[0].published_at.year == 2026


def test_missing_label_is_an_error(mail_settings):
    with pytest.raises(ValueError, match="etiqueta"):
        MailAlertsConnector(lambda: FakeImap([], label_ok=False)).search(None, [])


def test_sync_skips_mail_without_settings(db):
    [result] = sync_sources(db, sources=["correo"], keywords=["x"])
    assert "correo" in result.skipped
