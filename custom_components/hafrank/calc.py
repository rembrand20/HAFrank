"""Rekenlogica zonder Home Assistant-afhankelijkheden (goed te testen)."""

from __future__ import annotations

from datetime import date, datetime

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
