# HAFrank

Home Assistant-integratie met dashboardkaart voor **Frank Energie**:

- stroomprijs **per kwartier**, vandaag en morgen, all-in en kaal;
- gasprijs;
- goedkoopste uur en goedkoopste twee uur, plus een schakelaar "stroom nu goedkoop" voor automatiseringen;
- **live saldo** van vandaag en deze maand, berekend uit je P1-meter (HomeWizard) × de kwartierprijs: sta je in de plus of in de min?
- na inloggen: je **voorschot**, de verwachte kosten deze maand, of je verwacht **terug te krijgen of bij te betalen**, het officiële verbruik van gisteren en je facturen.

[Voorstel](docs/voorstel.md) · [Mock-up](docs/mockup.html)

## Installeren

1. HACS → Integraties → ⋮ → **Aangepaste repositories** → `https://github.com/rembrand20/HAFrank`, categorie *Integratie*.
2. Installeer **HAFrank** en herstart Home Assistant.
3. Instellingen → Apparaten & diensten → **Integratie toevoegen** → *HAFrank*.
4. Kies **Inloggen met mijn Frank-account** of **Alleen prijzen**.
5. Kies de tellerstanden van je P1-meter. Een HomeWizard P1 wordt automatisch voorgesteld:
   - stroom verbruikt (kWh), stroom teruggeleverd (kWh), gas (m³).
6. Kies hoe teruglevering wordt vergoed (zie hieronder).

Je wachtwoord wordt **niet** opgeslagen, alleen het token dat Frank teruggeeft. Als dat verloopt, vraagt HA je om opnieuw in te loggen.

## De kaart

De kaart wordt door de integratie zelf meegeleverd, je hoeft geen resource toe te voegen. Voeg op je dashboard een kaart toe en kies **HAFrank**, of in YAML:

```yaml
type: custom:hafrank-card
```

Optioneel:

```yaml
type: custom:hafrank-card
title: Stroom
show: [prices, live, account]   # kies welke delen je wilt zien
```

De kaart zoekt de HAFrank-sensoren zelf op, ook als je ze een andere naam geeft.

## Teruglevering en het einde van salderen

Tot en met 31 december 2026 mag je teruglevering wegstrepen tegen verbruik (saldering). Vanaf 1 januari 2027 niet meer: dan krijg je voor teruggeleverde stroom ongeveer de kale marktprijs, afhankelijk van je contract.

| Instelling | Wat een teruggeleverde kWh oplevert |
|---|---|
| **Automatisch** (standaard) | t/m 2026 de all-in prijs, vanaf 2027 de marktprijs + opslag |
| Saldering | altijd de all-in prijs van dat kwartier |
| Marktprijs + opslag | kale marktprijs + de opslag die je instelt (mag negatief) |

Weet je wat Frank je vanaf 2027 betaalt? Stel de opslag in via de integratie → **Configureren**.

## Sensoren

| Sensor | Uitleg |
|---|---|
| Stroomprijs | all-in prijs van dit kwartier; attributen: alle kwartieren van vandaag en morgen, niveau (goedkoop/normaal/duur) |
| Stroomprijs kaal | kale marktprijs |
| Terugleverprijs | wat je nu per teruggeleverde kWh krijgt |
| Laagste / hoogste / gemiddelde prijs vandaag | |
| Goedkoopste uur, goedkoopste 2 uur | starttijd van het goedkoopste aaneengesloten blok vanaf nu |
| Gasprijs | all-in per m³ |
| Stroom nu goedkoop (binair) | aan in het goedkoopste kwart van de dag |
| Verbruik / teruglevering / gas / kosten / saldo vandaag en deze maand | live, uit je P1-meter |
| Verwacht, werkelijk en verschil deze maand (− = terugkrijgen) | uit je Frank-account, t/m de laatste meterstand |
| Voorschot | uit je Frank-account (nog te controleren) |
| Verbruik / teruglevering / gas / saldo gisteren | officieel, uit je Frank-account |
| Vorige en huidige factuur | uit je Frank-account |

### Voorbeeld: wasmachine of auto in het goedkoopste uur

```yaml
automation:
  - alias: Laden in goedkoopste uur
    triggers:
      - trigger: time
        at: sensor.frank_energie_goedkoopste_uur   # controleer de naam bij jou
    actions:
      - action: switch.turn_on
        target:
          entity_id: switch.laadpaal
```

## Goed om te weten

- **Live saldo** = tellerstand × kwartierprijs. Vaste leveringskosten, netbeheerkosten en de vermindering energiebelasting zitten er niet in; die staan wel in de cijfers van Frank.
- **Frank loopt ongeveer een dag achter**: Frank krijgt je verbruik via de netbeheerder. Daarom komen "vandaag" en "deze maand (live)" van je P1-meter, en "gisteren" en de afrekening van Frank.
- Als Home Assistant uit stond, wordt het verbruik in die tijd bij de volgende meting in één keer geteld, tegen de prijs van dat moment.
- De prijzen zijn Frank's standaardprijzen per kwartier. Heb je een afwijkende opslag in je contract, dan kan je all-in prijs een fractie verschillen.
- De API van Frank is **niet officieel**. Als Frank iets verandert, staat alles op één plek (`api.py`) om het snel te herstellen.

## Ontwikkelen

```bash
pip install -r requirements_test.txt ruff
```

```bash
pytest -q
```

De tests gebruiken echte kwartierprijzen van 12 december 2026 (`tests/fixtures`).
