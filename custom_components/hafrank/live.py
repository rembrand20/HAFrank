"""Live saldo: tellerstanden van de P1-meter (bijv. HomeWizard) × kwartierprijs."""

from __future__ import annotations

import logging
from collections.abc import Callable
from datetime import date, datetime, timedelta
from typing import Any

from homeassistant.const import STATE_UNAVAILABLE, STATE_UNKNOWN, UnitOfEnergy
from homeassistant.core import Event, EventStateChangedData, HomeAssistant, State, callback
from homeassistant.helpers.event import async_call_later, async_track_state_change_event, async_track_time_change
from homeassistant.helpers.storage import Store
from homeassistant.util import dt as dt_util

from .calc import Ledger, book_hours, feed_in_price, hour_price, meter_delta, price_at
from .coordinator import PriceCoordinator

_LOGGER = logging.getLogger(__name__)

STORAGE_VERSION = 1
# Meer dan dit tussen twee metingen is geen echt verbruik maar een storing/reset.
MAX_DELTA_KWH = 25.0
MAX_DELTA_M3 = 10.0
NOTIFY_INTERVAL = 10.0
# Verhoog dit om bij een update de geschiedenis opnieuw door te rekenen.
BACKFILL_VERSION = 1


class LiveTracker:
    """Telt verbruik, teruglevering en gas op tegen de geldende prijs."""

    def __init__(
        self,
        hass: HomeAssistant,
        entry_id: str,
        prices: PriceCoordinator,
        import_sensor: str | None,
        export_sensor: str | None,
        gas_sensor: str | None,
        feed_in_mode: str,
        feed_in_markup: float,
    ) -> None:
        self.hass = hass
        self.prices = prices
        self.sensors = {k: v for k, v in (("import", import_sensor), ("export", export_sensor), ("gas", gas_sensor)) if v}
        self.feed_in_mode = feed_in_mode
        self.feed_in_markup = feed_in_markup
        self._store: Store[dict[str, Any]] = Store(hass, STORAGE_VERSION, f"hafrank.{entry_id}")
        self._listeners: list[Callable[[], None]] = []
        self._unsubs: list[Callable[[], None]] = []
        self.day = dt_util.now().date().isoformat()
        self.month = self.day[:7]
        self.today = Ledger()
        self.yesterday = Ledger()  # ter controle naast de cijfers van Frank
        self.this_month = Ledger()
        self.last: dict[str, float] = {}
        self.updated: datetime | None = None
        self._notified = 0.0
        self._pending: Callable[[], None] | None = None
        self._backfilled = False

    async def async_start(self) -> None:
        stored = await self._store.async_load() or {}
        now = dt_util.now()
        today, yesterday = now.date().isoformat(), (now.date() - timedelta(days=1)).isoformat()
        if stored.get("month") == now.strftime("%Y-%m"):
            self.this_month = Ledger(stored.get("this_month"))
        if stored.get("day") == today:
            self.today = Ledger(stored.get("today"))
            if stored.get("yesterday_day") == yesterday:
                self.yesterday = Ledger(stored.get("yesterday"))
        elif stored.get("day") == yesterday:
            # HA stond uit rond middernacht: de opgeslagen dag is gisteren.
            self.yesterday = Ledger(stored.get("today"))
        self.last = {k: float(v) for k, v in (stored.get("last") or {}).items() if k in self.sensors}
        for kind, entity_id in self.sensors.items():
            if kind not in self.last and (value := self._read(self.hass.states.get(entity_id), kind)) is not None:
                self.last[kind] = value
        self._roll(now)
        if self.sensors and stored.get("backfill") != BACKFILL_VERSION:
            try:
                await self._backfill(now)
            except Exception:  # noqa: BLE001 - live tellen moet altijd blijven werken
                _LOGGER.exception("Terugrekenen uit de geschiedenis is mislukt; HAFrank telt vanaf nu")
            self._backfilled = True
            await self._store.async_save(self._data())
        if self.sensors:
            self._unsubs.append(async_track_state_change_event(self.hass, list(self.sensors.values()), self._on_change))
        self._unsubs.append(async_track_time_change(self.hass, self._midnight, hour=0, minute=0, second=0))

    async def async_stop(self) -> None:
        for unsub in self._unsubs:
            unsub()
        self._unsubs.clear()
        if self._pending is not None:
            self._pending()
            self._pending = None
        await self._store.async_save(self._data())

    @callback
    def add_listener(self, cb: Callable[[], None]) -> Callable[[], None]:
        self._listeners.append(cb)
        return lambda: self._listeners.remove(cb)

    def _data(self) -> dict[str, Any]:
        return {
            "day": self.day,
            "month": self.month,
            "today": self.today.as_dict(),
            "yesterday": self.yesterday.as_dict(),
            "yesterday_day": (date.fromisoformat(self.day) - timedelta(days=1)).isoformat(),
            "this_month": self.this_month.as_dict(),
            "last": self.last,
            "backfill": BACKFILL_VERSION if self._backfilled else None,
        }

    def _roll(self, now: datetime) -> bool:
        """Nieuwe dag/maand: tellers op nul. Geeft True als er iets veranderde."""
        day = now.date().isoformat()
        if day == self.day:
            return False
        follows = date.fromisoformat(day) - date.fromisoformat(self.day) == timedelta(days=1)
        self.yesterday = self.today if follows else Ledger()
        self.day = day
        self.today = Ledger()
        if day[:7] != self.month:
            self.month = day[:7]
            self.this_month = Ledger()
        return True

    @callback
    def _midnight(self, now: datetime) -> None:
        if self._roll(now):
            self._changed(force=True)

    def _changed(self, force: bool = False) -> None:
        self._store.async_delay_save(self._data, 60)
        # De P1-meter meet bijna elke seconde; sensoren hoeven niet zo vaak bij.
        # Binnen het interval plannen we één nalevering, zodat de laatste stand altijd doorkomt.
        wait = NOTIFY_INTERVAL - (self.hass.loop.time() - self._notified)
        if force or wait <= 0:
            self._notify()
        elif self._pending is None:
            self._pending = async_call_later(self.hass, wait, self._notify)

    @callback
    def _notify(self, _now: datetime | None = None) -> None:
        if self._pending is not None:
            self._pending()
            self._pending = None
        self._notified = self.hass.loop.time()
        for cb in list(self._listeners):
            cb()

    @callback
    def _on_change(self, event: Event[EventStateChangedData]) -> None:
        state = event.data["new_state"]
        kind = next((k for k, v in self.sensors.items() if state and v == state.entity_id), None)
        if kind is None or (value := self._read(state, kind)) is None:
            return
        delta = meter_delta(self.last.get(kind), value, MAX_DELTA_M3 if kind == "gas" else MAX_DELTA_KWH)
        self.last[kind] = value
        now = dt_util.now()
        self._roll(now)
        if delta and self.prices.data:
            self.record(kind, delta, now)
        self.updated = now
        self._changed()

    async def _backfill(self, now: datetime) -> None:
        """Reken deze maand, vandaag en gisteren terug uit de geschiedenis die Home Assistant
        al van de P1-meter heeft (uurstatistiek), tegen Frank's prijzen van die uren.

        Zo klopt 'deze maand' ook als HAFrank halverwege de maand is geïnstalleerd.
        """
        if "recorder" not in self.hass.config.components:
            return
        from homeassistant.components.recorder import get_instance
        from homeassistant.components.recorder.statistics import statistics_during_period

        today_start = dt_util.start_of_local_day(now)
        yesterday_start = today_start - timedelta(days=1)
        month_start = dt_util.start_of_local_day(now.replace(day=1))
        start = min(month_start, yesterday_start)
        end = now.replace(minute=0, second=0, microsecond=0)
        if end <= start:
            return
        ids = {v: k for k, v in self.sensors.items()}
        stats = await get_instance(self.hass).async_add_executor_job(
            statistics_during_period, self.hass, start, end, set(ids), "hour", None, {"change", "state"}
        )
        hours: dict[str, list[tuple[datetime, float]]] = {}
        last_state: dict[str, float] = {}
        for entity_id, rows in stats.items():
            kind = ids[entity_id]
            factor = (
                0.001
                if kind != "gas"
                and (self.hass.states.get(entity_id) or State(entity_id, "")).attributes.get("unit_of_measurement")
                == UnitOfEnergy.WATT_HOUR
                else 1.0
            )
            hours[kind] = [(dt_util.utc_from_timestamp(r["start"]), (r.get("change") or 0.0) * factor) for r in rows]
            if rows and rows[-1].get("state") is not None:
                last_state[kind] = rows[-1]["state"] * factor
        if not hours:
            return

        # Prijzen per dag ophalen (vandaag/morgen heeft de coordinator al).
        days: dict[date, list] = {}
        if self.prices.data:
            for d in (self.prices.data.today, self.prices.data.tomorrow):
                if d and d.electricity:
                    days[dt_util.as_local(d.electricity[0].start).date()] = d
        day = dt_util.as_local(start).date()
        while day <= now.date():
            if day not in days:
                days[day] = await self.prices.api.prices(day)
            day += timedelta(days=1)

        def price(kind: str, hour: datetime):
            d = days.get(dt_util.as_local(hour).date())
            if not d:
                return None
            return hour_price(d.gas if kind == "gas" else d.electricity, hour)

        books = book_hours(
            hours,
            price,
            {"month": (month_start, end), "today": (today_start, end), "yesterday": (yesterday_start, today_start)},
            self.feed_in_mode,
            self.feed_in_markup,
        )
        # Het lopende uur (na de laatste uurstatistiek) tegen de huidige prijs.
        for kind, state in last_state.items():
            gap = meter_delta(state, self.last.get(kind, state), MAX_DELTA_M3 if kind == "gas" else MAX_DELTA_KWH)
            if gap:
                for name in ("month", "today"):
                    self._book(books[name], kind, gap, now)
        self.this_month, self.today, self.yesterday = books["month"], books["today"], books["yesterday"]
        _LOGGER.info(
            "HAFrank: geschiedenis teruggerekend vanaf %s: deze maand %.1f kWh verbruik, %.1f kWh teruggeleverd",
            month_start.date(),
            self.this_month.import_kwh,
            self.this_month.export_kwh,
        )

    @staticmethod
    def _read(state: State | None, kind: str) -> float | None:
        """Tellerstand in kWh (of m³ voor gas)."""
        if state is None or state.state in (STATE_UNAVAILABLE, STATE_UNKNOWN):
            return None
        try:
            value = float(state.state)
        except ValueError:
            return None
        if kind != "gas" and state.attributes.get("unit_of_measurement") == UnitOfEnergy.WATT_HOUR:
            value /= 1000
        return value

    def record(self, kind: str, amount: float, now: datetime) -> None:
        """Boek `amount` kWh of m³ tegen de prijs die op `now` geldt."""
        for ledger in (self.today, self.this_month):
            self._book(ledger, kind, amount, now)

    def _book(self, ledger: Ledger, kind: str, amount: float, now: datetime) -> None:
        """Boek op één ledger tegen de prijs die op `now` geldt."""
        days = [d for d in (self.prices.data.today, self.prices.data.tomorrow) if d] if self.prices.data else []
        p = price_at_any(days, now, "gas" if kind == "gas" else "electricity")
        if p is None:
            return
        if kind == "import":
            ledger.add_import(amount, p.total)
        elif kind == "export":
            ledger.add_export(amount, feed_in_price(p, self.feed_in_mode, self.feed_in_markup, now.date()))
        else:
            ledger.add_gas(amount, p.total)


def price_at_any(days: list, moment: datetime, kind: str):
    """Prijs op `moment` uit vandaag of morgen (net na middernacht staat 'vandaag' nog onder morgen)."""
    for d in days:
        if p := price_at(d.gas if kind == "gas" else d.electricity, moment):
            return p
    return None
