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
    """Punktene i toppmenyen for denne brukeren. Bare sider rollen har tilgang til vises."""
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

VURDERING_NAVN = {
    "teknisk": "Teknisk vurdering",
    "geologisk": "Geologisk vurdering",
    "kvalitetskontroll": "Kvalitetskontroll",
    "utfort_tiltak": "Utført tiltak",
}

RISIKO_NAVN = {"lav": "Lav", "middels": "Middels", "hoy": "Høy"}

FLASH_KEY = "flash"


def flash(request: Request, tekst: str, type: str = "ok") -> None:
    """Melding som vises én gang på neste side (etter en videresending). type: ok | feil."""
    # Tilordne på nytt (ikke .append) så sesjons-middlewaren oppdager endringen.
    request.session[FLASH_KEY] = [*request.session.get(FLASH_KEY, []), {"tekst": tekst, "type": type}]


def _user_context(request: Request) -> dict:
    user = getattr(request.state, "user", None)
    meldinger = request.session.pop(FLASH_KEY, []) if "session" in request.scope else []
    return {"current_user": user, "meny": _meny(request, user), "meldinger": meldinger}


templates = Jinja2Templates(directory=TEMPLATES_DIR, context_processors=[_user_context])
templates.env.filters["rolle_navn"] = lambda v: ROLLE_NAVN.get(str(v), str(v))
templates.env.filters["status_navn"] = lambda v: STATUS_NAVN.get(str(v), str(v))
templates.env.filters["vurdering_navn"] = lambda v: VURDERING_NAVN.get(str(v), str(v))
templates.env.filters["risiko_navn"] = lambda v: RISIKO_NAVN.get(str(v), str(v))
templates.env.filters["hendelse_navn"] = lambda v: HENDELSE_NAVN.get(str(v), str(v))


def _tidspunkt(dt) -> str:
    """Norsk dato og tid i Oslo-tid, f.eks. 01.12.2026 kl. 21:40."""
    return dt.astimezone(_OSLO).strftime("%d.%m.%Y kl. %H:%M") if dt else ""


templates.env.filters["tidspunkt"] = _tidspunkt
