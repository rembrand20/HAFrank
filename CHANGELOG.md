# Wijzigingen

Versienummers volgen [SemVer](https://semver.org/lang/nl/): `MAJOR.MINOR.PATCH`.
- **PATCH** (0.1.1 → 0.1.2): reparaties, niets verandert aan je instellingen.
- **MINOR** (0.1.x → 0.2.0): nieuwe functies of sensoren.
- **MAJOR** (0.x → 1.0.0): iets waardoor je je instellingen of dashboard moet aanpassen.

Elke versie is een GitHub-release; HACS laat je daaruit kiezen.

## 0.3.1 – 13 december 2026

- Kaart: het live-blok heet nu "Energiekosten vandaag / deze maand" en toont het bedrag als kosten, zonder "Je staat in de min". Bijbetalen of terugkrijgen zie je bij "Deze maand bij Frank".
- Kaart: melding als je gas bij Frank hebt, maar geen gasmeter hebt gekozen voor de live telling.

## 0.3.0 – 13 december 2026

- Kaart: elk onderdeel apart aan of uit te zetten: `month`, `day`, `split`, `year`, `prices`, `live`.
- Kaart: instellen met vinkjes in de kaarteditor van Home Assistant, geen YAML nodig.
- `show: [account]` blijft werken (= month, day en split).

## 0.2.0 – 13 december 2026

- Kaart: "Deze maand bij Frank" staat nu bovenaan, met drie tegels zoals in de Frank-app: Verwacht, Werkelijk en Verschil.
- Kaart: de dag (bijvoorbeeld "Za 12 december") met dezelfde drie tegels, uit Frank's eigen cijfers.
- Kaart: stroom, gas en teruglevering per dag tonen nu verbruik en ongeveer aandeel in de kosten (indicatief), in plaats van een eigen bedrag dat kon afwijken van Frank's "Werkelijk".

## 0.1.1 – 13 december 2026

Eerste genummerde versie.

- Stroom- en gasprijs per kwartier (vandaag en, vanaf ±13:00, morgen), goedkoopste uur en blokken.
- Live saldo vandaag en deze maand van je P1-meter, aangevuld uit de geschiedenis van Home Assistant.
- Inloggen bij Frank: deze maand verwacht / werkelijk / verschil, prognose einde maand, facturen.
- Verschil per dag, zoals in de Frank-app (beschikbaar vanaf de tweede dag na installatie).
- Contractjaar: optelling van de maandverschillen, verrekend en nog open, en de datum van de jaarafrekening.
- Kaart `custom:hafrank-card`, wordt automatisch geladen.
