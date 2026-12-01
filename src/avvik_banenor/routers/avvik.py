from typing import Annotated

from fastapi import APIRouter, Depends, File, Form, HTTPException, Request, UploadFile, status
from fastapi.responses import FileResponse, HTMLResponse, RedirectResponse
from sqlalchemy.orm import selectinload

from avvik_banenor.auth import KAN_REGISTRERE, CurrentUser, require_roles
from avvik_banenor.config import settings
from avvik_banenor.db import DbSession
from avvik_banenor.models import Avvik, AvvikHendelse, AvvikStatus, Bruker, Vedlegg
from avvik_banenor.services.avvik import (
    BILDE_TYPER,
    SORTERINGER,
    STATUS_APNE,
    AvvikFilter,
    AvvikSkjema,
    opprett_avvik,
    skjema_valg,
    sok_avvik,
)
from avvik_banenor.templating import templates

router = APIRouter(tags=["avvik"])

Registrerer = Annotated[Bruker, Depends(require_roles(*KAN_REGISTRERE))]


def _to_int(verdi: str) -> int | None:
    try:
        return int(verdi)
    except (TypeError, ValueError):
        return None


def _skjema_side(request, db, skjema=None, feil=None, status_code=200):
    return templates.TemplateResponse(
        request,
        "avvik/ny.html",
        {
            "title": "Registrer avvik",
            "skjema": skjema or AvvikSkjema(),
            "feil": feil or {},
            "bildetyper": ",".join(BILDE_TYPER),
            "max_mb": settings.max_upload_mb,
            **skjema_valg(db),
        },
        status_code=status_code,
    )


@router.get("/avvik", response_class=HTMLResponse)
def avvik_liste(
    request: Request,
    db: DbSession,
    user: CurrentUser,
    q: str = "",
    omrade: str = "",
    kategori: str = "",
    alvorlighet: str = "",
    status: str = STATUS_APNE,
    mine: str = "",
    sort: str = "alvorlighet",
    side: str = "1",
):
    # Query params are read as text so a bad value gives defaults, not a JSON error.
    f = AvvikFilter(
        q=q,
        omrade_id=_to_int(omrade),
        kategori_id=_to_int(kategori),
        alvorlighet_id=_to_int(alvorlighet),
        status=status,
        mine=bool(mine),
        sort=sort,
        side=_to_int(side) or 1,
    )
    resultat = sok_avvik(db, f, user)

    # Current filters without "side", for building pagination links.
    params = {k: v for k, v in request.query_params.items() if k != "side" and v}
    return templates.TemplateResponse(
        request,
        "avvik/liste.html",
        {
            "title": "Avvik",
            "f": f,
            "resultat": resultat,
            "sorteringer": SORTERINGER,
            "statuser": list(AvvikStatus),
            "params": params,
            "filtrert": any(k in params for k in ("q", "omrade", "kategori", "alvorlighet", "mine"))
            or f.status != STATUS_APNE,
            "kan_registrere": user.rolle in KAN_REGISTRERE,
            **skjema_valg(db),
        },
    )


@router.get("/avvik/ny", response_class=HTMLResponse)
def ny_avvik_skjema(request: Request, db: DbSession, user: Registrerer):
    return _skjema_side(request, db)


@router.post("/avvik/ny", response_class=HTMLResponse)
def ny_avvik(
    request: Request,
    db: DbSession,
    user: Registrerer,
    tittel: Annotated[str, Form()] = "",
    beskrivelse: Annotated[str, Form()] = "",
    lokasjon: Annotated[str, Form()] = "",
    omrade_id: Annotated[str, Form()] = "",
    kategori_id: Annotated[str, Form()] = "",
    alvorlighet_id: Annotated[str, Form()] = "",
    bilder: Annotated[list[UploadFile], File()] = [],
):
    skjema = AvvikSkjema(
        tittel=tittel,
        beskrivelse=beskrivelse,
        lokasjon=lokasjon,
        omrade_id=_to_int(omrade_id),
        kategori_id=_to_int(kategori_id),
        alvorlighet_id=_to_int(alvorlighet_id),
        bilder=bilder,
    )
    feil = skjema.valider(db)
    if not feil:
        try:
            avvik = opprett_avvik(db, user, skjema)
        except ValueError as e:
            feil = {"bilder": str(e)}
    if feil:
        return _skjema_side(
            request, db, skjema, feil, status_code=status.HTTP_422_UNPROCESSABLE_CONTENT
        )
    return RedirectResponse(
        request.url_for("vis_avvik", avvik_id=avvik.id), status_code=status.HTTP_303_SEE_OTHER
    )


@router.get("/avvik/{avvik_id}", response_class=HTMLResponse)
def vis_avvik(request: Request, db: DbSession, user: CurrentUser, avvik_id: int):
    avvik = db.get(
        Avvik,
        avvik_id,
        options=[
            selectinload(Avvik.hendelser).selectinload(AvvikHendelse.bruker),
            selectinload(Avvik.vedlegg),
        ],
    )
    if avvik is None:
        raise HTTPException(status_code=404)
    return templates.TemplateResponse(
        request, "avvik/vis.html", {"title": f"Avvik #{avvik.id}", "avvik": avvik}
    )


@router.get("/vedlegg/{vedlegg_id}")
def vis_vedlegg(db: DbSession, user: CurrentUser, vedlegg_id: int):
    """Attachments are served through the app (not /static), so login is required."""
    vedlegg = db.get(Vedlegg, vedlegg_id)
    if vedlegg is None:
        raise HTTPException(status_code=404)
    sti = settings.upload_dir / vedlegg.sti
    if not sti.is_file():
        raise HTTPException(status_code=404)
    return FileResponse(sti, filename=vedlegg.filnavn, content_disposition_type="inline")
