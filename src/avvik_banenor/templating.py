from zoneinfo import ZoneInfo

from fastapi import Request
from fastapi.templating import Jinja2Templates

from avvik_banenor.auth import KAN_REGISTRERE
from avvik_banenor.config import TEMPLATES_DIR

_OSLO = ZoneInfo("Europe/Oslo")

ROLLE_NAVN = {
    "felttekniker": "Felttekniker",
    "feltingenior": "Feltingeniør",
    "geolog": "Geolog",
    "kvalitetsingenior": "Kvalitetsingeniør",
    "driftskoordinator": "Driftskoordinator",
    "ledelse": "Ledelse",
}

STATUS_NAVN = {
    "ny": "Ny",
    "tildelt": "Tildelt",
    "under_vurdering": "Under vurdering",
    "under_utforelse": "Under utførelse",
    "til_kontroll": "Til kontroll",
    "eskalert": "Eskalert",
    "lukket": "Lukket",
}

HENDELSE_NAVN = {
    "opprettet": "Registrert",
    "statusendring": "Status endret",
    "tildeling": "Tildelt",
    "deltaker_lagt_til": "Deltaker lagt til",
    "alvorlighet_endret": "Alvorlighet endret",
    "vurdering": "Vurdering",
    "kommentar": "Kommentar",
    "eskalering": "Eskalert",
    "vedlegg": "Vedlegg lagt til",
}


def _meny(request: Request, user) -> list[dict]:
    """Top menu items for this user. Only pages the role has access to are shown."""
    if user is None:
        return []
    path = request.url.path
    mine = request.query_params.get("mine")
    punkter = [
        {"tekst": "Alle avvik", "url": "/avvik", "aktiv": path == "/avvik" and not mine},
        {"tekst": "Mine saker", "url": "/avvik?mine=1", "aktiv": path == "/avvik" and bool(mine)},
    ]
    if user.rolle in KAN_REGISTRERE:
        punkter.append(
            {"tekst": "+ Registrer avvik", "url": "/avvik/ny", "aktiv": path == "/avvik/ny"}
        )
    return punkter


def _user_context(request: Request) -> dict:
    user = getattr(request.state, "user", None)
    return {"current_user": user, "meny": _meny(request, user)}


templates = Jinja2Templates(directory=TEMPLATES_DIR, context_processors=[_user_context])
templates.env.filters["rolle_navn"] = lambda v: ROLLE_NAVN.get(str(v), str(v))
templates.env.filters["status_navn"] = lambda v: STATUS_NAVN.get(str(v), str(v))
templates.env.filters["hendelse_navn"] = lambda v: HENDELSE_NAVN.get(str(v), str(v))


def _tidspunkt(dt) -> str:
    """Norwegian date/time in Oslo time, e.g. 01.12.2026 kl. 21:40."""
    return dt.astimezone(_OSLO).strftime("%d.%m.%Y kl. %H:%M") if dt else ""


templates.env.filters["tidspunkt"] = _tidspunkt
