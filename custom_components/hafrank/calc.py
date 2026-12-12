"""Rekenlogica zonder Home Assistant-afhankelijkheden (goed te testen)."""

from __future__ import annotations

from collections.abc import Callable
from datetime import date, datetime, timedelta

from .api import Price
from .const import FEED_IN_AUTO, FEED_IN_MARKET, FEED_IN_NETTING, NETTING_END


def price_at(prices: list[Price], moment: datetime) -> Price | None:
    """De prijs die geldt op `moment`."""
    for p in prices:
        if p.start <= moment < p.end:
            return p
    return None


def level(prices: list[Price], price: Price) -> str:
    """'goedkoop', 'normaal' of 'duur' ten opzichte van de dag zelf (kwartielen)."""
    totals = sorted(p.total for p in prices)
    if not totals:
        return "normaal"
    n = len(totals)
    if price.total <= totals[n // 4 - 1 if n >= 4 else 0]:
        return "goedkoop"
    if price.total >= totals[n - n // 4 if n >= 4 else n - 1]:
        return "duur"
    return "normaal"


def cheapest_block(prices: list[Price], length: int, after: datetime) -> tuple[datetime, float] | None:
    """Start en gemiddelde all-in prijs van het goedkoopste aaneengesloten blok
    van `length` perioden dat niet vóór het lopende kwartier begint."""
    future = [p for p in prices if p.end > after]
    best: tuple[datetime, float] | None = None
    for i in range(len(future) - length + 1):
        window = future[i : i + length]
        avg = sum(p.total for p in window) / length
        if best is None or avg < best[1]:
            best = (window[0].start, avg)
    return best


def feed_in_mode_for(mode: str, day: date) -> str:
    """Welke terugleverregel geldt er op `day`."""
    if mode == FEED_IN_AUTO:
        return FEED_IN_NETTING if day < NETTING_END else FEED_IN_MARKET
    return mode


def feed_in_price(price: Price, mode: str, markup: float, day: date) -> float:
    """Wat je per teruggeleverde kWh krijgt.

    - saldering (t/m 2026): teruglevering valt weg tegen verbruik, dus telt
      tegen de all-in prijs.
    - marktprijs (vanaf 2027): kale marktprijs plus een instelbare
      opslag (kan negatief zijn, afhankelijk van je contract).
    """
    if feed_in_mode_for(mode, day) == FEED_IN_NETTING:
        return price.total
    return price.market + markup


class Ledger:
    """Houdt verbruik, teruglevering en bedragen bij voor één periode."""

    FIELDS = ("import_kwh", "import_cost", "export_kwh", "export_revenue", "gas_m3", "gas_cost")

    def __init__(self, data: dict | None = None) -> None:
        data = data or {}
        for f in self.FIELDS:
            setattr(self, f, float(data.get(f, 0.0)))

    @property
    def net(self) -> float:
        """Positief = in de plus, negatief = in de min."""
        return self.export_revenue - self.import_cost - self.gas_cost

    def as_dict(self) -> dict[str, float]:
        return {f: getattr(self, f) for f in self.FIELDS}

    def add_import(self, kwh: float, price: float) -> None:
        self.import_kwh += kwh
        self.import_cost += kwh * price

    def add_export(self, kwh: float, price: float) -> None:
        self.export_kwh += kwh
        self.export_revenue += kwh * price

    def add_gas(self, m3: float, price: float) -> None:
        self.gas_m3 += m3
        self.gas_cost += m3 * price


def meter_delta(previous: float | None, current: float, limit: float) -> float:
    """Verschil tussen twee tellerstanden. Negatief (teller gereset) of
    onrealistisch groot (bijv. na een lange storing) telt niet mee."""
    if previous is None:
        return 0.0
    delta = current - previous
    if delta <= 0 or delta > limit:
        return 0.0
    return delta


# ---------------------------------------------------------------- contractjaar


def _anniversary(start: date, year: int) -> date:
    """Verjaardag van de startdatum in `year` (29 februari wordt 28 februari)."""
    try:
        return start.replace(year=year)
    except ValueError:
        return start.replace(year=year, day=28)


def contract_year(start: date, today: date) -> tuple[date, date]:
    """Begin en einde (exclusief) van het contractjaar waar `today` in valt."""
    begin = _anniversary(start, today.year)
    if begin > today:
        begin = _anniversary(start, today.year - 1)
    return begin, _anniversary(start, begin.year + 1)


def month_key(d: date) -> str:
    return f"{d.year:04d}-{d.month:02d}"


def months_between(begin: date, end: date) -> list[str]:
    """Maanden van het contractjaar: vanaf de maand van `begin` tot de maand van `end`.
    Begint je contract halverwege een maand, dan telt die maand bij het jaar dat erin begint."""
    out, y, m = [], begin.year, begin.month
    stop = date(end.year, end.month, 1)
    while date(y, m, 1) < stop:
        out.append(f"{y:04d}-{m:02d}")
        y, m = (y + 1, 1) if m == 12 else (y, m + 1)
    return out


def add_months(key: str, n: int) -> str:
    y, m = int(key[:4]), int(key[5:7]) + n
    while m > 12:
        y, m = y + 1, m - 12
    while m < 1:
        y, m = y - 1, m + 12
    return f"{y:04d}-{m:02d}"


def month_forecast(actual: float | None, expected_until: float | None, expected_month: float | None) -> float | None:
    """Verwacht verschil aan het einde van de maand, als de rest van de maand
    net zo verloopt als tot nu toe (werkelijk/verwacht blijft gelijk)."""
    if actual is None or not expected_until or expected_month is None:
        return None
    return expected_month * (actual / expected_until) - expected_month


def year_summary(
    begin: date,
    end: date,
    current_month: str,
    stored: dict[str, dict],
    manual: dict[str, float],
    forecast: float | None,
    termijnen: dict[str, float] | None = None,
) -> dict:
    """Som van de maandverschillen in het contractjaar.

    Frank verrekent het verschil van maand M op de factuur van maand M+2.
    Negatief = terugkrijgen (zelfde teken als de Frank-app).
    """
    termijnen = termijnen or {}
    months = []
    total = settled = pending = 0.0
    missing = []
    for key in months_between(begin, end):
        if key > current_month:
            break
        rec = stored.get(key) or {}
        if rec.get("final") and rec.get("difference") is not None:
            value, source = rec["difference"], "frank"
        elif key in manual:
            value, source = manual[key], "handmatig"
        elif rec.get("difference") is not None:
            value, source = rec["difference"], "frank" if key == current_month else "frank (onvolledig)"
        else:
            value, source = None, None
            missing.append(key)
        is_settled = add_months(key, 2) <= current_month
        if value is not None:
            total += value
            if is_settled:
                settled += value
            else:
                pending += value
        months.append(
            {
                "month": key,
                "difference": None if value is None else round(value, 2),
                "source": source,
                "settled": is_settled,
                "current": key == current_month,
                "termijn": termijnen.get(key),
            }
        )
    with_forecast = None
    if forecast is not None:
        cur = next((m["difference"] or 0.0 for m in months if m["current"]), 0.0)
        with_forecast = total - cur + forecast
    return {
        "start": begin.isoformat(),
        "end": end.isoformat(),
        "total": round(total, 2),
        "settled": round(settled, 2),
        "pending": round(pending, 2),
        "total_with_forecast": None if with_forecast is None else round(with_forecast, 2),
        "missing_months": missing,
        "months": months,
    }


def add_energy_tax(data: dict, tax_kwh: float | None, tax_m3: float | None, netting: bool) -> None:
    """Frank's dagkosten (periodUsageAndCosts) zijn zónder energiebelasting.
    Tel die erbij, zodat 'gisteren' klopt met 'Werkelijk' in de Frank-app.

    Met saldering krijg je over teruggeleverde stroom ook de energiebelasting terug.
    """
    imp_kwh, imp = data.get("yesterday_import_kwh"), data.get("yesterday_import_cost")
    exp_kwh, exp = data.get("yesterday_export_kwh"), data.get("yesterday_export_revenue")
    gas_m3, gas = data.get("yesterday_gas_m3"), data.get("yesterday_gas_cost")
    data["yesterday_excl_energy_tax"] = {"import_cost": imp, "export_revenue": exp, "gas_cost": gas}
    if tax_kwh is not None and imp is not None and imp_kwh is not None:
        data["yesterday_import_cost"] = imp + imp_kwh * tax_kwh
    if tax_kwh is not None and netting and exp is not None and exp_kwh is not None:
        data["yesterday_export_revenue"] = exp + exp_kwh * tax_kwh
    if tax_m3 is not None and gas is not None and gas_m3 is not None:
        data["yesterday_gas_cost"] = gas + gas_m3 * tax_m3
    data["energy_tax"] = {"kwh": tax_kwh, "m3": tax_m3, "netting": netting}
    if data.get("yesterday_import_cost") is not None:
        data["yesterday_net"] = (
            (data.get("yesterday_export_revenue") or 0.0) - data["yesterday_import_cost"] - (data.get("yesterday_gas_cost") or 0.0)
        )


# ---------------------------------------------------------------- terugrekenen uit de geschiedenis


def hour_price(prices: list[Price], start: datetime) -> Price | None:
    """Gemiddelde prijs van de kwartieren in het uur dat op `start` begint."""
    quarters = [p for p in prices if start <= p.start < start + timedelta(hours=1)]
    if not quarters:
        return None
    n = len(quarters)
    return Price(
        start=start,
        end=start + timedelta(hours=1),
        market=sum(p.market for p in quarters) / n,
        market_tax=sum(p.market_tax for p in quarters) / n,
        markup=sum(p.markup for p in quarters) / n,
        energy_tax=sum(p.energy_tax for p in quarters) / n,
    )


def book_hours(
    hours: dict[str, list[tuple[datetime, float]]],
    prices: Callable[[str, datetime], Price | None],
    periods: dict[str, tuple[datetime, datetime]],
    feed_in_mode: str,
    feed_in_markup: float,
) -> dict[str, Ledger]:
    """Boek verbruik per uur (uit de geschiedenis van de P1-meter) op de juiste periodes.

    hours: per soort ("import", "export", "gas") een lijst (begin van het uur, hoeveelheid).
    prices: geeft voor (soort, uur) de prijs; "gas" krijgt de gasprijs.
    periods: naam -> (begin, einde) waarin een uur meetelt.
    """
    ledgers = {name: Ledger() for name in periods}
    for kind, rows in hours.items():
        for start, amount in rows:
            if amount is None or amount <= 0:
                continue
            p = prices(kind, start)
            if p is None:
                continue
            for name, (begin, end) in periods.items():
                if not begin <= start < end:
                    continue
                led = ledgers[name]
                if kind == "import":
                    led.add_import(amount, p.total)
                elif kind == "export":
                    led.add_export(amount, feed_in_price(p, feed_in_mode, feed_in_markup, start.date()))
                else:
                    led.add_gas(amount, p.total)
    return ledgers
