"""Autentisering (hvem er du?) og rollebasert tilgangskontroll (hva får du gjøre?).

Bruk i en rute:

    @router.get("/avvik")
    def list_avvik(user: CurrentUser): ...           # alle innloggede brukere

    @router.post("/avvik/{id}/tildel")
    def assign(user: Annotated[Bruker, Depends(require_roles(Rolle.DRIFTSKOORDINATOR))]): ...
"""

from typing import Annotated

from fastapi import Depends, Request
from sqlalchemy import select

from avvik_banenor.db import DbSession
from avvik_banenor.models import Bruker, Rolle
from avvik_banenor.security import hash_password, verify_password

SESSION_USER_KEY = "user_id"

# --- Hvem får gjøre hva (ett sted, brukes av ruter, meny og maler) ----------

# Alle som jobber med sakene kan registrere. Ledelsen har bare lesetilgang.
KAN_REGISTRERE = (
    Rolle.FELTTEKNIKER,
    Rolle.FELTINGENIOR,
    Rolle.GEOLOG,
    Rolle.KVALITETSINGENIOR,
    Rolle.DRIFTSKOORDINATOR,
)

# Brukes når e-posten ikke finnes, slik at en mislykket innlogging tar like lang tid
# uansett om brukeren finnes (hindrer at gyldige e-poster kan finnes via tidsbruk).
_DUMMY_HASH = hash_password("dummy-password-for-timing")


class NotAuthenticated(Exception):
    """Kastes når en side krever innlogging. Håndteres i main.py (videresending til /login)."""


class Forbidden(Exception):
    """Kastes når brukeren mangler nødvendig rolle. Håndteres i main.py (403-side)."""


def authenticate(db: DbSession, epost: str, passord: str) -> Bruker | None:
    user = db.scalar(select(Bruker).where(Bruker.epost == epost.strip().lower()))
    if user is None:
        verify_password(passord, _DUMMY_HASH)
        return None
    if not verify_password(passord, user.passord_hash):
        return None
    return user


def login_session(request: Request, user: Bruker) -> None:
    request.session.clear()  # fjern eventuelle gamle sesjonsdata
    request.session[SESSION_USER_KEY] = user.id


def logout_session(request: Request) -> None:
    request.session.clear()


def get_optional_user(request: Request, db: DbSession) -> Bruker | None:
    user_id = request.session.get(SESSION_USER_KEY)
    if user_id is None:
        return None
    user = db.get(Bruker, user_id)
    if user is None:  # brukeren er slettet etter innlogging
        request.session.clear()
        return None
    request.state.user = user  # gjør `current_user` tilgjengelig i malene
    return user


def get_current_user(user: Annotated[Bruker | None, Depends(get_optional_user)]) -> Bruker:
    if user is None:
        raise NotAuthenticated()
    return user


OptionalUser = Annotated[Bruker | None, Depends(get_optional_user)]
CurrentUser = Annotated[Bruker, Depends(get_current_user)]


def require_roles(*roles: Rolle):
    """Lager en avhengighet som bare slipper inn brukere med en av de gitte rollene."""

    def checker(user: CurrentUser) -> Bruker:
        if user.rolle not in roles:
            raise Forbidden()
        return user

    return checker
