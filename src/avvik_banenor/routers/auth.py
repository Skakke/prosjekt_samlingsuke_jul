from typing import Annotated
from urllib.parse import urlsplit

from fastapi import APIRouter, Form, Request, status
from fastapi.responses import HTMLResponse, RedirectResponse

from avvik_banenor.auth import OptionalUser, authenticate, login_session, logout_session
from avvik_banenor.db import DbSession
from avvik_banenor.templating import templates

router = APIRouter(tags=["auth"])


def _safe_next(next_url: str | None) -> str:
    """Tillat bare videresending til stier på dette nettstedet (hindrer åpen videresending)."""
    if not next_url:
        return "/"
    parts = urlsplit(next_url)
    if parts.scheme or parts.netloc or not next_url.startswith("/") or next_url.startswith("//"):
        return "/"
    return next_url


@router.get("/login", response_class=HTMLResponse)
def login_form(request: Request, user: OptionalUser, next: str | None = None):
    if user is not None:
        return RedirectResponse(_safe_next(next), status_code=status.HTTP_303_SEE_OTHER)
    return templates.TemplateResponse(
        request, "login.html", {"title": "Logg inn", "next": _safe_next(next)}
    )


@router.post("/login", response_class=HTMLResponse)
def login(
    request: Request,
    db: DbSession,
    epost: Annotated[str, Form()],
    passord: Annotated[str, Form()],
    next: Annotated[str, Form()] = "/",
):
    user = authenticate(db, epost, passord)
    if user is None:
        return templates.TemplateResponse(
            request,
            "login.html",
            {
                "title": "Logg inn",
                "next": _safe_next(next),
                "epost": epost,
                "error": "Feil e-post eller passord.",
            },
            status_code=status.HTTP_401_UNAUTHORIZED,
        )
    login_session(request, user)
    return RedirectResponse(_safe_next(next), status_code=status.HTTP_303_SEE_OTHER)


@router.post("/logout")
def logout(request: Request):
    logout_session(request)
    return RedirectResponse("/login", status_code=status.HTTP_303_SEE_OTHER)
