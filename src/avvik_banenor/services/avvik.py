"""Forretningslogikk for avvik. Rutene holdes tynne; reglene ligger her og testes direkte."""

import uuid
from dataclasses import dataclass, field
from pathlib import Path

from fastapi import UploadFile
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session, selectinload

from avvik_banenor.config import settings
from avvik_banenor.models import (
    Alvorlighet,
    Avvik,
    AvvikDeltaker,
    AvvikHendelse,
    AvvikStatus,
    Bruker,
    HendelseType,
    Kategori,
    Omrade,
    Vedlegg,
)

TITTEL_MAX = 200
TEKST_MAX = 5000
LOKASJON_MAX = 300

# Tillatte bildetyper: innholdstype -> filendelse.
BILDE_TYPER = {
    "image/jpeg": ".jpg",
    "image/png": ".png",
    "image/webp": ".webp",
    "image/heic": ".heic",
    "image/heif": ".heif",
}
# De første bytene i hvert format, så en omdøpt .exe ikke godtas som bilde.
_MAGIC = {
    ".jpg": [b"\xff\xd8\xff"],
    ".png": [b"\x89PNG\r\n\x1a\n"],
    ".webp": [b"RIFF"],
    ".heic": [b"ftyp"],  # fra byte 4
    ".heif": [b"ftyp"],
}


@dataclass
class AvvikSkjema:
    """Rå data fra skjemaet. `valider` returnerer feil med feltnavn som nøkkel."""

    tittel: str = ""
    beskrivelse: str = ""
    lokasjon: str = ""
    omrade_id: int | None = None
    kategori_id: int | None = None
    alvorlighet_id: int | None = None
    bilder: list[UploadFile] = field(default_factory=list)

    def __post_init__(self):
        self.tittel = self.tittel.strip()
        self.beskrivelse = self.beskrivelse.strip()
        self.lokasjon = self.lokasjon.strip()
        # Nettlesere sender en tom del når ingen fil er valgt.
        self.bilder = [b for b in self.bilder if b.filename]

    def valider(self, db: Session) -> dict[str, str]:
        feil: dict[str, str] = {}

        if len(self.tittel) < 3:
            feil["tittel"] = "Skriv en kort tittel (minst 3 tegn)."
        elif len(self.tittel) > TITTEL_MAX:
            feil["tittel"] = f"Tittelen kan være maks {TITTEL_MAX} tegn."

        if not self.beskrivelse:
            feil["beskrivelse"] = "Beskriv avviket."
        elif len(self.beskrivelse) > TEKST_MAX:
            feil["beskrivelse"] = f"Beskrivelsen kan være maks {TEKST_MAX} tegn."

        if not self.lokasjon:
            feil["lokasjon"] = "Oppgi sted (f.eks. strekning og km)."
        elif len(self.lokasjon) > LOKASJON_MAX:
            feil["lokasjon"] = f"Stedet kan være maks {LOKASJON_MAX} tegn."

        for felt, model, melding in [
            ("omrade_id", Omrade, "Velg område."),
            ("kategori_id", Kategori, "Velg kategori."),
            ("alvorlighet_id", Alvorlighet, "Velg alvorlighetsgrad."),
        ]:
            verdi = getattr(self, felt)
            if verdi is None or db.get(model, verdi) is None:
                feil[felt] = melding

        for bilde in self.bilder:
            if bilde.content_type not in BILDE_TYPER:
                feil["bilder"] = f"«{bilde.filename}» er ikke et bilde (JPG, PNG, WEBP eller HEIC)."
                break
            if bilde.size is not None and bilde.size > settings.max_upload_mb * 1024 * 1024:
                feil["bilder"] = f"«{bilde.filename}» er større enn {settings.max_upload_mb} MB."
                break

        return feil


def _lagre_bilde(bilde: UploadFile) -> str:
    """Lagrer i upload_dir under et tilfeldig navn. Returnerer det lagrede filnavnet."""
    ext = BILDE_TYPER[bilde.content_type]
    data = bilde.file.read(settings.max_upload_mb * 1024 * 1024 + 1)
    if len(data) > settings.max_upload_mb * 1024 * 1024:
        raise ValueError(f"«{bilde.filename}» er større enn {settings.max_upload_mb} MB.")
    head = data[4:8] if ext in (".heic", ".heif") else data[:8]
    if not any(head.startswith(m) for m in _MAGIC[ext]):
        raise ValueError(f"«{bilde.filename}» ser ikke ut til å være et gyldig bilde.")

    settings.upload_dir.mkdir(parents=True, exist_ok=True)
    navn = f"{uuid.uuid4().hex}{ext}"
    (settings.upload_dir / navn).write_bytes(data)
    return navn


def opprett_avvik(db: Session, bruker: Bruker, skjema: AvvikSkjema) -> Avvik:
    """Oppretter avvik, historikk og vedlegg i én transaksjon.

    Kall `skjema.valider(db)` først. Kaster ValueError hvis et bilde er ugyldig;
    da lagres ingenting.
    """
    lagrede: list[Path] = []
    try:
        avvik = Avvik(
            tittel=skjema.tittel,
            beskrivelse=skjema.beskrivelse,
            lokasjon=skjema.lokasjon,
            omrade_id=skjema.omrade_id,
            kategori_id=skjema.kategori_id,
            alvorlighet_id=skjema.alvorlighet_id,
            status=AvvikStatus.NY,
            registrert_av=bruker.id,
        )
        db.add(avvik)
        db.flush()  # gir avvik.id

        db.add(AvvikHendelse(
            avvik_id=avvik.id,
            bruker_id=bruker.id,
            type=HendelseType.OPPRETTET,
            til_verdi=AvvikStatus.NY.value,
        ))

        for bilde in skjema.bilder:
            navn = _lagre_bilde(bilde)
            lagrede.append(settings.upload_dir / navn)
            db.add(Vedlegg(avvik_id=avvik.id, filnavn=Path(bilde.filename).name, sti=navn))
            db.add(AvvikHendelse(
                avvik_id=avvik.id,
                bruker_id=bruker.id,
                type=HendelseType.VEDLEGG,
                til_verdi=Path(bilde.filename).name,
            ))

        db.commit()
        return avvik
    except Exception:
        db.rollback()
        for p in lagrede:  # ikke etterlat filer uten eier
            p.unlink(missing_ok=True)
        raise


def skjema_valg(db: Session) -> dict:
    """Valgene til nedtrekkslistene i skjemaet."""
    return {
        "omrader": db.scalars(select(Omrade).order_by(Omrade.navn)).all(),
        "kategorier": db.scalars(select(Kategori).order_by(Kategori.navn)).all(),
        "alvorligheter": db.scalars(select(Alvorlighet).order_by(Alvorlighet.rang)).all(),
    }


# --- Liste / søk ---------------------------------------------------------------

PER_SIDE = 25

# Statusfilter: «apne» (standard) = alt unntatt lukket.
STATUS_APNE = "apne"
STATUS_ALLE = "alle"

SORTERINGER = {
    "alvorlighet": "Alvorlighet (mest alvorlig først)",
    "nyeste": "Nyeste først",
    "eldste": "Eldste først",
    "oppdatert": "Sist oppdatert",
    "status": "Status",
}


@dataclass
class AvvikFilter:
    q: str = ""
    omrade_id: int | None = None
    kategori_id: int | None = None
    alvorlighet_id: int | None = None
    status: str = STATUS_APNE
    mine: bool = False
    sort: str = "alvorlighet"
    side: int = 1

    def __post_init__(self):
        self.q = self.q.strip()[:200]
        if self.status not in (STATUS_APNE, STATUS_ALLE) and self.status not in AvvikStatus:
            self.status = STATUS_APNE
        if self.sort not in SORTERINGER:
            self.sort = "alvorlighet"
        self.side = max(1, self.side)


@dataclass
class AvvikSide:
    avvik: list[Avvik]
    totalt: int
    side: int
    sider: int


def sok_avvik(db: Session, f: AvvikFilter, bruker: Bruker) -> AvvikSide:
    stmt = select(Avvik).join(Avvik.alvorlighet)

    if f.q:
        vilkar = [
            Avvik.tittel.icontains(f.q, autoescape=True),
            Avvik.beskrivelse.icontains(f.q, autoescape=True),
            Avvik.lokasjon.icontains(f.q, autoescape=True),
        ]
        if f.q.lstrip("#").isdigit():  # «#12» eller «12» finner avvik 12
            vilkar.append(Avvik.id == int(f.q.lstrip("#")))
        stmt = stmt.where(or_(*vilkar))
    if f.omrade_id:
        stmt = stmt.where(Avvik.omrade_id == f.omrade_id)
    if f.kategori_id:
        stmt = stmt.where(Avvik.kategori_id == f.kategori_id)
    if f.alvorlighet_id:
        stmt = stmt.where(Avvik.alvorlighet_id == f.alvorlighet_id)
    if f.status == STATUS_APNE:
        stmt = stmt.where(Avvik.status != AvvikStatus.LUKKET)
    elif f.status != STATUS_ALLE:
        stmt = stmt.where(Avvik.status == AvvikStatus(f.status))
    if f.mine:
        deltar = select(AvvikDeltaker.avvik_id).where(AvvikDeltaker.bruker_id == bruker.id)
        stmt = stmt.where(
            or_(
                Avvik.ansvarlig_id == bruker.id,
                Avvik.registrert_av == bruker.id,
                Avvik.id.in_(deltar),
            )
        )

    totalt = db.scalar(select(func.count()).select_from(stmt.subquery()))

    rekkefolge = {
        "alvorlighet": [Alvorlighet.rang, Avvik.opprettet.desc()],
        "nyeste": [Avvik.opprettet.desc()],
        "eldste": [Avvik.opprettet],
        "oppdatert": [Avvik.oppdatert.desc()],
        "status": [Avvik.status, Alvorlighet.rang],  # Postgres sorterer enum-verdier i flytrekkefølge
    }[f.sort]

    sider = max(1, -(-totalt // PER_SIDE))
    side = min(f.side, sider)
    avvik = db.scalars(
        stmt.order_by(*rekkefolge, Avvik.id.desc())
        .options(
            selectinload(Avvik.omrade),
            selectinload(Avvik.kategori),
            selectinload(Avvik.alvorlighet),
            selectinload(Avvik.ansvarlig),
        )
        .limit(PER_SIDE)
        .offset((side - 1) * PER_SIDE)
    ).all()

    return AvvikSide(avvik=list(avvik), totalt=totalt, side=side, sider=sider)
