# HAFrank

Home Assistant-integratie met dashboardkaart voor **Frank Energie**:

- stroomprijs **per kwartier**, vandaag en morgen, all-in en kaal;
- gasprijs;
- goedkoopste uur en goedkoopste twee uur, plus een schakelaar "stroom nu goedkoop" voor automatiseringen;
- na inloggen: net als in de Frank-app **verwacht, werkelijk en het verschil** deze maand en per dag (terugkrijgen of bijbetalen), je verbruik deze maand, je contractjaar en je facturen. Alles **uit Frank's eigen cijfers**;
- optioneel, met een P1-meter (HomeWizard): een **schatting van vandaag**, want Frank heeft het verbruik pas de volgende dag. Zonder P1-meter wordt die schatting niet getoond.

[Voorstel](docs/voorstel.md) · [Mock-up](docs/mockup.html)

## Installeren

1. HACS → Integraties → ⋮ → **Aangepaste repositories** → `https://github.com/rembrand20/HAFrank`, categorie *Integratie*.
2. Installeer **HAFrank** en herstart Home Assistant.
3. Instellingen → Apparaten & diensten → **Integratie toevoegen** → *HAFrank*.
4. Kies **Inloggen met mijn Frank-account** of **Alleen prijzen**.
5. Optioneel: kies de tellerstanden van je P1-meter, voor de schatting van vandaag. Een HomeWizard P1 wordt automatisch voorgesteld:
   - stroom verbruikt (kWh), stroom teruggeleverd (kWh), gas (m³). Laat je ze leeg, dan zie je alleen Frank's cijfers.
6. Kies hoe teruglevering wordt vergoed (zie hieronder).

Je wachtwoord wordt **niet** opgeslagen, alleen het token dat Frank teruggeeft. Als dat verloopt, vraagt HA je om opnieuw in te loggen.

## De kaart

De kaart wordt door de integratie zelf meegeleverd, je hoeft geen resource toe te voegen. Voeg op je dashboard een kaart toe en kies **HAFrank**, of in YAML:

```yaml
type: custom:hafrank-card
```

Optioneel kies je per onderdeel wat je ziet. Dat kan met vinkjes in de kaarteditor (dashboard bewerken → kaart → **Wat wil je zien?**) of in YAML:

```yaml
type: custom:hafrank-card
title: Stroom
show: [month, day, split, chart, year, ere, prices, live]
```

| Onderdeel | Wat je ziet |
|---|---|
| `month` | Deze maand bij Frank: verwacht, werkelijk, verschil, prognose en facturen |
| `day` | Dag bij Frank: verwacht, werkelijk, verschil (zoals in de app) |
| `split` | Verdeling stroom, gas en teruglevering van die dag |
| `chart` | Ontwikkeling: verschil per dag (deze maand) en per maand (dit contractjaar), zoals in de Frank-app |
| `year` | Contractjaar en jaarafrekening |
| `ere` | Joulo: ERE's uit thuisladen (alleen als je Joulo hebt ingesteld) |
| `prices` | Stroomprijs per kwartier, grafiek en goedkoopste uren |
| `live` | Vandaag: schatting van je P1-meter (alleen met P1-meter) |

Laat je `show` weg (of vink je niets aan), dan zie je alles. De volgorde op de kaart staat vast. Wil je een andere volgorde, zet dan meerdere HAFrank-kaarten onder elkaar, elk met één onderdeel.

De kaart zoekt de HAFrank-sensoren zelf op, ook als je ze een andere naam geeft.

## Contractjaar en jaarafrekening

Frank verrekent elke maand het **verschil** tussen verwacht en werkelijk, twee maanden later op je termijnfactuur. Aan het eind van je contractjaar volgt de jaarafrekening. HAFrank telt alle maandverschillen van je contractjaar op:

- **Verschil dit contractjaar**: de som tot nu toe (negatief = terugkrijgen, net als in de app);
- **Al verrekend** en **nog te verrekenen** (de laatste twee maanden staan nog niet op een factuur);
- **Prognose**: het jaartotaal als de lopende maand net zo eindigt als hij nu gaat;
- **Einde contractjaar**: de datum waarna de jaarafrekening komt.

Het contractjaar begint op je leverdatum bij Frank, die HAFrank zelf ophaalt. Loopt jouw contractjaar anders, pas het dan aan via de integratie → **Configureren** → *Contractjaar en eerdere maanden*.

HAFrank haalt het verschil van elke maand van je contractjaar bij Frank op (verwacht en werkelijk per maand), ook van maanden vóór de installatie. Heeft Frank voor een maand geen cijfers, dan kun je die op hetzelfde scherm zelf invullen: neem het **Verschil** over uit de Frank-app. Frank's eigen cijfers gaan altijd voor.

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
| Verbruik / teruglevering / gas / kosten / saldo vandaag (schatting) | uit je P1-meter × kwartierprijs; alleen met P1-meter |
| Verbruik / teruglevering / gas deze maand (Frank) | opgeteld uit Frank's dagcijfers, t/m de laatste meterstand |
| Verschil per dag (− = terug) | verwacht en werkelijk per dag, zoals in de Frank-app |
| Verwacht, werkelijk en verschil deze maand (− = terugkrijgen) | uit je Frank-account, t/m de laatste meterstand |
| Prognose verschil einde maand | als de rest van de maand net zo verloopt als tot nu toe |
| Verschil dit contractjaar, al verrekend, nog te verrekenen, prognose, einde contractjaar | zie hierboven |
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

## Joulo: ERE's uit thuisladen (optioneel)

Laad je thuis via [Joulo](https://joulo.nl), dan kan HAFrank je **ERE's** (emissiereductie-eenheden) laten zien. HAFrank leest alleen; je laadpaal wordt niet aangestuurd.

1. Maak in je Joulo-dashboard een token: **Developer → API** (begint met `jpt_`).
2. Instellingen → Apparaten & diensten → HAFrank → **Configureren** → **Joulo (ERE's)** → plak het token.

Je krijgt een apparaat **Joulo ERE's** met: ERE's dit jaar en deze maand, uitbetaald, nog uit te betalen, nog niet verkocht (aantal en waarde), prognose dit jaar, ERE-prijs en servicekosten. Alles per kalenderjaar, zoals Joulo en de NEa rekenen. De prognose en de waarde van nog niet verkochte ERE's zijn Joulo's schatting. Gegevens worden elk uur opgehaald.

## Goed om te weten

- **Frank is de bron.** Deze maand, per dag, het contractjaar en de facturen komen allemaal van Frank. De P1-meter wordt alleen gebruikt voor **vandaag**, en dat heet overal "schatting".
- **Frank loopt ongeveer een dag achter**: Frank krijgt je verbruik via de netbeheerder. Daarom bestaat de schatting van vandaag.
- **Schatting vandaag** = tellerstand × kwartierprijs. Vaste leveringskosten, netbeheerkosten en de vermindering energiebelasting zitten er niet in; die staan wel in de cijfers van Frank. "Verwacht tot nu" is Frank's maandverwachting per dag, naar rato van hoe laat het is.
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
