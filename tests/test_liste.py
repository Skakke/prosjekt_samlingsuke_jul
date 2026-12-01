from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy import select, update

from avvik_banenor.db import SessionLocal
from avvik_banenor.models import Avvik, AvvikStatus, Bruker
from tests.conftest import login


def opprett(client, **felt):
    data = {
        "tittel": "Testavvik",
        "beskrivelse": "Beskrivelse",
        "lokasjon": "Et sted",
        "omrade_id": "1",
        "kategori_id": "1",
        "alvorlighet_id": "3",
    }
    data.update(felt)
    r = client.post("/avvik/ny", data=data, follow_redirects=False)
    assert r.status_code == 303, r.text
    return int(r.headers["location"].rsplit("/", 1)[1])


@pytest.fixture
def data(client):
    """A few avvik with distinct, searchable titles."""
    login(client, "felttekniker")
    ids = {
        "kritisk": opprett(client, tittel="Liste-kritisk solslyng", alvorlighet_id="1", omrade_id="2"),
        "lav": opprett(client, tittel="Liste-lav vegetasjon", alvorlighet_id="4", omrade_id="3"),
        "lukket": opprett(client, tittel="Liste-lukket gjerde", alvorlighet_id="2"),
    }
    with SessionLocal() as db:
        db.execute(update(Avvik).where(Avvik.id == ids["lukket"]).values(status=AvvikStatus.LUKKET))
        db.commit()
    return ids


def titler(r):
    return [t for t in ("Liste-kritisk", "Liste-lav", "Liste-lukket") if t in r.text]


def test_list_requires_login(client):
    assert client.get("/avvik", follow_redirects=False).status_code == 303


def test_home_redirects_to_list(client):
    login(client, "ledelse")
    r = client.get("/", follow_redirects=False)
    assert r.headers["location"] == "/avvik"


def test_all_roles_can_see_list(client):
    for rolle in ("felttekniker", "geolog", "driftskoordinator", "ledelse"):
        login(client, rolle)
        assert client.get("/avvik").status_code == 200


def test_closed_hidden_by_default(client, data):
    r = client.get("/avvik?q=Liste-")
    assert titler(r) == ["Liste-kritisk", "Liste-lav"]


def test_status_all_includes_closed(client, data):
    r = client.get("/avvik?q=Liste-&status=alle")
    assert "Liste-lukket" in r.text


def test_filter_by_status(client, data):
    r = client.get("/avvik?q=Liste-&status=lukket")
    assert titler(r) == ["Liste-lukket"]


def test_search_is_case_insensitive(client, data):
    r = client.get("/avvik?q=SOLSLYNG")
    assert titler(r) == ["Liste-kritisk"]


def test_search_by_id(client, data):
    r = client.get(f"/avvik?q=%23{data['lav']}")
    assert "Liste-lav" in r.text


def test_search_wildcards_are_literal(client, data):
    """% and _ are not SQL wildcards in the search box."""
    r = client.get("/avvik?q=%25")
    assert titler(r) == []


def test_filter_by_area(client, data):
    r = client.get("/avvik?q=Liste-&omrade=3")
    assert titler(r) == ["Liste-lav"]


def test_sort_by_severity(client, data):
    r = client.get("/avvik?q=Liste-&sort=alvorlighet")
    assert r.text.index("Liste-kritisk") < r.text.index("Liste-lav")


def test_sort_oldest_first(client, data):
    r = client.get("/avvik?q=Liste-&sort=eldste")
    assert r.text.index("Liste-kritisk") < r.text.index("Liste-lav")
    r = client.get("/avvik?q=Liste-&sort=nyeste")
    assert r.text.index("Liste-lav") < r.text.index("Liste-kritisk")


def test_bad_params_fall_back_to_defaults(client, data):
    r = client.get("/avvik?omrade=abc&status=tull&sort=drop+table&side=-5")
    assert r.status_code == 200


def test_mine_shows_only_my_cases(client, data):
    login(client, "geolog")
    opprett(client, tittel="Liste-geolog egen sak")
    r = client.get("/avvik?mine=1&q=Liste-")
    assert titler(r) == []
    assert "Liste-geolog egen sak" in r.text


def test_over_deadline_is_marked(client, data):
    with SessionLocal() as db:
        db.execute(
            update(Avvik)
            .where(Avvik.id == data["kritisk"])
            .values(opprettet=datetime.now(UTC) - timedelta(days=2))
        )
        db.commit()
    r = client.get("/avvik?q=solslyng")
    assert "Over frist" in r.text
    r = client.get("/avvik?q=vegetasjon")
    assert "Over frist" not in r.text


def test_pagination(client):
    login(client, "felttekniker")
    for i in range(26):
        opprett(client, tittel=f"Side-test {i}")
    r = client.get("/avvik?q=Side-test")
    assert "26 avvik" in r.text
    assert "side 1 av 2" in r.text
    assert "side=2" in r.text
    r = client.get("/avvik?q=Side-test&side=2")
    assert "side 2 av 2" in r.text


# --- Top menu -----------------------------------------------------------------


def test_menu_marks_current_page(client):
    login(client, "felttekniker")
    r = client.get("/avvik")
    assert '<a href="/avvik" aria-current="page">Alle avvik</a>' in r.text
    r = client.get("/avvik?mine=1")
    assert '<a href="/avvik?mine=1" aria-current="page">Mine saker</a>' in r.text


def test_menu_hides_register_for_ledelse(client):
    login(client, "ledelse")
    r = client.get("/avvik")
    assert "Mine saker" in r.text
    assert "/avvik/ny" not in r.text


def test_menu_shows_register_for_felttekniker(client):
    login(client, "felttekniker")
    assert 'href="/avvik/ny"' in client.get("/avvik").text


def test_no_menu_on_login_page(client):
    r = client.get("/login")
    assert "Hovedmeny" not in r.text
