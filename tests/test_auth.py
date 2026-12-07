from fastapi import APIRouter, Depends

from avvik_banenor.auth import require_roles
from avvik_banenor.main import app
from avvik_banenor.models import Rolle
from tests.conftest import login

# En rute som bare finnes i testene, for å sjekke rollebasert tilgang.
_router = APIRouter()


@_router.get("/_test/kun-koordinator")
def _kun_koordinator(user=Depends(require_roles(Rolle.DRIFTSKOORDINATOR))):
    return {"ok": True}


app.include_router(_router)


def test_unauthenticated_user_is_redirected_to_login(client):
    r = client.get("/", follow_redirects=False)
    assert r.status_code == 303
    assert r.headers["location"] == "/login?next=/"


def test_login_page_renders(client):
    r = client.get("/login")
    assert r.status_code == 200
    assert 'name="epost"' in r.text


def test_login_with_correct_password(client):
    r = login(client, "felttekniker")
    assert r.status_code == 303
    assert r.headers["location"] == "/"
    r = client.get("/")
    assert r.status_code == 200
    assert "Felttekniker" in r.text


def test_login_with_wrong_password(client):
    r = login(client, "felttekniker", passord="feil")
    assert r.status_code == 401
    assert "Feil e-post eller passord" in r.text
    assert client.get("/", follow_redirects=False).status_code == 303


def test_login_with_unknown_email(client):
    r = client.post("/login", data={"epost": "finnes@ikke.no", "passord": "x"})
    assert r.status_code == 401


def test_email_is_case_insensitive(client):
    r = client.post(
        "/login",
        data={"epost": "  Geolog@Test.no ", "passord": "passord"},
        follow_redirects=False,
    )
    assert r.status_code == 303


def test_logout(client):
    login(client, "ledelse")
    r = client.post("/logout", follow_redirects=False)
    assert r.headers["location"] == "/login"
    assert client.get("/", follow_redirects=False).status_code == 303


def test_next_redirects_back_after_login(client):
    r = client.post(
        "/login",
        data={"epost": "ledelse@test.no", "passord": "passord", "next": "/noe?x=1"},
        follow_redirects=False,
    )
    assert r.headers["location"] == "/noe?x=1"


def test_next_cannot_redirect_to_other_site(client):
    for evil in ["https://evil.example", "//evil.example", "evil"]:
        r = client.post(
            "/login",
            data={"epost": "ledelse@test.no", "passord": "passord", "next": evil},
            follow_redirects=False,
        )
        assert r.headers["location"] == "/", evil


def test_role_allowed(client):
    login(client, "driftskoordinator")
    assert client.get("/_test/kun-koordinator").status_code == 200


def test_role_forbidden(client):
    login(client, "felttekniker")
    r = client.get("/_test/kun-koordinator")
    assert r.status_code == 403
    assert "Ingen tilgang" in r.text


def test_role_requires_login(client):
    r = client.get("/_test/kun-koordinator", follow_redirects=False)
    assert r.status_code == 303
