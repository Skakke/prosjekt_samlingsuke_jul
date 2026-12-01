"""Seed data for development and demo.

Run:  uv run python -m avvik_banenor.seed

Idempotent: rows that already exist (matched on name/e-mail) are skipped.
Kategori and alvorlighet are PLACEHOLDERS until the customer has answered
(see documentation/kundemote-1-agenda.md).
"""

from sqlalchemy import select
from sqlalchemy.orm import Session

from avvik_banenor.db import SessionLocal
from avvik_banenor.models import Alvorlighet, Bruker, Kategori, Omrade, Rolle
from avvik_banenor.security import hash_password

OMRADER = ["Område 1", "Område 2", "Område 3"]

# PLACEHOLDER – replace with the customer's categories.
KATEGORIER = [
    "Spor og sporveksel",
    "Signal og sikringsanlegg",
    "Kontaktledning",
    "Grunnforhold og rasfare",
    "Bruer og konstruksjoner",
    "Annet",
]

# PLACEHOLDER – (navn, rang, frist_timer). Rang 1 = most severe.
ALVORLIGHETER = [
    ("Kritisk", 1, 4),
    ("Høy", 2, 24),
    ("Middels", 3, 24 * 7),
    ("Lav", 4, 24 * 30),
]

TEST_PASSORD = "passord"

# One test user per role. E-mail: <rolle>@test.no, password: TEST_PASSORD.
TESTBRUKERE = [
    ("Fiona Felttekniker", Rolle.FELTTEKNIKER),
    ("Ingrid Feltingeniør", Rolle.FELTINGENIOR),
    ("Geir Geolog", Rolle.GEOLOG),
    ("Kari Kvalitetsingeniør", Rolle.KVALITETSINGENIOR),
    ("Dag Driftskoordinator", Rolle.DRIFTSKOORDINATOR),
    ("Lise Ledelse", Rolle.LEDELSE),
]


def _existing(db: Session, column) -> set:
    return set(db.scalars(select(column)))


def seed(db: Session) -> None:
    have = _existing(db, Omrade.navn)
    db.add_all(Omrade(navn=n) for n in OMRADER if n not in have)

    have = _existing(db, Kategori.navn)
    db.add_all(Kategori(navn=n) for n in KATEGORIER if n not in have)

    have = _existing(db, Alvorlighet.navn)
    db.add_all(
        Alvorlighet(navn=n, rang=r, frist_timer=f)
        for n, r, f in ALVORLIGHETER
        if n not in have
    )

    have = _existing(db, Bruker.epost)
    pw_hash = hash_password(TEST_PASSORD)
    for navn, rolle in TESTBRUKERE:
        epost = f"{rolle.value}@test.no"
        if epost not in have:
            db.add(Bruker(navn=navn, epost=epost, passord_hash=pw_hash, rolle=rolle))

    db.commit()


if __name__ == "__main__":
    with SessionLocal() as db:
        seed(db)
    print("Seed OK")
