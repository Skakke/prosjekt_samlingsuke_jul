# Datamodell – RailTrack avvikshåndtering (v2)

![Datamodell](datamodell.png)

Kilde: [`datamodell.dot`](datamodell.dot). Bildet genereres på nytt med
`dot -Tsvg datamodell.dot -o datamodell.svg && dot -Tpng -Gdpi=150 datamodell.dot -o datamodell.png`.

## Endringer i v2 (etter kundens vedlegg «BaneNOR RailTrack FSV»)
| Endring | Begrunnelse fra kunden |
|---|---|
| `bruker.omrade_id` fjernet | Fagpersonell jobber på tvers av områdene; område knyttes til avviket, ikke til brukeren |
| `rolle` utvidet til seks verdier | Seks brukergrupper; prototypen demonstrerer minst to, men modellen støtter alle |
| `avvik.tildelt_til` → `ansvarlig_id` | Én hovedansvarlig; øvrige fagpersoner ligger i `avvik_deltaker` |
| Ny tabell `avvik_deltaker` (M:N) | Flere faggrupper samarbeider i samme sak |
| Ny tabell `vurdering` | Feltingeniør, geolog og kvalitetsingeniør dokumenterer vurderinger i samme sak |
| Ny statusflyt | Kundens flyt: registrering → fordeling → faglig vurdering → utførelse → kontroll og lukking |

**Venter til etter oppfølgingsmøtet (ons 2.12):** skjerming av sensitiv informasjon, felter for duplikatkontroll (strekning, km, GPS, `duplikat_av`), og hvem som kan endre alvorlighet og godkjenne tiltak.

## Tabeller
| Tabell | Formål | Problem den løser |
|---|---|---|
| `avvik` | Kjernetabell: ett avvik, én felles kilde | Dobbeltregistrering |
| `bruker` | Ansatte med rolle | Tilgangskontroll |
| `omrade` | De tre geografiske områdene | Filtrering og oversikt per område |
| `kategori` | Type avvik (oppslagstabell som kunden vedlikeholder) | Strukturert registrering |
| `alvorlighet` | Nivå med `rang` (sortering) og `frist_timer` (eskalering) | Prioritering, eskalering av kritiske avvik |
| `avvik_deltaker` | Kobler fagpersoner til saken | Samarbeid i samme sak, tydelig ansvar |
| `vurdering` | Faglige vurderinger, risiko, anbefalte og utførte tiltak, kvalitetskontroll | Faglig dokumentasjon i samme sak |
| `avvik_hendelse` | Logg over hver endring | Historikk, sporbarhet, statistikk |
| `vedlegg` | Bilder og filer fra felt | Informasjonsflyt mellom felt og kontor |

## Relasjoner
- `omrade`, `kategori` og `alvorlighet` 1:N `avvik`
- `bruker` 1:N `avvik` (registrert_av)
- `bruker` 0..1:N `avvik` (ansvarlig_id; kan være null til saken er fordelt)
- `avvik` M:N `bruker` via `avvik_deltaker` (sammensatt primærnøkkel `avvik_id, bruker_id`)
- `avvik` 1:N `vurdering`, `bruker` 1:N `vurdering`
- `avvik` 1:N `avvik_hendelse`, `bruker` 1:N `avvik_hendelse`
- `avvik` 1:N `vedlegg`

## Normalisering
- **1NF:** Alle felter er atomære. Deltakere og vedlegg ligger i egne tabeller, ikke som lister i `avvik`.
- **2NF:** `avvik_deltaker` har sammensatt nøkkel; `tildelt_av` og `tildelt` avhenger av hele nøkkelen (hvem som ble lagt til i hvilken sak). Øvrige tabeller har nøkkel med én kolonne.
- **3NF:** Navn på område, kategori og alvorlighet lagres ett sted og refereres med fremmednøkkel. `avvik.omrade_id` beskriver hvor avviket ligger, ikke hvem som jobber med det.

## Enum-verdier (forslag)
| Enum | Verdier |
|---|---|
| `bruker.rolle` | `felttekniker`, `feltingenior`, `geolog`, `kvalitetsingenior`, `driftskoordinator`, `ledelse` |
| `avvik.status` | `ny`, `tildelt`, `under_vurdering`, `under_utforelse`, `til_kontroll`, `eskalert`, `lukket` |
| `vurdering.type` | `teknisk`, `geologisk`, `kvalitetskontroll`, `utfort_tiltak` |
| `vurdering.risiko` | `lav`, `middels`, `hoy` |
| `avvik_hendelse.type` | `opprettet`, `statusendring`, `tildeling`, `deltaker_lagt_til`, `alvorlighet_endret`, `vurdering`, `kommentar`, `eskalering`, `vedlegg` |

Statusflyt, håndhevet i backend:
`ny → tildelt → under_vurdering → under_utforelse → til_kontroll → lukket`.
`tildelt → under_utforelse` er tillatt når faglig vurdering ikke trengs. `til_kontroll → under_utforelse` når kvalitetskontrollen ikke godkjenner. Fra alle åpne statuser kan saken gå til `eskalert`, og derfra tilbake til `tildelt`.

## Designvalg
- **Én tabell for vurderinger:** `vurdering.type` skiller faggruppene. En ny faggruppe blir en ny enum-verdi, ikke en ny tabell. Kolonner som bare gjelder noen typer (`risiko`, `godkjent`) kan være null.
- **Bevisst denormalisering:** `avvik.status` lagrer gjeldende status, som også kan utledes fra `avvik_hendelse`. Begge oppdateres i samme transaksjon.
- **Enum eller oppslagstabell:** `rolle`, `status` og typene er enum fordi koden har logikk knyttet til dem. `kategori` og `alvorlighet` er tabeller fordi kunden eier verdiene.
- **Ingen sletting av avvik:** Fremmednøkler bruker `ON DELETE RESTRICT`. Avvik lukkes i stedet for å slettes.
- **Eskalering:** Åpne avvik der `opprettet + alvorlighet.frist_timer < now()` eskaleres, og en rad skrives i `avvik_hendelse`.
- **Indekser:** `avvik(status, omrade_id)`, `avvik(alvorlighet_id)`, `avvik(ansvarlig_id)`, `avvik_deltaker(bruker_id)`.
