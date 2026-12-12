"""Coordinators: prijzen (openbaar) en accountgegevens (ingelogd)."""

from __future__ import annotations

import logging
from dataclasses import dataclass
from datetime import date, timedelta
from typing import Any

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import ConfigEntryAuthFailed
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed
from homeassistant.util import dt as dt_util

from .api import DayPrices, FrankApi, FrankAuthError, FrankError
from .const import CONF_AUTH_TOKEN, CONF_REFRESH_TOKEN, CONF_SITE_REFERENCE, DOMAIN, TOMORROW_PUBLISH_HOUR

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
    """Voorschot, maandoverzicht, verbruik van gisteren en facturen. Elk uur."""

    def __init__(self, hass: HomeAssistant, entry: ConfigEntry, api: FrankApi) -> None:
        super().__init__(hass, _LOGGER, config_entry=entry, name=f"{DOMAIN} account", update_interval=timedelta(hours=1))
        self.api = api
        self.entry = entry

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
        return parse_account(raw)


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

    return {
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
