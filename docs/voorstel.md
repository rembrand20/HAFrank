# Voorstel: HAFrank

> **Status:** gekozen voor optie A. Versie 0.1 is gebouwd; zie de README. Je keuzes: HomeWizard P1, zonnepanelen, stroom en gas, terugleververgoeding vanaf 2027 nog onbekend (instelbaar).

Een Home Assistant-integratie plus dashboardkaart voor Frank Energie: stroomprijzen per kwartier, en (na inloggen) of je in de plus of de min staat.

Mock-up: [`docs/mockup.html`](mockup.html). Open hem in een browser; de prijzen erin zijn echte Frank-kwartierprijzen van 12 december 2026.

## Kort advies

1. **Eén repo, één HACS-installatie.** Bouw een *custom integration* (Python) die ook zelf de kaart (JavaScript) meelevert en registreert. HACS kent per repo maar één type, dus zo hoef je niet twee dingen te installeren.
2. **Kwartierprijzen werken al.** De Frank-API geeft met `resolution: PT15M` 96 kwartieren per dag terug. Dat heb ik getest.
3. **"Plus of min" komt uit twee bronnen.** Frank krijgt je verbruik via de netbeheerder en loopt ongeveer een dag achter. Voor *vandaag* heb je dus je P1-meter nodig (HomeWizard, DSMR, enz.), vermenigvuldigd met de kwartierprijs. Voor *gisteren, deze maand en vorige maand* gebruiken we de officiële cijfers van Frank.
4. **Let op 1 januari 2027: einde salderen.** Vanaf dan wordt teruglevering niet meer weggestreept tegen verbruik. Je krijgt voor teruggeleverde stroom ongeveer de kale marktprijs (afhankelijk van je contract), en betaalt voor verbruik de all-in prijs. De berekening in de integratie moet daarom per kwartier gebeuren en die regel volgen. Dat maakt kwartierdata en een batterij juist interessanter.
5. **Er bestaat al een community-integratie** ("Frank Energie" in HACS). Die doet prijzen en verbruik, maar voor zover ik weet geen live saldo op basis van je P1-meter en geen eigen kaart. Dat check ik nog voordat we bouwen. Ik raad toch een eigen, kleinere integratie aan: precies wat jij wilt, en je houdt de controle. Als je liever alleen een kaart bovenop die bestaande integratie wilt, kan dat ook (zie optie B).

## Opties

| | A. Eigen integratie + kaart (aanbevolen) | B. Alleen een kaart |
|---|---|---|
| Wat | Python-integratie + meegeleverde kaart | Kaart bovenop de bestaande HACS-integratie |
| Inloggen | Via het standaard HA-instelscherm | Via de bestaande integratie |
| Live saldo met P1 | Ja, in de integratie (blijft ook in de geschiedenis) | Alleen in de kaart, niet bewaard |
| Werk | Meer | Minder |
| Afhankelijk van | Alleen de Frank-API | Ook van die andere integratie |

## Wat de integratie doet (optie A)

**Instellen (config flow)**
1. Inloggen met je Frank-account, of "alleen prijzen" zonder account.
2. Adres kiezen, als je er meer dan één hebt.
3. Optioneel: een P1-sensor kiezen voor het live saldo (vermogen in W, of tellerstanden in kWh voor verbruik en teruglevering).

Het wachtwoord wordt niet bewaard, alleen het token dat Frank teruggeeft. Dat token wordt automatisch vernieuwd.

**Sensoren**
- `sensor.frank_stroomprijs`: all-in prijs van het huidige kwartier, met alle 96 kwartieren van vandaag en morgen als attributen.
- `sensor.frank_stroomprijs_markt`: kale marktprijs (relevant voor teruglevering na 2026).
- Laagste, hoogste en gemiddelde prijs van vandaag.
- Start van het goedkoopste uur en de goedkoopste twee uur vanaf nu (voor automatiseringen).
- `binary_sensor.frank_goedkoop_nu`: aan als het huidige kwartier bij de goedkoopste 25% van de dag hoort.
- Met P1-sensor: kosten, opbrengst en netto saldo van vandaag (live).
- Met inloggen: verbruik, teruglevering, kosten, opbrengst en netto saldo van gisteren, deze maand en vorige maand (officieel).
- Optioneel: gasprijs per dag.

**Ophalen**
- Prijzen: één keer per dag plus vanaf ±13:00 elk kwartier tot morgen binnen is. Niet elke minuut, om de API niet te belasten.
- Verbruik bij Frank: een paar keer per dag.
- Werkt de API tijdelijk niet, dan blijven de laatst opgehaalde prijzen staan.

**De kaart (`custom:frank-energie-card`)**
- Prijskaart: huidige prijs, kleur goedkoop/normaal/duur, staafgrafiek per kwartier, wisselen tussen vandaag en morgen en tussen all-in en kale prijs, goedkoopste blokken.
- Saldokaart: live saldo vandaag, en de Frank-afrekening per periode.
- Instelbaar in de visuele kaarteditor van HA.

## Techniek in het kort

- API: `https://frank-graphql-prod.graphcdn.app/` (GraphQL, niet officieel gedocumenteerd).
- Prijzen: `marketPrices(date:, resolution: PT15M)`. Getest, werkt.
- Inloggen en verbruik: `login` mutation en de verbruiksqueries. Nog te testen met een echt account.
- Integratie in Python met `aiohttp` en een `DataUpdateCoordinator`. De kaart als één JS-bestand, zonder buildstap als het kan.
- Tests met `pytest-homeassistant-custom-component`, en een GitHub Action die de HACS- en hassfest-validatie draait.

## Risico's

- **Onofficiële API.** Frank kan velden zonder aankondiging veranderen. Een oudere query-vorm (`marketPricesElectricity`) faalt nu al. We vangen fouten netjes af en houden de queries op één plek, zodat een aanpassing klein blijft.
- **Inloggen kan ik niet zelf testen** zonder account. Dat deel test jij, of je geeft me een testaccount via een veilige weg (niet in de chat).
- **Terugleververgoeding verschilt per contract.** De berekening wordt instelbaar.

## Stappen

1. Jij keurt het voorstel en de mock-up goed, en beantwoordt de vragen hieronder.
2. Integratie met alleen prijzen, plus de prijskaart. Meteen bruikbaar.
3. Inloggen en officieel verbruik/saldo van Frank.
4. Live saldo met de P1-sensor, en de saldokaart.
5. HACS-klaar maken: README, versies, validatie.

## Vragen aan jou

1. Welke P1-meter of slimmemeter-integratie heb je in HA (HomeWizard, DSMR, iets anders)? En hoe heten de sensoren?
2. Heb je zonnepanelen en/of een thuisbatterij? Zo ja, welke?
3. Heb je bij Frank stroom én gas? Moet gas ook in de kaart?
4. Weet je wat Frank je vanaf 2027 voor teruglevering betaalt (kale marktprijs, of iets erboven/eronder)?
5. Gebruik je de bestaande "Frank Energie"-integratie uit HACS al?
6. Optie A of B?
