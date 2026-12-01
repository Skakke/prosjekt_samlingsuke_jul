# Datamodell – RailTrack avvikshåndtering

![Datamodell](datamodell.png)

Kilde: [`datamodell.dot`](datamodell.dot). Bildet genereres på nytt med
`dot -Tsvg datamodell.dot -o datamodell.svg && dot -Tpng -Gdpi=150 datamodell.dot -o datamodell.png`.

## Tabeller
| Tabell | Formål | Problem den løser |
|---|---|---|
| `avvik` | Kjernetabell: ett avvik, én felles kilde | Dobbeltregistrering |
| `bruker` | Ansatte med rolle (tekniker, koordinator, leder) | Tilgangskontroll, tydelig ansvar |
| `omrade` | De tre geografiske områdene | Filtrering og tilgang per område |
| `kategori` | Type avvik (oppslagstabell som kunden vedlikeholder) | Strukturert registrering |
| `alvorlighet` | Nivå med `rang` (sortering) og `frist_timer` (eskalering) | Prioritering, eskalering av kritiske avvik |
| `avvik_hendelse` | Logg over hver endring (status, tildeling, kommentar, eskalering) | Historikk, sporbarhet, statistikk |
| `vedlegg` | Bilder og filer fra felt | Informasjonsflyt mellom felt og kontor |

## Relasjoner
- `omrade` 1:N `bruker`, `omrade` 1:N `avvik`
- `kategori` 1:N `avvik`, `alvorlighet` 1:N `avvik`
- `bruker` 1:N `avvik` (registrert_av)
- `bruker` 0..1:N `avvik` (tildelt_til; kan være null til saken er tildelt)
- `avvik` 1:N `avvik_hendelse`, `bruker` 1:N `avvik_hendelse`
- `avvik` 1:N `vedlegg`

## Normalisering
- **1NF:** Alle felter er atomære. Vedlegg ligger i en egen tabell og ikke som en liste i `avvik`.
- **2NF:** Alle tabeller har en primærnøkkel med én kolonne, så delvise avhengigheter kan ikke oppstå.
- **3NF:** Navn på område, kategori og alvorlighet lagres ett sted og refereres med fremmednøkkel. `avvik.omrade_id` beskriver hvor avviket ligger, ikke hvem som meldte det, og er derfor ikke en transitiv avhengighet via `bruker`.

## Enum-verdier (forslag, bekreftes med kunden)
| Enum | Verdier | Merknad |
|---|---|---|
| `bruker.rolle` | `tekniker`, `koordinator`, `leder` | Styrer tilgangskontrollen |
| `avvik.status` | `ny`, `tildelt`, `under_arbeid`, `eskalert`, `utbedret`, `lukket` | `eskalert` settes av eskaleringsregelen. `utbedret` → `lukket` betyr at koordinatoren har kontrollert arbeidet. |
| `avvik_hendelse.type` | `opprettet`, `statusendring`, `tildeling`, `kommentar`, `eskalering`, `vedlegg` | `fra_verdi` og `til_verdi` brukes ved statusendring og tildeling |

Tillatte statusoverganger håndheves i backend:
`ny → tildelt → under_arbeid → utbedret → lukket`. Fra `ny`, `tildelt` og `under_arbeid` kan saken gå til `eskalert`, og fra `eskalert` videre til `tildelt` eller `under_arbeid`. Fra `utbedret` kan saken gå tilbake til `under_arbeid` hvis den ikke godkjennes.

## Designvalg
- **Bevisst denormalisering:** `avvik.status` lagrer gjeldende status, som også kan utledes fra `avvik_hendelse`. Det gir raske lister og filtre. Begge oppdateres i samme transaksjon.
- **Enum eller oppslagstabell:** `rolle`, `status` og `hendelse.type` er enum, fordi koden har logikk knyttet til dem. `kategori` og `alvorlighet` er tabeller, fordi kunden eier verdiene og skal kunne endre dem uten kodeendring.
- **Ingen sletting av avvik:** Fremmednøkler bruker `ON DELETE RESTRICT`. Avvik lukkes i stedet for å slettes, for å bevare sporbarheten.
- **Eskalering:** Åpne avvik der `opprettet + alvorlighet.frist_timer < now()` eskaleres, og en rad skrives i `avvik_hendelse`. Det krever ingen endring i skjemaet.
- **Indekser:** `avvik(status, omrade_id)`, `avvik(alvorlighet_id)`, `avvik(tildelt_til)`.
