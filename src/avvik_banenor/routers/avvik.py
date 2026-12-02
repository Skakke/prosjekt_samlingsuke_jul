from typing import Annotated

from fastapi import APIRouter, Depends, File, Form, HTTPException, Request, UploadFile, status
from fastapi.responses import FileResponse, HTMLResponse, RedirectResponse
from sqlalchemy.orm import selectinload

from avvik_banenor.auth import KAN_REGISTRERE, CurrentUser, Forbidden, require_roles
from avvik_banenor.config import settings
from avvik_banenor.db import DbSession
from avvik_banenor.models import (
    Avvik,
    AvvikDeltaker,
    AvvikHendelse,
    AvvikStatus,
    Bruker,
    Risiko,
    Vedlegg,
    Vurdering,
)
from avvik_banenor.services import saksbehandling as sb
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
from avvik_banenor.templating import STATUS_NAVN, VURDERING_NAVN, flash, templates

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


def _hent_avvik(db, avvik_id: int, for_update: bool = False) -> Avvik:
    avvik = db.get(
        Avvik,
        avvik_id,
        with_for_update=for_update,  # lock the row while changing it
        options=[
            selectinload(Avvik.hendelser).selectinload(AvvikHendelse.bruker),
            selectinload(Avvik.vedlegg),
            selectinload(Avvik.deltakere).selectinload(AvvikDeltaker.bruker),
            selectinload(Avvik.vurderinger).selectinload(Vurdering.bruker),
        ],
    )
    if avvik is None:
        raise HTTPException(status_code=404)
    return avvik


def _saksside(request, db, user, avvik, vurdering=None, vurdering_feil=None, status_code=200):
    kan_tildele = sb.kan_tildele(user) and avvik.status != AvvikStatus.LUKKET
    personer = sb.fagpersoner(db) if kan_tildele else []
    opptatt = {avvik.ansvarlig_id} | {d.bruker_id for d in avvik.deltakere}
    vurderingstype = sb.kan_vurdere(avvik, user)
    return templates.TemplateResponse(
        request,
        "avvik/vis.html",
        {
            "title": f"Avvik #{avvik.id}",
            "avvik": avvik,
            "kan_tildele": kan_tildele,
            "ansvarlig_valg": [p for p in personer if p.id != avvik.ansvarlig_id],
            "deltaker_valg": [p for p in personer if p.id not in opptatt],
            "statusvalg": [
                {
                    "til": til,
                    "tekst": sb.knappetekst(avvik.status, til),
                    "krever_kommentar": (avvik.status, til) in sb.KREVER_KOMMENTAR,
                }
                for til in sb.mulige_statuser(avvik, user)
            ],
            "vurderingstype": vurderingstype,
            "med_risiko": vurderingstype in sb.MED_RISIKO,
            "med_tiltak": vurderingstype in sb.MED_TILTAK,
            "med_godkjent": vurderingstype in sb.MED_GODKJENT,
            "risikonivaer": list(Risiko),
            "vurdering": vurdering or sb.VurderingSkjema(),
            "vurdering_feil": vurdering_feil or {},
        },
        status_code=status_code,
    )


@router.get("/avvik/{avvik_id}", response_class=HTMLResponse)
def vis_avvik(request: Request, db: DbSession, user: CurrentUser, avvik_id: int):
    return _saksside(request, db, user, _hent_avvik(db, avvik_id))


@router.post("/avvik/{avvik_id}/vurderinger", response_class=HTMLResponse)
def ny_vurdering(
    request: Request,
    db: DbSession,
    user: CurrentUser,
    avvik_id: int,
    funn: Annotated[str, Form()] = "",
    risiko: Annotated[str, Form()] = "",
    anbefalt_tiltak: Annotated[str, Form()] = "",
    godkjent: Annotated[str, Form()] = "",
):
    avvik = _hent_avvik(db, avvik_id, for_update=True)
    type = sb.kan_vurdere(avvik, user)
    if type is None:
        raise Forbidden()
    skjema = sb.VurderingSkjema(
        funn=funn, risiko=risiko, anbefalt_tiltak=anbefalt_tiltak, godkjent=godkjent
    )
    feil = skjema.valider(type)
    if feil:
        db.rollback()  # release the row lock before rendering
        return _saksside(
            request, db, user, _hent_avvik(db, avvik_id), skjema, feil,
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
        )
    sb.legg_til_vurdering(db, avvik, user, skjema)
    flash(request, f"{VURDERING_NAVN[type]} er lagret.")
    return _tilbake(request, avvik_id)


def _tilbake(request: Request, avvik_id: int) -> RedirectResponse:
    return RedirectResponse(
        request.url_for("vis_avvik", avvik_id=avvik_id), status_code=status.HTTP_303_SEE_OTHER
    )


@router.post("/avvik/{avvik_id}/ansvarlig")
def sett_ansvarlig(
    request: Request,
    db: DbSession,
    user: CurrentUser,
    avvik_id: int,
    ansvarlig_id: Annotated[str, Form()] = "",
):
    avvik = _hent_avvik(db, avvik_id, for_update=True)
    try:
        sb.sett_ansvarlig(db, avvik, user, _to_int(ansvarlig_id))
        flash(request, f"{avvik.ansvarlig.navn} er satt som ansvarlig.")
    except sb.RegelFeil as e:
        db.rollback()
        flash(request, str(e), "feil")
    return _tilbake(request, avvik_id)


@router.post("/avvik/{avvik_id}/deltakere")
def legg_til_deltaker(
    request: Request,
    db: DbSession,
    user: CurrentUser,
    avvik_id: int,
    bruker_id: Annotated[str, Form()] = "",
):
    avvik = _hent_avvik(db, avvik_id, for_update=True)
    try:
        sb.legg_til_deltaker(db, avvik, user, _to_int(bruker_id))
        flash(request, "Deltaker lagt til.")
    except sb.RegelFeil as e:
        db.rollback()
        flash(request, str(e), "feil")
    return _tilbake(request, avvik_id)


@router.post("/avvik/{avvik_id}/status")
def endre_status(
    request: Request,
    db: DbSession,
    user: CurrentUser,
    avvik_id: int,
    til: Annotated[str, Form()] = "",
    fra: Annotated[str, Form()] = "",
    kommentar: Annotated[str, Form()] = "",
):
    avvik = _hent_avvik(db, avvik_id, for_update=True)
    try:
        if til not in AvvikStatus or fra not in AvvikStatus:
            raise sb.RegelFeil("Ugyldig status.")
        sb.endre_status(db, avvik, user, AvvikStatus(til), AvvikStatus(fra), kommentar)
        flash(request, f"Status endret til «{STATUS_NAVN[til]}».")
    except sb.RegelFeil as e:
        db.rollback()
        flash(request, str(e), "feil")
    return _tilbake(request, avvik_id)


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
