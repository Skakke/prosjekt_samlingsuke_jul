"""Case handling: assignment, participants, status flow and professional assessments.

All rules for *who may do what* live here, so they are easy to change after the
follow-up meeting with the customer. The flow follows datamodell.md:

    ny → tildelt → under_vurdering → under_utforelse → til_kontroll → lukket
    tildelt → under_utforelse            (no professional assessment needed)
    til_kontroll → under_utforelse       (quality control not approved)
    any open status → eskalert → tildelt
"""

from dataclasses import dataclass
from datetime import UTC, datetime

from sqlalchemy import select
from sqlalchemy.orm import Session

from avvik_banenor.auth import Forbidden
from avvik_banenor.models import (
    Avvik,
    AvvikDeltaker,
    AvvikHendelse,
    AvvikStatus,
    Bruker,
    HendelseType,
    Risiko,
    Rolle,
    Vurdering,
    VurderingType,
)

S = AvvikStatus


class RegelFeil(Exception):
    """The action breaks a business rule. The message is shown to the user."""


# --- The flow -------------------------------------------------------------------

# Status -> statuses it may move to. ny → tildelt happens by assigning a responsible person.
OVERGANGER: dict[AvvikStatus, tuple[AvvikStatus, ...]] = {
    S.NY: (S.ESKALERT,),
    S.TILDELT: (S.UNDER_VURDERING, S.UNDER_UTFORELSE, S.ESKALERT),
    S.UNDER_VURDERING: (S.UNDER_UTFORELSE, S.ESKALERT),
    S.UNDER_UTFORELSE: (S.TIL_KONTROLL, S.ESKALERT),
    S.TIL_KONTROLL: (S.LUKKET, S.UNDER_UTFORELSE, S.ESKALERT),
    S.ESKALERT: (S.TILDELT,),
    S.LUKKET: (),
}

# Transitions where a comment is required (the reason must be documented).
KREVER_KOMMENTAR: set[tuple[AvvikStatus, AvvikStatus]] = {
    (S.TIL_KONTROLL, S.UNDER_UTFORELSE),  # not approved: why?
    *((fra, S.ESKALERT) for fra in OVERGANGER if fra not in (S.ESKALERT, S.LUKKET)),
}

# Button text on the case page, per target status.
KNAPPETEKST: dict[tuple[AvvikStatus, AvvikStatus] | AvvikStatus, str] = {
    S.UNDER_VURDERING: "Send til faglig vurdering",
    S.UNDER_UTFORELSE: "Start utførelse",
    (S.TIL_KONTROLL, S.UNDER_UTFORELSE): "Ikke godkjent – tilbake til utførelse",
    S.TIL_KONTROLL: "Send til kontroll",
    S.LUKKET: "Lukk saken",
    S.ESKALERT: "Eskaler",
    S.TILDELT: "Avslutt eskalering",
}


def knappetekst(fra: AvvikStatus, til: AvvikStatus) -> str:
    return KNAPPETEKST.get((fra, til)) or KNAPPETEKST[til]


# --- Who may do what ------------------------------------------------------------


def kan_tildele(bruker: Bruker) -> bool:
    """Assign responsible person and add participants (customer step 02)."""
    return bruker.rolle == Rolle.DRIFTSKOORDINATOR


def er_involvert(avvik: Avvik, bruker: Bruker) -> bool:
    return avvik.ansvarlig_id == bruker.id or any(
        d.bruker_id == bruker.id for d in avvik.deltakere
    )


def kan_endre_status(avvik: Avvik, bruker: Bruker, til: AvvikStatus) -> bool:
    if til not in OVERGANGER[avvik.status]:
        return False
    if bruker.rolle == Rolle.DRIFTSKOORDINATOR:
        return True  # coordinates and closes (customer step 05)
    if bruker.rolle == Rolle.LEDELSE:
        return False  # read only
    if til in (S.LUKKET, S.ESKALERT) or avvik.status == S.ESKALERT:
        return False  # only the coordinator closes and escalates
    if avvik.status == S.TIL_KONTROLL:
        # Quality control: only a quality engineer in the case approves/rejects.
        return bruker.rolle == Rolle.KVALITETSINGENIOR and er_involvert(avvik, bruker)
    # Ordinary progress: the responsible person and participants in the case.
    return er_involvert(avvik, bruker)


def mulige_statuser(avvik: Avvik, bruker: Bruker) -> list[AvvikStatus]:
    return [til for til in OVERGANGER[avvik.status] if kan_endre_status(avvik, bruker, til)]


# --- Actions --------------------------------------------------------------------


def _logg(db: Session, avvik: Avvik, bruker: Bruker, type: HendelseType, **felt) -> None:
    db.add(AvvikHendelse(avvik_id=avvik.id, bruker_id=bruker.id, type=type, **felt))
    avvik.oppdatert = datetime.now(UTC)


def _sett_status(db, avvik, bruker, til: AvvikStatus, kommentar: str | None = None) -> None:
    fra = avvik.status
    avvik.status = til
    _logg(
        db, avvik, bruker,
        HendelseType.ESKALERING if til == S.ESKALERT else HendelseType.STATUSENDRING,
        fra_verdi=fra.value, til_verdi=til.value, kommentar=kommentar,
    )


def endre_status(
    db: Session,
    avvik: Avvik,
    bruker: Bruker,
    til: AvvikStatus,
    forventet_fra: AvvikStatus,
    kommentar: str = "",
) -> None:
    kommentar = kommentar.strip()
    # Someone else changed the status after this page was loaded.
    if avvik.status != forventet_fra:
        raise RegelFeil("Statusen er endret av noen andre i mellomtiden. Se oppdatert sak.")
    if til not in OVERGANGER[avvik.status]:
        raise RegelFeil("Denne statusendringen er ikke tillatt.")
    if not kan_endre_status(avvik, bruker, til):
        raise Forbidden()
    if (avvik.status, til) in KREVER_KOMMENTAR and not kommentar:
        raise RegelFeil("Skriv en kommentar som begrunner endringen.")
    if len(kommentar) > 2000:
        raise RegelFeil("Kommentaren kan være maks 2000 tegn.")

    _sett_status(db, avvik, bruker, til, kommentar or None)
    db.commit()


def sett_ansvarlig(db: Session, avvik: Avvik, bruker: Bruker, ansvarlig_id: int | None) -> None:
    if not kan_tildele(bruker):
        raise Forbidden()
    if avvik.status == S.LUKKET:
        raise RegelFeil("Saken er lukket.")
    ny = db.get(Bruker, ansvarlig_id) if ansvarlig_id else None
    if ny is None or ny.rolle == Rolle.LEDELSE:
        raise RegelFeil("Velg en gyldig fagperson som ansvarlig.")
    if ny.id == avvik.ansvarlig_id:
        raise RegelFeil(f"{ny.navn} er allerede ansvarlig.")

    gammel = avvik.ansvarlig
    avvik.ansvarlig = ny
    _logg(
        db, avvik, bruker, HendelseType.TILDELING,
        fra_verdi=gammel.navn if gammel else None, til_verdi=ny.navn,
    )
    if avvik.status == S.NY:
        _sett_status(db, avvik, bruker, S.TILDELT)
    db.commit()


def legg_til_deltaker(db: Session, avvik: Avvik, bruker: Bruker, deltaker_id: int | None) -> None:
    if not kan_tildele(bruker):
        raise Forbidden()
    if avvik.status == S.LUKKET:
        raise RegelFeil("Saken er lukket.")
    deltaker = db.get(Bruker, deltaker_id) if deltaker_id else None
    if deltaker is None or deltaker.rolle == Rolle.LEDELSE:
        raise RegelFeil("Velg en gyldig fagperson.")
    if db.get(AvvikDeltaker, (avvik.id, deltaker.id)) is not None:
        raise RegelFeil(f"{deltaker.navn} deltar allerede i saken.")

    db.add(AvvikDeltaker(avvik_id=avvik.id, bruker_id=deltaker.id, tildelt_av=bruker.id))
    _logg(db, avvik, bruker, HendelseType.DELTAKER_LAGT_TIL, til_verdi=deltaker.navn)
    db.commit()


def fagpersoner(db: Session) -> list[Bruker]:
    """Users who can be responsible or participants (everyone except ledelse)."""
    return list(
        db.scalars(
            select(Bruker).where(Bruker.rolle != Rolle.LEDELSE).order_by(Bruker.rolle, Bruker.navn)
        )
    )


# --- Professional assessments (customer steps 03–05) --------------------------

# Each professional role documents one kind of assessment.
VURDERING_FOR_ROLLE: dict[Rolle, VurderingType] = {
    Rolle.FELTINGENIOR: VurderingType.TEKNISK,
    Rolle.GEOLOG: VurderingType.GEOLOGISK,
    Rolle.KVALITETSINGENIOR: VurderingType.KVALITETSKONTROLL,
    Rolle.FELTTEKNIKER: VurderingType.UTFORT_TILTAK,
}

# Which fields each type uses (see «Én tabell for vurderinger» in datamodell.md).
MED_RISIKO = {VurderingType.TEKNISK, VurderingType.GEOLOGISK}
MED_TILTAK = {VurderingType.TEKNISK, VurderingType.GEOLOGISK}
MED_GODKJENT = {VurderingType.KVALITETSKONTROLL}

TEKST_MAX = 5000


def kan_vurdere(avvik: Avvik, bruker: Bruker) -> VurderingType | None:
    """The assessment type this user may add to this case, or None."""
    type = VURDERING_FOR_ROLLE.get(bruker.rolle)
    if type is None or avvik.status == S.LUKKET or not er_involvert(avvik, bruker):
        return None
    return type


@dataclass
class VurderingSkjema:
    funn: str = ""
    risiko: str = ""
    anbefalt_tiltak: str = ""
    godkjent: str = ""  # "ja" | "nei" | ""

    def __post_init__(self):
        self.funn = self.funn.strip()
        self.anbefalt_tiltak = self.anbefalt_tiltak.strip()

    def valider(self, type: VurderingType) -> dict[str, str]:
        feil = {}
        if not self.funn:
            feil["funn"] = (
                "Beskriv hva som er gjort." if type == VurderingType.UTFORT_TILTAK
                else "Beskriv funn og vurdering."
            )
        elif len(self.funn) > TEKST_MAX:
            feil["funn"] = f"Maks {TEKST_MAX} tegn."
        if type in MED_RISIKO and self.risiko not in Risiko:
            feil["risiko"] = "Velg risikonivå."
        if len(self.anbefalt_tiltak) > TEKST_MAX:
            feil["anbefalt_tiltak"] = f"Maks {TEKST_MAX} tegn."
        if type in MED_GODKJENT and self.godkjent not in ("ja", "nei"):
            feil["godkjent"] = "Velg om dokumentasjonen er godkjent."
        return feil


def legg_til_vurdering(db: Session, avvik: Avvik, bruker: Bruker, skjema: VurderingSkjema) -> Vurdering:
    """Call `skjema.valider(type)` first."""
    type = kan_vurdere(avvik, bruker)
    if type is None:
        raise Forbidden()

    vurdering = Vurdering(
        avvik_id=avvik.id,
        bruker_id=bruker.id,
        type=type,
        funn=skjema.funn,
        risiko=Risiko(skjema.risiko) if type in MED_RISIKO else None,
        anbefalt_tiltak=(skjema.anbefalt_tiltak or None) if type in MED_TILTAK else None,
        godkjent=(skjema.godkjent == "ja") if type in MED_GODKJENT else None,
    )
    db.add(vurdering)
    _logg(db, avvik, bruker, HendelseType.VURDERING, til_verdi=type.value)
    db.commit()
    return vurdering
