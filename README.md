# Avvik Bane NOR (RailTrack)

Prototype for digital håndtering av tekniske avvik hos Bane NOR, fra registrering i felt
til fordeling, faglig vurdering, kontroll og lukking.

Bygget med FastAPI, Jinja2, SQLAlchemy og PostgreSQL.

## Kjøre løsningen

Det eneste som trengs er **Docker** med Docker Compose.

```bash
git clone https://github.com/Skakke/prosjekt_samlingsuke_jul.git
cd prosjekt_samlingsuke_jul
docker compose up -d --build
```

Åpne **http://localhost:8000** når kommandoen er ferdig.

Ved første oppstart blir databasetabellene opprettet automatisk, og områder, kategorier,
alvorlighetsgrader og testbrukere blir lagt inn. Ingen `.env`-fil er nødvendig.

Hvis port 8000 eller 5432 allerede er i bruk på maskinen:

```bash
APP_PORT=8080 POSTGRES_PORT=5433 docker compose up -d --build
```

## Testbrukere

Alle har passordet `passord`.

| Rolle | E-post | Kan blant annet |
|---|---|---|
| Felttekniker | `felttekniker@test.no` | Registrere avvik med bilde, dokumentere utført tiltak |
| Feltingeniør | `feltingenior@test.no` | Teknisk vurdering med risiko og anbefalt tiltak |
| Geolog | `geolog@test.no` | Geologisk vurdering med risiko og anbefalt tiltak |
| Kvalitetsingeniør | `kvalitetsingenior@test.no` | Kvalitetskontroll: godkjenne eller avvise |
| Driftskoordinator | `driftskoordinator@test.no` | Tildele ansvarlig og deltakere, eskalere, lukke saker |
| Ledelse | `ledelse@test.no` | Se alle avvik (bare lesetilgang) |

## Forslag til testscenario

Kundens eksempel fra «BaneNOR RailTrack FSV», avvik i område 2:

1. **Registrering:** logg inn som felttekniker og trykk «+ Registrer avvik». Fyll ut skjemaet
   og legg gjerne ved et bilde.
2. **Fordeling:** logg inn som driftskoordinator, åpne avviket og velg feltingeniør som ansvarlig
   under «Ansvar». Legg til geolog, felttekniker og kvalitetsingeniør som deltakere.
3. **Faglig vurdering:** logg inn som feltingeniør og geolog og legg inn hver sin vurdering.
   Flytt saken videre med «Send til faglig vurdering» og «Start utførelse».
4. **Utførelse:** logg inn som felttekniker, dokumenter utført tiltak og trykk «Send til kontroll».
5. **Kontroll og lukking:** logg inn som kvalitetsingeniør og registrer kvalitetskontroll.
   Logg så inn som driftskoordinator og lukk saken.
6. **Oversikt:** logg inn som ledelse og bruk søk, filter og sortering i avvikslisten.
   Lukkede saker vises med statusfilteret «Alle, også lukkede».

Historikken nederst på saksiden viser hver endring, hvem som gjorde den og når.

Nyttig å prøve:
- **Rolletilgang:** ledelsen får ikke registrere eller endre (gir 403), og knappene på saksiden
  varierer med rolle.
- **Validering:** send registreringsskjemaet tomt, eller last opp en fil som ikke er et bilde.
- **Mobil:** siden fungerer på telefon. Bildeknappen åpner kameraet.

## Stoppe og nullstille

```bash
docker compose down             # stopper; data og bilder beholdes
docker compose down --volumes   # stopper og sletter database og opplastede bilder
docker compose logs -f app      # viser loggen fra appen
```

## Automatiske tester

Testene (77 stk.) krever [uv](https://docs.astral.sh/uv/) og at databasen kjører.
De bruker en egen testdatabase og rører ikke dataene i appen.

```bash
docker compose up -d db
uv run pytest
```

## Lokal utvikling uten Docker for appen

```bash
docker compose up -d db                              # bare databasen
uv sync                                              # installer avhengigheter
uv run alembic upgrade head                          # opprett tabeller
uv run python -m avvik_banenor.seed                  # startdata og testbrukere
uv run fastapi dev src/avvik_banenor/main.py         # http://localhost:8000
```

## Prosjektstruktur

```
src/avvik_banenor/
├── main.py                 # FastAPI-appen
├── models.py               # databasetabellene (SQLAlchemy)
├── auth.py                 # innlogging og roller
├── routers/                # sidene (ruter)
├── services/               # forretningslogikk og regler for statusflyt
├── templates/              # HTML (Jinja2)
└── static/css/style.css    # Bane NOR-fargeprofil
migrations/                 # databaseskjema (Alembic)
tests/                      # automatiske tester (pytest)
documentation/              # krav, datamodell og prosjektdokumenter
```

## Kjente begrensninger

- Kategorier og alvorlighetsgrader er midlertidige forslag i påvente av svar fra kunden.
- Duplikatvarsel ved registrering er ikke laget ennå.
- Testbrukerne og standard `SECRET_KEY` er kun for demo. Ved drift må `SECRET_KEY` settes
  til en tilfeldig verdi, og ekte brukere opprettes.
