"""Authentication (who are you?) and role-based access control (what may you do?).

Usage in a route:

    @router.get("/avvik")
    def list_avvik(user: CurrentUser): ...           # any logged-in user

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

# --- Who may do what (one place, used by routes, menu and templates) ---------

# Everyone who works with the cases can register. Ledelse only has read access.
KAN_REGISTRERE = (
    Rolle.FELTTEKNIKER,
    Rolle.FELTINGENIOR,
    Rolle.GEOLOG,
    Rolle.KVALITETSINGENIOR,
    Rolle.DRIFTSKOORDINATOR,
)

# Used when the e-mail does not exist, so a failed login takes the same time
# whether or not the user exists (prevents finding valid e-mails by timing).
_DUMMY_HASH = hash_password("dummy-password-for-timing")


class NotAuthenticated(Exception):
    """Raised when a page requires login. Handled in main.py (redirect to /login)."""


class Forbidden(Exception):
    """Raised when the user lacks the required role. Handled in main.py (403 page)."""


def authenticate(db: DbSession, epost: str, passord: str) -> Bruker | None:
    user = db.scalar(select(Bruker).where(Bruker.epost == epost.strip().lower()))
    if user is None:
        verify_password(passord, _DUMMY_HASH)
        return None
    if not verify_password(passord, user.passord_hash):
        return None
    return user


def login_session(request: Request, user: Bruker) -> None:
    request.session.clear()  # drop any old session data
    request.session[SESSION_USER_KEY] = user.id


def logout_session(request: Request) -> None:
    request.session.clear()


def get_optional_user(request: Request, db: DbSession) -> Bruker | None:
    user_id = request.session.get(SESSION_USER_KEY)
    if user_id is None:
        return None
    user = db.get(Bruker, user_id)
    if user is None:  # user deleted after login
        request.session.clear()
        return None
    request.state.user = user  # makes `current_user` available in templates
    return user


def get_current_user(user: Annotated[Bruker | None, Depends(get_optional_user)]) -> Bruker:
    if user is None:
        raise NotAuthenticated()
    return user


OptionalUser = Annotated[Bruker | None, Depends(get_optional_user)]
CurrentUser = Annotated[Bruker, Depends(get_current_user)]


def require_roles(*roles: Rolle):
    """Dependency factory: allow only users with one of the given roles."""

    def checker(user: CurrentUser) -> Bruker:
        if user.rolle not in roles:
            raise Forbidden()
        return user

    return checker
