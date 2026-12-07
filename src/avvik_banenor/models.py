"""ORM-modeller. Følger documentation/datamodell/datamodell.md (v2)."""

import enum
from datetime import UTC, datetime, timedelta

from sqlalchemy import Enum, ForeignKey, Index, Text, func
from sqlalchemy.orm import Mapped, mapped_column, relationship

from avvik_banenor.db import Base

# --- Enum-typer ---------------------------------------------------------------


class Rolle(enum.StrEnum):
    FELTTEKNIKER = "felttekniker"
    FELTINGENIOR = "feltingenior"
    GEOLOG = "geolog"
    KVALITETSINGENIOR = "kvalitetsingenior"
    DRIFTSKOORDINATOR = "driftskoordinator"
    LEDELSE = "ledelse"


class AvvikStatus(enum.StrEnum):
    NY = "ny"
    TILDELT = "tildelt"
    UNDER_VURDERING = "under_vurdering"
    UNDER_UTFORELSE = "under_utforelse"
    TIL_KONTROLL = "til_kontroll"
    ESKALERT = "eskalert"
    LUKKET = "lukket"


class VurderingType(enum.StrEnum):
    TEKNISK = "teknisk"
    GEOLOGISK = "geologisk"
    KVALITETSKONTROLL = "kvalitetskontroll"
    UTFORT_TILTAK = "utfort_tiltak"


class Risiko(enum.StrEnum):
    LAV = "lav"
    MIDDELS = "middels"
    HOY = "hoy"


class HendelseType(enum.StrEnum):
    OPPRETTET = "opprettet"
    STATUSENDRING = "statusendring"
    TILDELING = "tildeling"
    DELTAKER_LAGT_TIL = "deltaker_lagt_til"
    ALVORLIGHET_ENDRET = "alvorlighet_endret"
    VURDERING = "vurdering"
    KOMMENTAR = "kommentar"
    ESKALERING = "eskalering"
    VEDLEGG = "vedlegg"


def pg_enum(enum_cls: type[enum.Enum], name: str) -> Enum:
    """Postgres-enum som lagrer verdiene med små bokstaver, ikke navnene på medlemmene."""
    return Enum(enum_cls, name=name, values_callable=lambda e: [m.value for m in e])


def fk(target: str) -> ForeignKey:
    """Fremmednøkkel med ON DELETE RESTRICT (avvik lukkes, de slettes aldri)."""
    return ForeignKey(target, ondelete="RESTRICT")


def created_at() -> Mapped[datetime]:
    return mapped_column(server_default=func.now())


# --- Oppslagstabeller (eies av kunden) ---------------------------------------


class Omrade(Base):
    __tablename__ = "omrade"

    id: Mapped[int] = mapped_column(primary_key=True)
    navn: Mapped[str] = mapped_column(Text, unique=True)


class Kategori(Base):
    __tablename__ = "kategori"

    id: Mapped[int] = mapped_column(primary_key=True)
    navn: Mapped[str] = mapped_column(Text, unique=True)


class Alvorlighet(Base):
    __tablename__ = "alvorlighet"

    id: Mapped[int] = mapped_column(primary_key=True)
    navn: Mapped[str] = mapped_column(Text, unique=True)
    rang: Mapped[int]
    frist_timer: Mapped[int]


# --- Brukere -----------------------------------------------------------------


class Bruker(Base):
    __tablename__ = "bruker"

    id: Mapped[int] = mapped_column(primary_key=True)
    navn: Mapped[str] = mapped_column(Text)
    epost: Mapped[str] = mapped_column(Text, unique=True)
    passord_hash: Mapped[str] = mapped_column(Text)
    rolle: Mapped[Rolle] = mapped_column(pg_enum(Rolle, "rolle"))


# --- Kjerne ------------------------------------------------------------------


class Avvik(Base):
    __tablename__ = "avvik"
    __table_args__ = (
        Index("ix_avvik_status_omrade_id", "status", "omrade_id"),
        Index("ix_avvik_alvorlighet_id", "alvorlighet_id"),
        Index("ix_avvik_ansvarlig_id", "ansvarlig_id"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    tittel: Mapped[str] = mapped_column(Text)
    beskrivelse: Mapped[str] = mapped_column(Text)
    lokasjon: Mapped[str] = mapped_column(Text)
    status: Mapped[AvvikStatus] = mapped_column(
        pg_enum(AvvikStatus, "avvik_status"), default=AvvikStatus.NY
    )
    kategori_id: Mapped[int] = mapped_column(fk("kategori.id"))
    alvorlighet_id: Mapped[int] = mapped_column(fk("alvorlighet.id"))
    omrade_id: Mapped[int] = mapped_column(fk("omrade.id"))
    registrert_av: Mapped[int] = mapped_column(fk("bruker.id"))
    ansvarlig_id: Mapped[int | None] = mapped_column(fk("bruker.id"))
    opprettet: Mapped[datetime] = created_at()
    oppdatert: Mapped[datetime] = mapped_column(
        server_default=func.now(), onupdate=func.now()
    )

    kategori: Mapped[Kategori] = relationship()
    alvorlighet: Mapped[Alvorlighet] = relationship()
    omrade: Mapped[Omrade] = relationship()
    registrert_av_bruker: Mapped[Bruker] = relationship(foreign_keys=[registrert_av])
    ansvarlig: Mapped[Bruker | None] = relationship(foreign_keys=[ansvarlig_id])

    deltakere: Mapped[list["AvvikDeltaker"]] = relationship(back_populates="avvik")
    vurderinger: Mapped[list["Vurdering"]] = relationship(
        back_populates="avvik", order_by="Vurdering.opprettet"
    )
    hendelser: Mapped[list["AvvikHendelse"]] = relationship(
        back_populates="avvik", order_by="AvvikHendelse.tidspunkt"
    )
    vedlegg: Mapped[list["Vedlegg"]] = relationship(back_populates="avvik")

    @property
    def frist(self) -> datetime:
        """Frist før eskalering: opprettet + alvorlighet.frist_timer."""
        return self.opprettet + timedelta(hours=self.alvorlighet.frist_timer)

    @property
    def over_frist(self) -> bool:
        return self.status != AvvikStatus.LUKKET and datetime.now(UTC) > self.frist


class AvvikDeltaker(Base):
    __tablename__ = "avvik_deltaker"
    __table_args__ = (Index("ix_avvik_deltaker_bruker_id", "bruker_id"),)

    avvik_id: Mapped[int] = mapped_column(fk("avvik.id"), primary_key=True)
    bruker_id: Mapped[int] = mapped_column(fk("bruker.id"), primary_key=True)
    tildelt_av: Mapped[int] = mapped_column(fk("bruker.id"))
    tildelt: Mapped[datetime] = created_at()

    avvik: Mapped[Avvik] = relationship(back_populates="deltakere")
    bruker: Mapped[Bruker] = relationship(foreign_keys=[bruker_id])
    tildelt_av_bruker: Mapped[Bruker] = relationship(foreign_keys=[tildelt_av])


class Vurdering(Base):
    __tablename__ = "vurdering"

    id: Mapped[int] = mapped_column(primary_key=True)
    avvik_id: Mapped[int] = mapped_column(fk("avvik.id"), index=True)
    bruker_id: Mapped[int] = mapped_column(fk("bruker.id"))
    type: Mapped[VurderingType] = mapped_column(pg_enum(VurderingType, "vurdering_type"))
    funn: Mapped[str] = mapped_column(Text)
    risiko: Mapped[Risiko | None] = mapped_column(pg_enum(Risiko, "risiko"))
    anbefalt_tiltak: Mapped[str | None] = mapped_column(Text)
    godkjent: Mapped[bool | None]
    opprettet: Mapped[datetime] = created_at()

    avvik: Mapped[Avvik] = relationship(back_populates="vurderinger")
    bruker: Mapped[Bruker] = relationship()


class AvvikHendelse(Base):
    __tablename__ = "avvik_hendelse"

    id: Mapped[int] = mapped_column(primary_key=True)
    avvik_id: Mapped[int] = mapped_column(fk("avvik.id"), index=True)
    # Kan være tom: automatisk eskalering gjøres av systemet, ikke av en bruker.
    bruker_id: Mapped[int | None] = mapped_column(fk("bruker.id"))
    type: Mapped[HendelseType] = mapped_column(pg_enum(HendelseType, "hendelse_type"))
    fra_verdi: Mapped[str | None] = mapped_column(Text)
    til_verdi: Mapped[str | None] = mapped_column(Text)
    kommentar: Mapped[str | None] = mapped_column(Text)
    tidspunkt: Mapped[datetime] = created_at()

    avvik: Mapped[Avvik] = relationship(back_populates="hendelser")
    bruker: Mapped[Bruker | None] = relationship()


class Vedlegg(Base):
    __tablename__ = "vedlegg"

    id: Mapped[int] = mapped_column(primary_key=True)
    avvik_id: Mapped[int] = mapped_column(fk("avvik.id"), index=True)
    filnavn: Mapped[str] = mapped_column(Text)
    sti: Mapped[str] = mapped_column(Text)
    opplastet: Mapped[datetime] = created_at()

    avvik: Mapped[Avvik] = relationship(back_populates="vedlegg")
