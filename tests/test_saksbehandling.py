"""Tildeling, deltakere og statusflyt (kundens steg 02–05)."""

import pytest
from sqlalchemy import select

from avvik_banenor.db import SessionLocal
from avvik_banenor.models import Avvik, AvvikHendelse, AvvikStatus, Bruker, HendelseType
from tests.conftest import login

S = AvvikStatus


def bruker_id(rolle: str) -> int:
    with SessionLocal() as db:
        return db.scalar(select(Bruker.id).where(Bruker.epost == f"{rolle}@test.no"))


def status(avvik_id: int) -> AvvikStatus:
    with SessionLocal() as db:
        return db.get(Avvik, avvik_id).status


def hendelser(avvik_id: int) -> list[HendelseType]:
    with SessionLocal() as db:
        return list(
            db.scalars(
                select(AvvikHendelse.type)
                .where(AvvikHendelse.avvik_id == avvik_id)
                .order_by(AvvikHendelse.id)
            )
        )


@pytest.fixture
def avvik_id(client):
    login(client, "felttekniker")
    r = client.post(
        "/avvik/ny",
        data={
            "tittel": "Saksbehandling-test",
            "beskrivelse": "Skade ved sporområde",
            "lokasjon": "Område 2, km 10",
            "omrade_id": "2",
            "kategori_id": "1",
            "alvorlighet_id": "2",
        },
        follow_redirects=False,
    )
    return int(r.headers["location"].rsplit("/", 1)[1])


def legg_til(client, avvik_id, rolle):
    return client.post(
        f"/avvik/{avvik_id}/deltakere", data={"bruker_id": bruker_id(rolle)},
        follow_redirects=False,
    )


def tildel(client, avvik_id, rolle):
    return client.post(
        f"/avvik/{avvik_id}/ansvarlig", data={"ansvarlig_id": bruker_id(rolle)},
        follow_redirects=False,
    )


def endre(client, avvik_id, fra, til, kommentar=""):
    return client.post(
        f"/avvik/{avvik_id}/status",
        data={"fra": fra.value, "til": til.value, "kommentar": kommentar},
        follow_redirects=False,
    )


# --- Tildeling ---------------------------------------------------------------------


def test_coordinator_assigns_and_status_becomes_tildelt(client, avvik_id):
    login(client, "driftskoordinator")
    r = tildel(client, avvik_id, "feltingenior")
    assert r.status_code == 303
    assert status(avvik_id) == S.TILDELT
    assert hendelser(avvik_id)[-2:] == [HendelseType.TILDELING, HendelseType.STATUSENDRING]

    r = client.get(f"/avvik/{avvik_id}")
    assert "Ingrid Feltingeniør er satt som ansvarlig" in r.text  # flash-melding
    assert "Ansvarlig:</strong> Ingrid Feltingeniør" in r.text  # historikk


def test_flash_is_shown_only_once(client, avvik_id):
    login(client, "driftskoordinator")
    tildel(client, avvik_id, "feltingenior")
    assert "er satt som ansvarlig" in client.get(f"/avvik/{avvik_id}").text
    assert "er satt som ansvarlig" not in client.get(f"/avvik/{avvik_id}").text


def test_change_responsible_keeps_status(client, avvik_id):
    login(client, "driftskoordinator")
    tildel(client, avvik_id, "feltingenior")
    tildel(client, avvik_id, "geolog")
    assert status(avvik_id) == S.TILDELT
    assert "(tidligere Ingrid Feltingeniør)" in client.get(f"/avvik/{avvik_id}").text


@pytest.mark.parametrize("rolle", ["felttekniker", "geolog", "ledelse"])
def test_only_coordinator_can_assign(client, avvik_id, rolle):
    login(client, rolle)
    assert tildel(client, avvik_id, "geolog").status_code == 403
    assert status(avvik_id) == S.NY


def test_ledelse_cannot_be_responsible(client, avvik_id):
    login(client, "driftskoordinator")
    tildel(client, avvik_id, "ledelse")
    assert status(avvik_id) == S.NY
    assert "gyldig fagperson" in client.get(f"/avvik/{avvik_id}").text


def test_add_participant_from_other_role(client, avvik_id):
    login(client, "driftskoordinator")
    legg_til(client, avvik_id, "geolog")
    r = client.get(f"/avvik/{avvik_id}")
    assert "Deltaker lagt til:</strong> Geir Geolog" in r.text


def test_participant_cannot_be_added_twice(client, avvik_id):
    login(client, "driftskoordinator")
    legg_til(client, avvik_id, "geolog")
    legg_til(client, avvik_id, "geolog")
    assert "deltar allerede" in client.get(f"/avvik/{avvik_id}").text
    assert hendelser(avvik_id).count(HendelseType.DELTAKER_LAGT_TIL) == 1


def test_participant_sees_case_in_mine(client, avvik_id):
    login(client, "driftskoordinator")
    legg_til(client, avvik_id, "geolog")
    login(client, "geolog")
    assert "Saksbehandling-test" in client.get("/avvik?mine=1").text


# --- Hele flyten (kundens eksempel, steg 01–05) -----------------------------------


def test_full_flow(client, avvik_id):
    login(client, "driftskoordinator")
    tildel(client, avvik_id, "feltingenior")
    legg_til(client, avvik_id, "geolog")
    legg_til(client, avvik_id, "felttekniker")
    legg_til(client, avvik_id, "kvalitetsingenior")

    login(client, "feltingenior")  # ansvarlig
    endre(client, avvik_id, S.TILDELT, S.UNDER_VURDERING)
    assert status(avvik_id) == S.UNDER_VURDERING

    login(client, "geolog")  # deltaker
    endre(client, avvik_id, S.UNDER_VURDERING, S.UNDER_UTFORELSE)
    assert status(avvik_id) == S.UNDER_UTFORELSE

    login(client, "felttekniker")  # deltaker, dokumenterer utført arbeid
    endre(client, avvik_id, S.UNDER_UTFORELSE, S.TIL_KONTROLL, "Skinne byttet")
    assert status(avvik_id) == S.TIL_KONTROLL

    login(client, "kvalitetsingenior")  # avviser én gang
    endre(client, avvik_id, S.TIL_KONTROLL, S.UNDER_UTFORELSE, "Mangler bilde av utført arbeid")
    assert status(avvik_id) == S.UNDER_UTFORELSE

    login(client, "felttekniker")
    endre(client, avvik_id, S.UNDER_UTFORELSE, S.TIL_KONTROLL)

    login(client, "driftskoordinator")  # lukker
    endre(client, avvik_id, S.TIL_KONTROLL, S.LUKKET)
    assert status(avvik_id) == S.LUKKET

    r = client.get(f"/avvik/{avvik_id}")
    assert "Mangler bilde av utført arbeid" in r.text
    assert "Neste steg" not in r.text  # lukket: ingen flere handlinger
    assert f"/avvik/{avvik_id}/ansvarlig" not in r.text  # ingen tildelingsskjema når saken er lukket


# --- Regler ------------------------------------------------------------------------


@pytest.fixture
def tildelt(client, avvik_id):
    login(client, "driftskoordinator")
    tildel(client, avvik_id, "feltingenior")
    return avvik_id


def test_not_involved_cannot_change_status(client, tildelt):
    login(client, "geolog")  # verken ansvarlig eller deltaker
    r = endre(client, tildelt, S.TILDELT, S.UNDER_VURDERING)
    assert r.status_code == 403
    assert status(tildelt) == S.TILDELT


def test_ledelse_is_read_only(client, tildelt):
    login(client, "ledelse")
    assert endre(client, tildelt, S.TILDELT, S.UNDER_VURDERING).status_code == 403
    assert "Neste steg" not in client.get(f"/avvik/{tildelt}").text


def test_invalid_transition_rejected(client, tildelt):
    login(client, "driftskoordinator")
    endre(client, tildelt, S.TILDELT, S.LUKKET)  # kan ikke hoppe rett til lukket
    assert status(tildelt) == S.TILDELT
    assert "ikke tillatt" in client.get(f"/avvik/{tildelt}").text


def test_stale_page_is_rejected(client, tildelt):
    """To personer har siden åpen: den andre endringen skal ikke overskrive den første."""
    login(client, "driftskoordinator")
    endre(client, tildelt, S.TILDELT, S.UNDER_VURDERING)
    endre(client, tildelt, S.TILDELT, S.UNDER_UTFORELSE)  # basert på gammel side
    assert status(tildelt) == S.UNDER_VURDERING
    assert "endret av noen andre" in client.get(f"/avvik/{tildelt}").text


def test_escalation_requires_comment(client, tildelt):
    login(client, "driftskoordinator")
    endre(client, tildelt, S.TILDELT, S.ESKALERT)
    assert status(tildelt) == S.TILDELT
    endre(client, tildelt, S.TILDELT, S.ESKALERT, "Rasfare, må prioriteres")
    assert status(tildelt) == S.ESKALERT
    assert hendelser(tildelt)[-1] == HendelseType.ESKALERING


def test_only_coordinator_escalates_and_closes(client, tildelt):
    login(client, "feltingenior")  # ansvarlig, men ikke koordinator
    assert endre(client, tildelt, S.TILDELT, S.ESKALERT, "x").status_code == 403


def test_only_quality_engineer_approves(client, tildelt):
    login(client, "driftskoordinator")
    legg_til(client, tildelt, "kvalitetsingenior")
    login(client, "feltingenior")
    endre(client, tildelt, S.TILDELT, S.UNDER_UTFORELSE)
    endre(client, tildelt, S.UNDER_UTFORELSE, S.TIL_KONTROLL)
    # Ansvarlig feltingeniør kan ikke godkjenne sitt eget arbeid.
    assert endre(client, tildelt, S.TIL_KONTROLL, S.UNDER_UTFORELSE, "x").status_code == 403


def test_buttons_match_permissions(client, tildelt):
    login(client, "feltingenior")
    r = client.get(f"/avvik/{tildelt}")
    assert "Send til faglig vurdering" in r.text
    assert "Start utførelse" in r.text
    assert "Eskaler" not in r.text
    login(client, "driftskoordinator")
    assert "Eskaler" in client.get(f"/avvik/{tildelt}").text


def test_garbage_status_values(client, tildelt):
    login(client, "driftskoordinator")
    r = client.post(f"/avvik/{tildelt}/status", data={"fra": "x", "til": "'; drop table avvik"})
    assert r.status_code == 200  # sendt tilbake med en feilmelding
    assert "Ugyldig status" in r.text


def test_unknown_avvik_404(client):
    login(client, "driftskoordinator")
    assert client.post("/avvik/999999/ansvarlig", data={"ansvarlig_id": "1"}).status_code == 404
