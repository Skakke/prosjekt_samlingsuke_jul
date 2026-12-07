"""Faglige vurderinger i samme sak (kundens steg 03–05)."""

import pytest
from sqlalchemy import select

from avvik_banenor.db import SessionLocal
from avvik_banenor.models import HendelseType, Risiko, Vurdering, VurderingType
from tests.conftest import login
from tests.test_saksbehandling import S, endre, hendelser, legg_til, tildel


@pytest.fixture
def sak(client):
    """En sak med feltingeniør som ansvarlig og geolog, felttekniker og kvalitetsingeniør som deltakere."""
    login(client, "felttekniker")
    r = client.post(
        "/avvik/ny",
        data={
            "tittel": "Vurdering-test",
            "beskrivelse": "Ustabil skråning",
            "lokasjon": "km 12",
            "omrade_id": "2",
            "kategori_id": "1",
            "alvorlighet_id": "2",
        },
        follow_redirects=False,
    )
    avvik_id = int(r.headers["location"].rsplit("/", 1)[1])
    login(client, "driftskoordinator")
    tildel(client, avvik_id, "feltingenior")
    for rolle in ("geolog", "felttekniker", "kvalitetsingenior"):
        legg_til(client, avvik_id, rolle)
    return avvik_id


def vurder(client, avvik_id, **data):
    return client.post(f"/avvik/{avvik_id}/vurderinger", data=data, follow_redirects=False)


def vurderinger(avvik_id):
    with SessionLocal() as db:
        return list(db.scalars(select(Vurdering).where(Vurdering.avvik_id == avvik_id)))


def test_geolog_adds_geological_assessment(client, sak):
    login(client, "geolog")
    r = vurder(
        client, sak,
        funn="Skråningen er vannmettet, fare for utglidning.",
        risiko="hoy",
        anbefalt_tiltak="Sperr sporet til drenering er etablert.",
    )
    assert r.status_code == 303
    [v] = vurderinger(sak)
    assert v.type == VurderingType.GEOLOGISK
    assert v.risiko == Risiko.HOY
    assert v.godkjent is None
    assert hendelser(sak)[-1] == HendelseType.VURDERING

    r = client.get(f"/avvik/{sak}")
    assert "Geologisk vurdering er lagret" in r.text
    assert "Risiko: Høy" in r.text
    assert "Sperr sporet til drenering" in r.text
    assert "Vurdering:</strong> Geologisk vurdering" in r.text


def test_type_follows_role(client, sak):
    for rolle, type in [
        ("feltingenior", VurderingType.TEKNISK),
        ("felttekniker", VurderingType.UTFORT_TILTAK),
        ("kvalitetsingenior", VurderingType.KVALITETSKONTROLL),
    ]:
        login(client, rolle)
        vurder(client, sak, funn=f"Fra {rolle}", risiko="lav", godkjent="ja")
    typer = {v.funn: v.type for v in vurderinger(sak)}
    assert typer == {
        "Fra feltingenior": VurderingType.TEKNISK,
        "Fra felttekniker": VurderingType.UTFORT_TILTAK,
        "Fra kvalitetsingenior": VurderingType.KVALITETSKONTROLL,
    }


def test_irrelevant_fields_are_ignored(client, sak):
    """Felttekniker (utført tiltak) kan ikke sette risiko eller godkjenning, heller ikke ved å manipulere skjemaet."""
    login(client, "felttekniker")
    vurder(client, sak, funn="Skinne byttet", risiko="hoy", godkjent="ja", anbefalt_tiltak="x")
    [v] = vurderinger(sak)
    assert (v.risiko, v.godkjent, v.anbefalt_tiltak) == (None, None, None)


def test_quality_control_records_approval(client, sak):
    login(client, "kvalitetsingenior")
    vurder(client, sak, funn="Mangler bilde etter utført arbeid.", godkjent="nei")
    [v] = vurderinger(sak)
    assert v.godkjent is False
    assert "✗ Ikke godkjent" in client.get(f"/avvik/{sak}").text


def test_validation_keeps_input(client, sak):
    login(client, "geolog")
    r = vurder(client, sak, funn="", risiko="", anbefalt_tiltak="Mitt forslag til tiltak")
    assert r.status_code == 422
    assert "Beskriv funn og vurdering" in r.text
    assert "Velg risikonivå" in r.text
    assert "Mitt forslag til tiltak" in r.text
    assert vurderinger(sak) == []


def test_quality_control_requires_approval_choice(client, sak):
    login(client, "kvalitetsingenior")
    r = vurder(client, sak, funn="Sjekket")
    assert r.status_code == 422
    assert "Velg om dokumentasjonen er godkjent" in r.text


def test_invalid_risk_value(client, sak):
    login(client, "geolog")
    assert vurder(client, sak, funn="x", risiko="ekstrem").status_code == 422


@pytest.mark.parametrize("rolle", ["driftskoordinator", "ledelse"])
def test_roles_without_assessment_type(client, sak, rolle):
    login(client, rolle)
    assert vurder(client, sak, funn="x", risiko="lav").status_code == 403
    assert "vurderingsskjema" not in client.get(f"/avvik/{sak}").text


def test_must_be_involved(client):
    """En geolog som ikke er lagt til i saken, kan ikke vurdere den."""
    login(client, "felttekniker")
    r = client.post(
        "/avvik/ny",
        data={"tittel": "Ikke involvert", "beskrivelse": "x", "lokasjon": "x",
              "omrade_id": "1", "kategori_id": "1", "alvorlighet_id": "3"},
        follow_redirects=False,
    )
    avvik_id = int(r.headers["location"].rsplit("/", 1)[1])
    login(client, "geolog")
    assert vurder(client, avvik_id, funn="x", risiko="lav").status_code == 403
    assert "vurderingsskjema" not in client.get(f"/avvik/{avvik_id}").text


def test_no_assessments_on_closed_case(client, sak):
    login(client, "feltingenior")
    endre(client, sak, S.TILDELT, S.UNDER_UTFORELSE)
    endre(client, sak, S.UNDER_UTFORELSE, S.TIL_KONTROLL)
    login(client, "driftskoordinator")
    endre(client, sak, S.TIL_KONTROLL, S.LUKKET)
    login(client, "geolog")
    assert vurder(client, sak, funn="for sent", risiko="lav").status_code == 403


def test_form_shows_right_fields_per_role(client, sak):
    login(client, "geolog")
    r = client.get(f"/avvik/{sak}").text
    assert 'name="risiko"' in r and 'name="anbefalt_tiltak"' in r and 'name="godkjent"' not in r
    login(client, "kvalitetsingenior")
    r = client.get(f"/avvik/{sak}").text
    assert 'name="godkjent"' in r and 'name="risiko"' not in r
    login(client, "felttekniker")
    r = client.get(f"/avvik/{sak}").text
    assert "Hva er gjort?" in r and 'name="risiko"' not in r
