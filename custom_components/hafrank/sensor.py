"""Sensoren van HAFrank."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from typing import Any

from homeassistant.components.sensor import SensorDeviceClass, SensorEntity, SensorEntityDescription, SensorStateClass
from homeassistant.const import CURRENCY_EURO, PERCENTAGE, UnitOfEnergy, UnitOfVolume
from homeassistant.core import HomeAssistant
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers.device_registry import DeviceEntryType, DeviceInfo
from homeassistant.helpers.entity import Entity
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback
from homeassistant.helpers.update_coordinator import CoordinatorEntity
from homeassistant.util import dt as dt_util

from . import HAFrankConfigEntry
from .api import DayPrices, Price
from .calc import Ledger, cheapest_block, feed_in_mode_for, feed_in_price, level, price_at
from .const import DOMAIN
from .coordinator import AccountCoordinator, PriceCoordinator, PriceData
from .joulo import JouloCoordinator
from .live import LiveTracker

EUR_KWH = f"{CURRENCY_EURO}/{UnitOfEnergy.KILO_WATT_HOUR}"
EUR_M3 = f"{CURRENCY_EURO}/{UnitOfVolume.CUBIC_METERS}"


def device(entry: HAFrankConfigEntry) -> DeviceInfo:
    return DeviceInfo(
        identifiers={(DOMAIN, entry.entry_id)},
        name="Frank Energie",
        manufacturer="Frank Energie",
        model="HAFrank",
        entry_type=DeviceEntryType.SERVICE,
    )


def _price_list(day: DayPrices | None) -> list[list[Any]]:
    """Compacte lijst voor de kaart: [start, all-in, marktprijs]."""
    if not day:
        return []
    return [[p.start.isoformat(), round(p.total, 5), round(p.market, 5)] for p in day.electricity]


# ---------------------------------------------------------------- prijzen


@dataclass(frozen=True, kw_only=True)
class PriceDesc(SensorEntityDescription):
    value_fn: Callable[[PriceData, datetime, Any], Any]
    attrs_fn: Callable[[PriceData, datetime, Any], dict[str, Any]] | None = None


def _now_price(d: PriceData, now: datetime) -> Price | None:
    return price_at(d.today.electricity, now) or (d.tomorrow and price_at(d.tomorrow.electricity, now))


def _gas_price(d: PriceData, now: datetime) -> float | None:
    p = price_at(d.today.gas, now) or (d.tomorrow and price_at(d.tomorrow.gas, now))
    return round(p.total, 5) if p else None


def _price_attrs(d: PriceData, now: datetime, _: Any) -> dict[str, Any]:
    p = _now_price(d, now)
    return {
        "level": level(d.today.electricity, p) if p else None,
        "market_price": round(p.market, 5) if p else None,
        "market_price_tax": round(p.market_tax, 5) if p else None,
        "sourcing_markup": round(p.markup, 5) if p else None,
        "energy_tax": round(p.energy_tax, 5) if p else None,
        "prices_today": _price_list(d.today),
        "prices_tomorrow": _price_list(d.tomorrow),
    }


def _block(hours: int) -> Callable[[PriceData, datetime, Any], Any]:
    def fn(d: PriceData, now: datetime, _: Any) -> Any:
        all_prices = d.today.electricity + (d.tomorrow.electricity if d.tomorrow else [])
        today_end = d.today.electricity[-1].end if d.today.electricity else now
        # Zonder prijzen van morgen alleen binnen vandaag zoeken.
        res = cheapest_block(all_prices if d.tomorrow else [p for p in all_prices if p.end <= today_end], hours * 4, now)
        return res

    return fn


def _feed_in(d: PriceData, now: datetime, live: LiveTracker | None) -> float | None:
    p = _now_price(d, now)
    if not p:
        return None
    mode = live.feed_in_mode if live else "auto"
    markup = live.feed_in_markup if live else 0.0
    return round(feed_in_price(p, mode, markup, now.date()), 5)


def _stat(fn: Callable[[list[float]], float]) -> Callable[[PriceData, datetime, Any], Any]:
    return lambda d, now, _: round(fn([p.total for p in d.today.electricity]), 5) if d.today.electricity else None


PRICE_SENSORS: tuple[PriceDesc, ...] = (
    PriceDesc(
        key="electricity_price",
        translation_key="electricity_price",
        native_unit_of_measurement=EUR_KWH,
        suggested_display_precision=3,
        value_fn=lambda d, now, _: round(p.total, 5) if (p := _now_price(d, now)) else None,
        attrs_fn=_price_attrs,
    ),
    PriceDesc(
        key="electricity_market_price",
        translation_key="electricity_market_price",
        native_unit_of_measurement=EUR_KWH,
        suggested_display_precision=3,
        value_fn=lambda d, now, _: round(p.market, 5) if (p := _now_price(d, now)) else None,
    ),
    PriceDesc(
        key="feed_in_price",
        translation_key="feed_in_price",
        native_unit_of_measurement=EUR_KWH,
        suggested_display_precision=3,
        value_fn=_feed_in,
        attrs_fn=lambda d, now, live: {"mode": feed_in_mode_for(live.feed_in_mode if live else "auto", now.date())},
    ),
    PriceDesc(
        key="price_min", translation_key="price_min", native_unit_of_measurement=EUR_KWH, suggested_display_precision=3, value_fn=_stat(min)
    ),
    PriceDesc(
        key="price_max", translation_key="price_max", native_unit_of_measurement=EUR_KWH, suggested_display_precision=3, value_fn=_stat(max)
    ),
    PriceDesc(
        key="price_avg",
        translation_key="price_avg",
        native_unit_of_measurement=EUR_KWH,
        suggested_display_precision=3,
        value_fn=_stat(lambda v: sum(v) / len(v)),
    ),
    PriceDesc(
        key="cheapest_hour",
        translation_key="cheapest_hour",
        device_class=SensorDeviceClass.TIMESTAMP,
        value_fn=lambda d, now, _: r[0] if (r := _block(1)(d, now, _)) else None,
        attrs_fn=lambda d, now, _: {"average_price": round(r[1], 5) if (r := _block(1)(d, now, _)) else None},
    ),
    PriceDesc(
        key="cheapest_2_hours",
        translation_key="cheapest_2_hours",
        device_class=SensorDeviceClass.TIMESTAMP,
        value_fn=lambda d, now, _: r[0] if (r := _block(2)(d, now, _)) else None,
        attrs_fn=lambda d, now, _: {"average_price": round(r[1], 5) if (r := _block(2)(d, now, _)) else None},
    ),
    PriceDesc(
        key="gas_price",
        translation_key="gas_price",
        native_unit_of_measurement=EUR_M3,
        suggested_display_precision=3,
        value_fn=lambda d, now, _: _gas_price(d, now),
    ),
)


class PriceSensor(CoordinatorEntity[PriceCoordinator], SensorEntity):
    _attr_has_entity_name = True
    _unrecorded_attributes = frozenset({"prices_today", "prices_tomorrow"})
    entity_description: PriceDesc

    def __init__(self, entry: HAFrankConfigEntry, desc: PriceDesc) -> None:
        super().__init__(entry.runtime_data.prices)
        self.entity_description = desc
        self._live = entry.runtime_data.live
        self._attr_unique_id = f"{entry.entry_id}_{desc.key}"
        self._attr_device_info = device(entry)

    @property
    def native_value(self) -> Any:
        return self.entity_description.value_fn(self.coordinator.data, dt_util.now(), self._live)

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        attrs = {"hafrank": self.entity_description.key}
        if self.entity_description.attrs_fn:
            attrs.update(self.entity_description.attrs_fn(self.coordinator.data, dt_util.now(), self._live))
        return attrs


# ---------------------------------------------------------------- schatting vandaag (P1)

LIVE_SENSORS: tuple[tuple[str, str, Callable[[Ledger], float]], ...] = (
    # (sleutel, eenheid, waarde) -- alleen voor vandaag
    ("import_kwh", UnitOfEnergy.KILO_WATT_HOUR, lambda led: led.import_kwh),
    ("import_cost", CURRENCY_EURO, lambda led: led.import_cost),
    ("export_kwh", UnitOfEnergy.KILO_WATT_HOUR, lambda led: led.export_kwh),
    ("export_revenue", CURRENCY_EURO, lambda led: led.export_revenue),
    ("gas_m3", UnitOfVolume.CUBIC_METERS, lambda led: led.gas_m3),
    ("gas_cost", CURRENCY_EURO, lambda led: led.gas_cost),
    ("net", CURRENCY_EURO, lambda led: led.net),
)


class LiveSensor(SensorEntity):
    _attr_has_entity_name = True
    _attr_should_poll = False

    def __init__(self, entry: HAFrankConfigEntry, period: str, key: str, unit: str, fn: Callable[[Ledger], float]) -> None:
        self._live: LiveTracker = entry.runtime_data.live  # type: ignore[assignment]
        self._period = period
        self._fn = fn
        self._key = f"{period}_{key}"
        self._attr_translation_key = self._key
        self._attr_unique_id = f"{entry.entry_id}_live_{self._key}"
        self._attr_device_info = device(entry)
        self._attr_native_unit_of_measurement = unit
        self._attr_suggested_display_precision = 2 if unit == CURRENCY_EURO else 3
        if unit == CURRENCY_EURO:
            self._attr_device_class = SensorDeviceClass.MONETARY
            self._attr_state_class = SensorStateClass.TOTAL
        elif unit == UnitOfEnergy.KILO_WATT_HOUR:
            self._attr_device_class = SensorDeviceClass.ENERGY
            self._attr_state_class = SensorStateClass.TOTAL_INCREASING
        else:
            self._attr_device_class = SensorDeviceClass.GAS
            self._attr_state_class = SensorStateClass.TOTAL_INCREASING

    async def async_added_to_hass(self) -> None:
        self.async_on_remove(self._live.add_listener(self.async_write_ha_state))

    @property
    def native_value(self) -> float:
        return round(self._fn(self._live.today), 4)

    @property
    def last_reset(self) -> datetime | None:
        if self._attr_state_class != SensorStateClass.TOTAL:
            return None
        return dt_util.start_of_local_day()

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        return {
            "hafrank": f"live_{self._key}",
            "estimate": True,
            "updated": self._live.updated.isoformat() if self._live.updated else None,
        }


# ---------------------------------------------------------------- account

ACCOUNT_SENSORS: tuple[tuple[str, str | None], ...] = (
    ("expected_costs_month", CURRENCY_EURO),
    ("actual_costs_until_reading", CURRENCY_EURO),
    ("expected_costs_until_reading", CURRENCY_EURO),
    ("month_difference", CURRENCY_EURO),
    ("month_forecast", CURRENCY_EURO),
    ("day_difference", CURRENCY_EURO),
    ("month_import_kwh", UnitOfEnergy.KILO_WATT_HOUR),
    ("month_export_kwh", UnitOfEnergy.KILO_WATT_HOUR),
    ("month_gas_m3", UnitOfVolume.CUBIC_METERS),
    ("year_total", CURRENCY_EURO),
    ("year_settled", CURRENCY_EURO),
    ("year_pending", CURRENCY_EURO),
    ("year_forecast", CURRENCY_EURO),
    ("year_end", None),
    ("yesterday_import_kwh", UnitOfEnergy.KILO_WATT_HOUR),
    ("yesterday_import_cost", CURRENCY_EURO),
    ("yesterday_export_kwh", UnitOfEnergy.KILO_WATT_HOUR),
    ("yesterday_export_revenue", CURRENCY_EURO),
    ("yesterday_gas_m3", UnitOfVolume.CUBIC_METERS),
    ("yesterday_gas_cost", CURRENCY_EURO),
    ("yesterday_net", CURRENCY_EURO),
    ("previous_invoice", CURRENCY_EURO),
    ("current_invoice", CURRENCY_EURO),
)

YEAR_FIELDS = {"year_total": "total", "year_settled": "settled", "year_pending": "pending", "year_forecast": "total_with_forecast"}

ACCOUNT_EXTRA = {
    "actual_costs_until_reading": ("last_meter_reading",),
    "expected_costs_until_reading": ("last_meter_reading",),
    "month_difference": ("last_meter_reading", "expected_costs_until_reading", "actual_costs_until_reading"),
    "day_difference": ("day_date", "day_expected", "day_actual"),
    "month_import_kwh": ("month_until", "month_days", "month_import_cost"),
    "month_export_kwh": ("month_until", "month_days", "month_export_revenue"),
    "month_gas_m3": ("month_until", "month_days", "month_gas_cost"),
    "previous_invoice": ("previous_invoice_period",),
    "current_invoice": ("current_invoice_period",),
}


class AccountSensor(CoordinatorEntity[AccountCoordinator], SensorEntity):
    _attr_has_entity_name = True
    _unrecorded_attributes = frozenset({"months", "termijnen", "missing_months", "hours", "days"})

    def __init__(self, entry: HAFrankConfigEntry, key: str, unit: str | None) -> None:
        super().__init__(entry.runtime_data.account)  # type: ignore[arg-type]
        self._key = key
        self._attr_translation_key = key
        self._attr_unique_id = f"{entry.entry_id}_account_{key}"
        self._attr_device_info = device(entry)
        self._attr_native_unit_of_measurement = unit
        self._attr_suggested_display_precision = 2 if unit == CURRENCY_EURO else 3
        if unit == CURRENCY_EURO:
            self._attr_device_class = SensorDeviceClass.MONETARY
        elif unit == UnitOfEnergy.KILO_WATT_HOUR:
            self._attr_device_class = SensorDeviceClass.ENERGY
        elif unit == UnitOfVolume.CUBIC_METERS:
            self._attr_device_class = SensorDeviceClass.GAS
        elif key == "year_end":
            self._attr_device_class = SensorDeviceClass.DATE

    @property
    def native_value(self) -> Any:
        if self._key.startswith("year_"):
            year = self.coordinator.data.get("year")
            if not year:
                return None
            if self._key == "year_end":
                # Laatste dag van het contractjaar: dan komt de jaarafrekening.
                return date.fromisoformat(year["end"]) - timedelta(days=1)
            v = year.get(YEAR_FIELDS[self._key])
        else:
            v = self.coordinator.data.get(self._key)
        return round(v, 4) if isinstance(v, float) else v

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        attrs: dict[str, Any] = {"hafrank": f"account_{self._key}"}
        for k in ACCOUNT_EXTRA.get(self._key, ()):
            attrs[k] = self.coordinator.data.get(k)
        year = self.coordinator.data.get("year")
        if self._key == "year_total":
            attrs.update(year or {"contract_start_unknown": True})
        elif self._key.startswith("year_") and year:
            attrs.update({"start": year["start"], "end": year["end"]})
        if self._key in ("yesterday_import_kwh", "yesterday_import_cost", "yesterday_net"):
            d = self.coordinator.data
            attrs["complete"] = d.get("yesterday_complete")
            attrs["hours_with_data"] = d.get("yesterday_hours_with_data")
            attrs["day_completeness"] = d.get("day_completeness")
        if self._key == "yesterday_import_kwh":
            attrs["hours_sum"] = self.coordinator.data.get("yesterday_hours_sum")
            attrs["hours"] = self.coordinator.data.get("yesterday_hours")
        if self._key == "month_difference":
            # Verschil per dag deze maand, voor de grafiek 'Ontwikkeling'.
            attrs["days"] = self.coordinator.data.get("month_days_series")
        if self._key == "month_forecast":
            attrs["expected_costs_month"] = self.coordinator.data.get("expected_costs_month")
        if self._key == "current_invoice":
            attrs["termijnen"] = self.coordinator.data.get("termijnen")
        return attrs


# ---------------------------------------------------------------- Joulo: ERE's

ERE_SENSORS: tuple[tuple[str, str | None, int], ...] = (
    # (sleutel, eenheid, decimalen)
    ("ere_year", "ERE", 1),
    ("ere_month", "ERE", 1),
    ("ere_paid", CURRENCY_EURO, 2),
    ("ere_to_receive", CURRENCY_EURO, 2),
    ("ere_unsold", "ERE", 1),
    ("ere_unsold_value", CURRENCY_EURO, 2),
    ("ere_forecast_year", CURRENCY_EURO, 2),
    ("ere_price", f"{CURRENCY_EURO}/ERE", 3),
    ("ere_fee", PERCENTAGE, 1),
)
# Bedragen die nog niet vaststaan (Joulo's schatting).
ERE_ESTIMATES = {"ere_unsold_value", "ere_forecast_year"}


def joulo_device(entry: HAFrankConfigEntry) -> DeviceInfo:
    return DeviceInfo(
        identifiers={(DOMAIN, f"{entry.entry_id}_joulo")},
        name="Joulo ERE's",
        manufacturer="Joulo",
        model="ERE's (via HAFrank)",
        entry_type=DeviceEntryType.SERVICE,
        configuration_url="https://joulo.nl",
    )


class EreSensor(CoordinatorEntity[JouloCoordinator], SensorEntity):
    _attr_has_entity_name = True
    _unrecorded_attributes = frozenset({"months", "quarters"})

    def __init__(self, entry: HAFrankConfigEntry, key: str, unit: str | None, precision: int) -> None:
        super().__init__(entry.runtime_data.joulo)  # type: ignore[arg-type]
        self._key = key
        self._attr_translation_key = key
        self._attr_unique_id = f"{entry.entry_id}_{key}"
        self._attr_device_info = joulo_device(entry)
        self._attr_native_unit_of_measurement = unit
        self._attr_suggested_display_precision = precision
        if unit == CURRENCY_EURO:
            self._attr_device_class = SensorDeviceClass.MONETARY
        if key in ("ere_year", "ere_month"):
            self._attr_state_class = SensorStateClass.TOTAL

    @property
    def native_value(self) -> Any:
        return (self.coordinator.data or {}).get(self._key)

    @property
    def last_reset(self) -> datetime | None:
        if self._key == "ere_year":
            return dt_util.start_of_local_day().replace(month=1, day=1)
        if self._key == "ere_month":
            return dt_util.start_of_local_day().replace(day=1)
        return None

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        d = self.coordinator.data or {}
        attrs: dict[str, Any] = {"hafrank": self._key, "estimate": self._key in ERE_ESTIMATES}
        if self._key == "ere_year":
            attrs.update({"year": d.get("year"), "months": d.get("months"), "quarters": d.get("quarters")})
        if self._key == "ere_paid":
            attrs["ere"] = d.get("ere_paid_count")
        if self._key == "ere_to_receive":
            attrs.update({"payable": d.get("ere_payable"), "reserved": d.get("ere_reserved")})
        if self._key == "ere_forecast_year":
            attrs["confidence"] = d.get("ere_forecast_confidence")
        return attrs


async def async_setup_entry(hass: HomeAssistant, entry: HAFrankConfigEntry, add: AddConfigEntryEntitiesCallback) -> None:
    entities: list[Entity] = [PriceSensor(entry, d) for d in PRICE_SENSORS]
    live = entry.runtime_data.live
    if live:
        for period in ("today",):
            for key, unit, fn in LIVE_SENSORS:
                kind = (
                    "gas"
                    if key.startswith("gas")
                    else "export"
                    if key.startswith("export")
                    else "import"
                    if key.startswith("import")
                    else None
                )
                if kind and kind not in live.sensors:
                    continue
                entities.append(LiveSensor(entry, period, key, unit, fn))
    if entry.runtime_data.account:
        entities += [AccountSensor(entry, k, u) for k, u in ACCOUNT_SENSORS]
    if entry.runtime_data.joulo:
        entities += [EreSensor(entry, k, u, p) for k, u, p in ERE_SENSORS]
    _remove_old_p1_sensors(hass, entry, {e.unique_id for e in entities})
    add(entities)


def _remove_old_p1_sensors(hass: HomeAssistant, entry: HAFrankConfigEntry, keep: set[str | None]) -> None:
    """P1-sensoren voor gisteren en deze maand bestaan niet meer (die cijfers komen nu van Frank),
    en zonder P1-meter ook die van vandaag niet. Haal ze uit het entiteitenregister."""
    registry = er.async_get(hass)
    for ent in er.async_entries_for_config_entry(registry, entry.entry_id):
        if ent.domain == "sensor" and ent.unique_id.startswith(f"{entry.entry_id}_live_") and ent.unique_id not in keep:
            registry.async_remove(ent.entity_id)
