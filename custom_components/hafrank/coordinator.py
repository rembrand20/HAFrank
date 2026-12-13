"""Coordinators: prijzen (openbaar) en accountgegevens (ingelogd)."""

from __future__ import annotations

import logging
from dataclasses import dataclass
from datetime import date, timedelta
from typing import Any

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import ConfigEntryAuthFailed
from homeassistant.helpers.storage import Store
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed
from homeassistant.util import dt as dt_util

from .api import DayPrices, FrankApi, FrankAuthError, FrankError
from .calc import add_energy_tax, contract_year, feed_in_mode_for, month_forecast, month_key, year_summary
from .const import (
    CONF_AUTH_TOKEN,
    CONF_CONTRACT_START,
    CONF_FEED_IN_MODE,
    CONF_MANUAL_MONTHS,
    CONF_REFRESH_TOKEN,
    CONF_SITE_REFERENCE,
    DOMAIN,
    FEED_IN_AUTO,
    FEED_IN_NETTING,
    TOMORROW_PUBLISH_HOUR,
)

_LOGGER = logging.getLogger(__name__)


@dataclass
class PriceData:
    today: DayPrices
    tomorrow: DayPrices | None


class PriceCoordinator(DataUpdateCoordinator[PriceData]):
    """Haalt kwartierprijzen op. Vandaag één keer, morgen vanaf ±13:00 tot ze er zijn."""

    def __init__(self, hass: HomeAssistant, entry: ConfigEntry, api: FrankApi) -> None:
        super().__init__(hass, _LOGGER, config_entry=entry, name=f"{DOMAIN} prijzen", update_interval=timedelta(minutes=15))
        self.api = api
        self._cache: dict[date, DayPrices] = {}

    async def _async_update_data(self) -> PriceData:
        now = dt_util.now()
        today = now.date()
        tomorrow = today + timedelta(days=1)
        self._cache = {d: p for d, p in self._cache.items() if d >= today}
        try:
            if today not in self._cache:
                prices = await self.api.prices(today)
                if prices is None:
                    raise UpdateFailed("Frank heeft nog geen prijzen voor vandaag")
                self._cache[today] = prices
            if tomorrow not in self._cache and now.hour >= TOMORROW_PUBLISH_HOUR:
                prices = await self.api.prices(tomorrow)
                if prices is not None:
                    self._cache[tomorrow] = prices
        except FrankError as err:
            if today in self._cache:
                _LOGGER.debug("Prijzen van morgen ophalen mislukt: %s", err)
            else:
                raise UpdateFailed(str(err)) from err
        return PriceData(self._cache[today], self._cache.get(tomorrow))


class AccountCoordinator(DataUpdateCoordinator[dict[str, Any]]):
    """Maandoverzicht, verbruik van gisteren, facturen en het contractjaar. Elk uur."""

    def __init__(self, hass: HomeAssistant, entry: ConfigEntry, api: FrankApi, prices: PriceCoordinator) -> None:
        super().__init__(hass, _LOGGER, config_entry=entry, name=f"{DOMAIN} account", update_interval=timedelta(hours=1))
        self.api = api
        self.entry = entry
        # Frank geeft alleen de lopende maand; eerdere maanden onthouden we zelf.
        self._store: Store[dict[str, Any]] = Store(hass, 1, f"hafrank.{entry.entry_id}.months")
        self.history: dict[str, dict[str, Any]] = {}
        # Frank geeft per dag geen 'verwacht'; we onthouden de maandstand per meterstanddag
        # en rekenen het dagverschil uit het verschil met de dag ervoor.
        self._day_store: Store[dict[str, Any]] = Store(hass, 1, f"hafrank.{entry.entry_id}.days")
        self.days: dict[str, dict[str, Any]] = {}
        self.last_raw: dict[str, Any] | None = None
        self.prices = prices

    async def _async_setup(self) -> None:
        self.history = (await self._store.async_load() or {}).get("months", {})
        self.days = (await self._day_store.async_load() or {}).get("days", {})

    async def _fetch(self) -> dict[str, Any]:
        yesterday = dt_util.now().date() - timedelta(days=1)
        return await self.api.account(self.entry.data[CONF_SITE_REFERENCE], yesterday)

    async def _async_update_data(self) -> dict[str, Any]:
        try:
            try:
                raw = await self._fetch()
            except FrankAuthError:
                tokens = await self.api.renew()
                self.hass.config_entries.async_update_entry(
                    self.entry,
                    data={**self.entry.data, CONF_AUTH_TOKEN: tokens.auth, CONF_REFRESH_TOKEN: tokens.refresh},
                )
                raw = await self._fetch()
        except FrankAuthError as err:
            raise ConfigEntryAuthFailed(str(err)) from err
        except FrankError as err:
            raise UpdateFailed(str(err)) from err
        self.last_raw = raw
        data = parse_account(raw)
        self._energy_tax(data)
        if remember_month(self.history, data):
            self._store.async_delay_save(lambda: {"months": self.history}, 10)
        if remember_day(self.days, data):
            self._day_store.async_delay_save(lambda: {"days": self.days}, 10)
        data.update(day_summary(self.days, _date(data.get("last_meter_reading"))))
        data["contract_start_api"] = _site_start(raw, self.entry.data[CONF_SITE_REFERENCE])
        data["year"] = self.year(data)
        return data

    def _energy_tax(self, data: dict[str, Any]) -> None:
        """Energiebelasting per kWh en m³ uit de prijzen (zelfde tarief het hele jaar;
        op 1 januari kan 'gisteren' daardoor een paar cent afwijken)."""
        prices = self.prices.data.today if self.prices.data else None
        tax_kwh = prices.electricity[0].energy_tax if prices and prices.electricity else None
        tax_m3 = prices.gas[0].energy_tax if prices and prices.gas else None
        yesterday = dt_util.now().date() - timedelta(days=1)
        mode = self.entry.options.get(CONF_FEED_IN_MODE, FEED_IN_AUTO)
        add_energy_tax(data, tax_kwh, tax_m3, feed_in_mode_for(mode, yesterday) == FEED_IN_NETTING)

    def year(self, data: dict[str, Any]) -> dict[str, Any] | None:
        """Overzicht van het contractjaar, of None als de startdatum onbekend is."""
        opts = self.entry.options
        start = _date(opts.get(CONF_CONTRACT_START)) or _date(data.get("contract_start_api"))
        if start is None:
            return None
        today = dt_util.now().date()
        begin, end = contract_year(start, today)
        reading = _date(data.get("last_meter_reading"))
        current = month_key(reading or today)
        manual = {k: float(v) for k, v in (opts.get(CONF_MANUAL_MONTHS) or {}).items() if v is not None}
        summary = year_summary(begin, end, current, self.history, manual, data.get("month_forecast"), data.get("termijnen"))
        summary["start_source"] = "handmatig" if _date(opts.get(CONF_CONTRACT_START)) else "frank"
        return summary


def _date(value: Any) -> date | None:
    if not value:
        return None
    try:
        return date.fromisoformat(str(value)[:10])
    except ValueError:
        return None


def _site_start(raw: dict[str, Any], reference: str) -> str | None:
    for site in raw.get("userSites") or []:
        if site.get("reference") == reference:
            return site.get("deliveryStartDate")
    return None


def remember_month(history: dict[str, dict[str, Any]], data: dict[str, Any]) -> bool:
    """Bewaar het verschil van de maand van de laatste meterstand.
    Zodra er een nieuwere maand is, ligt de vorige vast. Geeft True bij een wijziging."""
    reading = _date(data.get("last_meter_reading"))
    if reading is None or data.get("month_difference") is None:
        return False
    key = month_key(reading)
    last_day = (reading + timedelta(days=1)).month != reading.month
    rec = {
        "difference": round(data["month_difference"], 2),
        "expected": data.get("expected_costs_until_reading"),
        "actual": data.get("actual_costs_until_reading"),
        "until": reading.isoformat(),
        "final": last_day,
    }
    changed = history.get(key) != rec
    if history.get(key, {}).get("final") and not last_day:
        return False  # een afgesloten maand niet overschrijven met een oudere stand
    history[key] = rec
    for k, old in history.items():
        if k < key and not old.get("final"):
            old["final"] = True
            changed = True
    return changed


DAYS_KEPT = 70


def remember_day(days: dict[str, dict[str, Any]], data: dict[str, Any]) -> bool:
    """Bewaar Werkelijk en Verwacht t/m de laatste meterstand, per meterstanddag."""
    reading = _date(data.get("last_meter_reading"))
    actual, expected = data.get("actual_costs_until_reading"), data.get("expected_costs_until_reading")
    if reading is None or actual is None or expected is None:
        return False
    rec = {"actual": round(actual, 2), "expected": round(expected, 2)}
    key = reading.isoformat()
    changed = days.get(key) != rec
    days[key] = rec
    oldest = (reading - timedelta(days=DAYS_KEPT)).isoformat()
    for k in [k for k in days if k < oldest]:
        del days[k]
        changed = True
    return changed


def day_summary(days: dict[str, dict[str, Any]], reading: date | None) -> dict[str, Any]:
    """Verwacht, werkelijk en verschil van de dag van de laatste meterstand, zoals in de Frank-app.
    Op de 1e van de maand is dat de maandstand zelf; anders de stand min die van de dag ervoor."""
    empty = {"day_date": reading.isoformat() if reading else None, "day_expected": None, "day_actual": None, "day_difference": None}
    if reading is None or reading.isoformat() not in days:
        return empty
    cur = days[reading.isoformat()]
    if reading.day == 1:
        prev = {"actual": 0.0, "expected": 0.0}
    else:
        prev = days.get((reading - timedelta(days=1)).isoformat())
        if prev is None:
            return empty  # de dag ervoor hebben we niet gezien (net geïnstalleerd of HA stond uit)
    actual = round(cur["actual"] - prev["actual"], 2)
    expected = round(cur["expected"] - prev["expected"], 2)
    return {**empty, "day_expected": expected, "day_actual": actual, "day_difference": round(actual - expected, 2)}


def _num(value: Any) -> float | None:
    try:
        return None if value is None else float(value)
    except (TypeError, ValueError):
        return None


def parse_account(raw: dict[str, Any]) -> dict[str, Any]:
    """Maak van het API-antwoord een platte dict voor de sensoren."""
    me = raw.get("me") or {}
    ms = raw.get("monthSummary") or {}
    usage = raw.get("periodUsageAndCosts") or {}
    inv = raw.get("invoices") or {}

    def part(key: str) -> tuple[float | None, float | None]:
        p = usage.get(key) or {}
        return _num(p.get("usageTotal")), _num(p.get("costsTotal"))

    def hours(key: str) -> list[dict[str, Any]]:
        """Verbruik per uur zoals Frank het heeft; ontbrekende uren zijn nog niet binnen."""
        items = (usage.get(key) or {}).get("items") or []
        return [{"from": i.get("from"), "usage": _num(i.get("usage")), "costs": _num(i.get("costs"))} for i in items]

    imp_kwh, imp_cost = part("electricity")
    exp_kwh, exp_cost = part("feedIn")
    gas_m3, gas_cost = part("gas")
    # Frank geeft teruglevering als (negatieve) kosten; wij tonen opbrengst positief.
    exp_rev = abs(exp_cost) if exp_cost is not None else None

    advance = _num(me.get("advancedPaymentAmount"))
    expected = _num(ms.get("expectedCosts"))
    # Zoals in de Frank-app: verschil = werkelijk − verwacht, t/m de laatste meterstand.
    # Negatief = je hebt te veel betaald en krijgt het terug (verrekend twee maanden later).
    actual = _num(ms.get("actualCostsUntilLastMeterReadingDate"))
    expected_until = _num(ms.get("expectedCostsUntilLastMeterReadingDate"))
    difference = actual - expected_until if actual is not None and expected_until is not None else None

    yesterday_net = None
    if imp_cost is not None:
        yesterday_net = (exp_rev or 0.0) - imp_cost - (gas_cost or 0.0)

    def invoice(key: str) -> tuple[float | None, str | None]:
        i = inv.get(key) or {}
        return _num(i.get("totalAmount")), i.get("periodDescription")

    prev_amount, prev_desc = invoice("previousPeriodInvoice")
    cur_amount, cur_desc = invoice("currentPeriodInvoice")

    termijnen: dict[str, float] = {}
    for i in inv.get("allInvoices") or []:
        start, amount = str(i.get("startDate") or "")[:7], _num(i.get("totalAmount"))
        if len(start) == 7 and amount is not None:
            termijnen[start] = round(termijnen.get(start, 0.0) + amount, 2)

    imp_hours = hours("electricity")
    with_data = sum(1 for h in imp_hours if h["usage"] is not None)

    return {
        "yesterday_hours": imp_hours,
        "yesterday_hours_with_data": with_data,
        "yesterday_complete": with_data >= 23,  # 23 bij de overgang naar zomertijd
        "yesterday_hours_sum": round(sum(h["usage"] or 0.0 for h in imp_hours), 3) if imp_hours else None,
        "yesterday_export_hours": hours("feedIn"),
        "day_completeness": ms.get("meterReadingDayCompleteness"),
        "termijnen": termijnen,
        "month_forecast": month_forecast(actual, expected_until, expected),
        "advance_payment": advance,
        "expected_costs_month": expected,
        "actual_costs_until_reading": actual,
        "expected_costs_until_reading": expected_until,
        "last_meter_reading": ms.get("lastMeterReadingDate"),
        "month_difference": difference,
        "yesterday_import_kwh": imp_kwh,
        "yesterday_import_cost": imp_cost,
        "yesterday_export_kwh": exp_kwh,
        "yesterday_export_revenue": exp_rev,
        "yesterday_gas_m3": gas_m3,
        "yesterday_gas_cost": gas_cost,
        "yesterday_net": yesterday_net,
        "previous_invoice": prev_amount,
        "previous_invoice_period": prev_desc,
        "current_invoice": cur_amount,
        "current_invoice_period": cur_desc,
    }
