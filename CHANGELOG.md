# Wijzigingen

Versienummers volgen [SemVer](https://semver.org/lang/nl/): `MAJOR.MINOR.PATCH`.
- **PATCH** (0.1.1 → 0.1.2): reparaties, niets verandert aan je instellingen.
- **MINOR** (0.1.x → 0.2.0): nieuwe functies of sensoren.
- **MAJOR** (0.x → 1.0.0): iets waardoor je je instellingen of dashboard moet aanpassen.

Elke versie is een GitHub-release; HACS laat je daaruit kiezen.

## 0.6.0 – 15 december 2026

- Nieuw, optioneel: **Joulo-ERE's** uit thuisladen. Alleen uitlezen; laadpaal en laadsessies worden niet gebruikt.
  - Instellen via Configureren → Joulo (ERE's) met je Joulo API-token. Leeg = uit.
  - Sensoren: ERE's dit jaar en deze maand, uitbetaald, nog uit te betalen, nog niet verkocht (aantal en waarde), prognose dit jaar, ERE-prijs en servicekosten.
  - Kaart: onderdeel `ere` met uitbetaald, nog te ontvangen en prognose, ERE's per maand en uitbetalingen per kwartaal.
  - Kalenderjaar (zoals Joulo en de NEa rekenen). Werkt Joulo even niet, dan blijft de rest van HAFrank gewoon werken.
- Diagnose: instellingen worden nu ook geanonimiseerd (het Joulo-token komt er nooit in).

## 0.5.0 – 13 december 2026

- Kaart: nieuw onderdeel **Ontwikkeling** (`chart`), zoals in de Frank-app: boven en onder verwachting, en een staafgrafiek met knoppen **Deze maand** (per dag) en **Dit jaar** (per maand van je contractjaar). Tik op een staaf voor verwacht, werkelijk en verschil.
- Contractjaar: de maandverschillen komen nu van Frank zelf (`monthInsights`), ook voor eerdere maanden. Zelf invullen is alleen nog nodig als Frank voor een maand niets heeft; Frank's cijfers gaan altijd voor.
- Kaart: de lijst met maandbalken bij "Dit contractjaar" is vervangen door de grafiek.
- Diagnose: Frank's maandcijfers, je eigen ingevulde maanden ernaast, en een eenmalige proef of Frank ook cijfers per dag geeft.

## 0.4.0 – 13 december 2026

Frank is nu de bron; de P1-meter alleen nog voor een schatting van vandaag.

- Nieuw: **verbruik deze maand (Frank)** voor stroom, teruglevering en gas, opgeteld uit Frank's dagcijfers. Afgeronde dagen worden bewaard en niet opnieuw opgevraagd.
- Kaart: verdeling stroom, gas en teruglevering ook voor de maand.
- Kaart: het P1-blok heet nu **"Vandaag (schatting)"**, met verwacht tot nu, schatting en verschil. Zonder P1-meter verdwijnt het.
- **Weg:** de P1-sensoren voor gisteren en deze maand, en het terugrekenen uit de geschiedenis van Home Assistant. Ze worden bij de update automatisch opgeruimd. Gebruikte je ze in een automatisering, gebruik dan de Frank-sensoren voor deze maand.
- De P1-sensoren voor vandaag hebben "(schatting)" in de naam.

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
