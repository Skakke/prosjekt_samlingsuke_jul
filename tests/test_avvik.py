from sqlalchemy import select

from avvik_banenor.config import settings
from avvik_banenor.db import SessionLocal
from avvik_banenor.models import Avvik, AvvikHendelse, AvvikStatus, HendelseType, Vedlegg
from tests.conftest import login

# Minste gyldige PNG-hode + noen bytes; nok til typesjekken.
PNG = b"\x89PNG\r\n\x1a\n" + b"\x00" * 64


def gyldig_skjema(**overstyr):
    data = {
        "tittel": "Sprekk i skinne",
        "beskrivelse": "Sprekk ca. 10 cm på venstre skinne.",
        "lokasjon": "Lillestrøm–Kløfta km 21,4",
        "omrade_id": "2",
        "kategori_id": "1",
        "alvorlighet_id": "2",
    }
    data.update(overstyr)
    return data


def test_form_requires_login(client):
    r = client.get("/avvik/ny", follow_redirects=False)
    assert r.status_code == 303
    assert r.headers["location"].startswith("/login")


def test_ledelse_cannot_register(client):
    login(client, "ledelse")
    assert client.get("/avvik/ny").status_code == 403
    assert client.post("/avvik/ny", data=gyldig_skjema()).status_code == 403


def test_form_renders_with_options(client):
    login(client, "felttekniker")
    r = client.get("/avvik/ny")
    assert r.status_code == 200
    assert "Område 2" in r.text
    assert "Kritisk" in r.text


def test_register_avvik(client):
    login(client, "felttekniker")
    r = client.post("/avvik/ny", data=gyldig_skjema(), follow_redirects=False)
    assert r.status_code == 303
    avvik_id = int(r.headers["location"].rsplit("/", 1)[1])

    with SessionLocal() as db:
        avvik = db.get(Avvik, avvik_id)
        assert avvik.tittel == "Sprekk i skinne"
        assert avvik.status == AvvikStatus.NY
        assert avvik.registrert_av_bruker.epost == "felttekniker@test.no"
        assert avvik.ansvarlig_id is None
        typer = [h.type for h in avvik.hendelser]
        assert typer == [HendelseType.OPPRETTET]

    r = client.get(f"/avvik/{avvik_id}")
    assert r.status_code == 200
    assert "Sprekk i skinne" in r.text
    assert "Fiona Felttekniker" in r.text
    assert "Registrert" in r.text


def test_validation_errors_keep_input(client):
    login(client, "felttekniker")
    r = client.post(
        "/avvik/ny",
        data=gyldig_skjema(tittel="x", lokasjon="  ", omrade_id="", kategori_id="999"),
    )
    assert r.status_code == 422
    assert "minst 3 tegn" in r.text
    assert "Oppgi sted" in r.text
    assert "Velg område" in r.text
    assert "Velg kategori" in r.text
    # Resten av det som ble skrevet beholdes, så brukeren slipper å skrive det på nytt.
    assert "Sprekk ca. 10 cm" in r.text


def test_nothing_saved_on_validation_error(client):
    login(client, "felttekniker")
    with SessionLocal() as db:
        før = db.query(Avvik).count()
    client.post("/avvik/ny", data=gyldig_skjema(beskrivelse=""))
    with SessionLocal() as db:
        assert db.query(Avvik).count() == før


def test_register_with_image(client):
    login(client, "felttekniker")
    r = client.post(
        "/avvik/ny",
        data=gyldig_skjema(),
        files=[("bilder", ("skade.png", PNG, "image/png"))],
        follow_redirects=False,
    )
    assert r.status_code == 303
    avvik_id = int(r.headers["location"].rsplit("/", 1)[1])

    with SessionLocal() as db:
        vedlegg = db.scalar(select(Vedlegg).where(Vedlegg.avvik_id == avvik_id))
        assert vedlegg.filnavn == "skade.png"
        assert (settings.upload_dir / vedlegg.sti).read_bytes() == PNG
        hendelser = db.scalars(
            select(AvvikHendelse.type).where(AvvikHendelse.avvik_id == avvik_id)
        ).all()
        assert HendelseType.VEDLEGG in hendelser

    r = client.get(f"/vedlegg/{vedlegg.id}")
    assert r.status_code == 200
    assert r.content == PNG


def test_attachment_requires_login(client):
    login(client, "felttekniker")
    r = client.post(
        "/avvik/ny",
        data=gyldig_skjema(),
        files=[("bilder", ("a.png", PNG, "image/png"))],
    )
    with SessionLocal() as db:
        vedlegg_id = db.scalar(select(Vedlegg.id).order_by(Vedlegg.id.desc()))
    client.post("/logout")
    r = client.get(f"/vedlegg/{vedlegg_id}", follow_redirects=False)
    assert r.status_code == 303


def test_rejects_non_image(client):
    login(client, "felttekniker")
    r = client.post(
        "/avvik/ny",
        data=gyldig_skjema(),
        files=[("bilder", ("virus.exe", b"MZ...", "application/octet-stream"))],
    )
    assert r.status_code == 422
    assert "er ikke et bilde" in r.text


def test_rejects_fake_image(client):
    """Riktig innholdstype, men innholdet er ikke PNG -> avvist, ingenting lagres."""
    login(client, "felttekniker")
    with SessionLocal() as db:
        før = db.query(Avvik).count()
    r = client.post(
        "/avvik/ny",
        data=gyldig_skjema(),
        files=[("bilder", ("falsk.png", b"not really a png", "image/png"))],
    )
    assert r.status_code == 422
    assert "gyldig bilde" in r.text
    with SessionLocal() as db:
        assert db.query(Avvik).count() == før


def test_unknown_avvik_gives_404(client):
    login(client, "felttekniker")
    r = client.get("/avvik/999999")
    assert r.status_code == 404
    assert "Fant ikke siden" in r.text


def test_html_is_escaped(client):
    login(client, "felttekniker")
    r = client.post(
        "/avvik/ny", data=gyldig_skjema(tittel="<script>alert(1)</script>")
    )
    assert r.status_code == 200
    assert "<script>alert(1)</script>" not in r.text
    assert "&lt;script&gt;" in r.text
