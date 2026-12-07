from urllib.parse import quote

from fastapi import FastAPI, Request, status
from fastapi.exception_handlers import http_exception_handler
from fastapi.responses import RedirectResponse
from fastapi.staticfiles import StaticFiles
from starlette.exceptions import HTTPException as StarletteHTTPException
from sqlalchemy import text
from starlette.middleware.sessions import SessionMiddleware

from avvik_banenor.auth import Forbidden, NotAuthenticated
from avvik_banenor.config import STATIC_DIR, settings
from avvik_banenor.db import DbSession
from avvik_banenor.routers import auth, avvik, pages
from avvik_banenor.templating import templates

app = FastAPI(title="Avvik Bane NOR")

app.add_middleware(
    SessionMiddleware,
    secret_key=settings.secret_key,
    session_cookie="avvik_session",
    max_age=60 * 60 * 12,  # 12 timer: ett skift
    same_site="lax",  # cookien sendes ikke ved POST fra andre nettsteder (enkel CSRF-beskyttelse)
    https_only=settings.session_https_only,
)

app.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")
app.include_router(auth.router)
app.include_router(pages.router)
app.include_router(avvik.router)


@app.exception_handler(NotAuthenticated)
def redirect_to_login(request: Request, exc: NotAuthenticated):
    target = request.url.path
    if request.url.query:
        target += "?" + request.url.query
    return RedirectResponse(
        f"/login?next={quote(target)}", status_code=status.HTTP_303_SEE_OTHER
    )


@app.exception_handler(Forbidden)
def forbidden(request: Request, exc: Forbidden):
    return templates.TemplateResponse(
        request,
        "403.html",
        {"title": "Ingen tilgang"},
        status_code=status.HTTP_403_FORBIDDEN,
    )


@app.exception_handler(StarletteHTTPException)
async def not_found(request: Request, exc: StarletteHTTPException):
    if exc.status_code == status.HTTP_404_NOT_FOUND:
        return templates.TemplateResponse(
            request, "404.html", {"title": "Fant ikke siden"}, status_code=404
        )
    return await http_exception_handler(request, exc)


@app.get("/health", tags=["meta"])
def health(db: DbSession) -> dict[str, str]:
    db.execute(text("SELECT 1"))
    return {"status": "ok", "database": "ok"}
