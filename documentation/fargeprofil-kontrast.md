# Fargeprofil og kontrasttest

Fargene følger [BaneNOR fargeprofil.pdf](BaneNOR%20fargeprofil.pdf) og er definert som
CSS-variabler øverst i `src/avvik_banenor/static/css/style.css`.

## Palett
| Farge | HEX | Bruk i løsningen |
|---|---|---|
| Marineblå | `#142B49` | Toppmeny, overskrifter |
| Klar blå | `#005EB8` | Primærknapper, lenker, fokusmarkering |
| Lys blå | `#E8F2FC` | Informasjonsfelt (`.info`) |
| Hvit | `#FFFFFF` | Kort, tekst på mørk bakgrunn |
| Lys grå | `#F3F5F7` | Sidebakgrunn |
| Mørk tekst | `#202B38` | Brødtekst og etiketter |

Tillegg utenfor profilen: `#004A93` (hover på knapper), `#B91C1C` på `#FEE2E2` (feilmeldinger),
`#4B5563` (dempet hjelpetekst), `#9A3412` (alvorlighet «Høy»).

## Kontrasttest (WCAG 2.1 AA, krav 4,5:1 for vanlig tekst)
Beregnet med WCAGs formel for relativ luminans.

| Forgrunn | Bakgrunn | Kontrast | AA |
|---|---|---|---|
| Mørk tekst `#202B38` | Hvit | 14,34:1 | ✅ |
| Mørk tekst `#202B38` | Lys grå | 13,12:1 | ✅ |
| Mørk tekst `#202B38` | Lys blå | 12,66:1 | ✅ |
| Hvit | Marineblå `#142B49` | 14,27:1 | ✅ |
| Marineblå `#142B49` | Lys grå | 13,06:1 | ✅ |
| Hvit | Klar blå `#005EB8` (knapp) | 6,38:1 | ✅ |
| Klar blå `#005EB8` (lenke) | Hvit | 6,38:1 | ✅ |
| Klar blå `#005EB8` (lenke) | Lys grå | 5,83:1 | ✅ |
| Klar blå `#005EB8` (lenke) | Lys blå | 5,63:1 | ✅ |
| Feilrød `#B91C1C` | `#FEE2E2` | 5,30:1 | ✅ |
| Dempet grå `#4B5563` | Hvit | 7,56:1 | ✅ |
| Dempet grå `#4B5563` | Lys grå | 6,91:1 | ✅ |
| Dempet grå `#4B5563` | Lys blå (rad ved hover) | 6,67:1 | ✅ |
| Feilrød `#B91C1C` (alvorlighet «Kritisk») | Lys blå (rad ved hover) | 5,71:1 | ✅ |
| Oransjebrun `#9A3412` (alvorlighet «Høy») | Hvit | 7,31:1 | ✅ |
| Oransjebrun `#9A3412` (alvorlighet «Høy») | Lys blå (rad ved hover) | 6,45:1 | ✅ |

Alle kombinasjoner som brukes i løsningen oppfyller AA.

## Ikke-tekstlig kontrast (WCAG 2.1 AA 1.4.11, krav 3:1)
Gjelder kanter på skjemafelt og fokusmarkering.

| Element | Farge | Bakgrunn | Kontrast | AA |
|---|---|---|---|---|
| Kant på skjemafelt (før) | `#D5DBE2` | Hvit | 1,39:1 | ❌ |
| Kant på skjemafelt (etter) | `#6B7785` | Hvit | 4,56:1 | ✅ |
| Fokusring i toppmeny (før) | Klar blå `#005EB8` | Marineblå | 2,24:1 | ❌ |
| Fokusring i toppmeny (etter) | Hvit | Marineblå | 14,27:1 | ✅ |
| Fokusring ellers | Klar blå `#005EB8` | Lys grå | 5,83:1 | ✅ |

`#D5DBE2` brukes fortsatt på kort og tabeller, der kanten bare er dekor og ikke trengs for å forstå innholdet.

## Statusfarger
I tråd med profilen vises status og alvorlighet alltid med tekst (for eksempel «Eskalert», «Kritisk»),
ikke bare med farge. Avvik over frist får både rød kantlinje og teksten «⚠ Over frist».
