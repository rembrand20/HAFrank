"""Joulo: alleen de ERE's uitlezen (emissiereductie-eenheden uit thuisladen).

Documentatie: https://developer.joulo.nl. HAFrank leest alleen; de laadpaal en
laadsessies worden niet gebruikt.
"""

from __future__ import annotations

import logging
from datetime import timedelta
from typing import Any

import aiohttp
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed
from homeassistant.util import dt as dt_util

from .const import DOMAIN, JOULO_URL

_LOGGER = logging.getLogger(__name__)


class JouloError(Exception):
    """Fout bij de Joulo-API."""


class JouloAuthError(JouloError):
    """Token ongeldig of ingetrokken."""


class JouloApi:
    def __init__(self, session: aiohttp.ClientSession, token: str) -> None:
        self._session = session
        self._token = token.strip()

    async def _get(self, path: str, params: dict[str, Any] | None = None) -> dict[str, Any]:
        try:
            async with self._session.get(
                JOULO_URL + path,
                params=params,
                headers={"Authorization": f"Bearer {self._token}"},
                timeout=aiohttp.ClientTimeout(total=30),
            ) as resp:
                if resp.status in (401, 403):
                    raise JouloAuthError(f"Joulo weigert het token (HTTP {resp.status})")
                if resp.status >= 400:
                    raise JouloError(f"Joulo gaf HTTP {resp.status}")
                return await resp.json(content_type=None)
        except aiohttp.ClientError as err:
            raise JouloError(f"Verbinding met Joulo mislukt: {err}") from err
        except TimeoutError as err:
            raise JouloError("Joulo reageert niet") from err

    async def ere_position(self, year: int) -> dict[str, Any]:
        """Uitbetaald, uit te betalen, nog niet verkocht en prognose van een kalenderjaar."""
        return await self._get("ere-position", {"year": year})

    async def energy(self, year: int) -> dict[str, Any]:
        """ERE's per maand van een kalenderjaar."""
        return await self._get("energy", {"from": f"{year}-01", "to": f"{year}-12"})


def _num(value: Any) -> float | None:
    try:
        return None if value is None else float(value)
    except (TypeError, ValueError):
        return None


def parse_ere(position: dict[str, Any], energy: dict[str, Any], month: str) -> dict[str, Any]:
    """Maak van de twee Joulo-antwoorden een platte dict voor de sensoren."""

    def part(key: str, field: str) -> float | None:
        return _num((position.get(key) or {}).get(field))

    months = [
        {"month": m.get("month"), "ere": _num(m.get("ere_credits")), "kwh": _num(m.get("kwh"))}
        for m in energy.get("months") or []
        if m.get("month")
    ]
    this_month = next((m["ere"] for m in months if m["month"] == month), 0.0 if months else None)
    payable, reserved = part("payable", "net_eur"), part("reserved", "net_eur")
    quarters = [
        {
            "quarter": q.get("quarter"),
            "ere": _num(q.get("ere")),
            "sold_ere": _num(q.get("sold_ere")),
            "price_per_ere": _num(q.get("price_per_ere")),
        }
        for q in position.get("quarters") or []
    ]
    year_ere = _num(energy.get("total_ere_credits"))
    if year_ere is None:
        year_ere = _num(position.get("year_ere"))
    return {
        "year": position.get("compliance_year"),
        "ere_year": year_ere,
        "ere_month": this_month,
        "ere_paid": part("paid", "net_eur"),
        "ere_paid_count": part("paid", "ere"),
        "ere_payable": payable,
        "ere_reserved": reserved,
        "ere_to_receive": None if payable is None and reserved is None else round((payable or 0) + (reserved or 0), 2),
        "ere_unsold": part("unsold", "ere"),
        "ere_unsold_value": part("unsold", "forecast_net_eur"),
        "ere_forecast_year": _num(position.get("total_expected_eur")),
        "ere_price": _num(position.get("indicative_price_per_ere")),
        "ere_fee": _num(position.get("effective_fee_pct")),
        "ere_forecast_confidence": position.get("forecast_confidence"),
        "months": months,
        "quarters": quarters,
    }


class JouloCoordinator(DataUpdateCoordinator[dict[str, Any]]):
    """ERE-stand van Joulo, één keer per uur (Joulo werkt zelf hooguit elk kwartier bij)."""

    def __init__(self, hass: HomeAssistant, entry: ConfigEntry, api: JouloApi) -> None:
        super().__init__(hass, _LOGGER, config_entry=entry, name=f"{DOMAIN} joulo", update_interval=timedelta(hours=1))
        self.api = api
        self.last_raw: dict[str, Any] | None = None

    async def _async_update_data(self) -> dict[str, Any]:
        now = dt_util.now()
        try:
            position = await self.api.ere_position(now.year)
            energy = await self.api.energy(now.year)
        except JouloAuthError as err:
            # Geen herauthenticatie-scherm: Joulo is optioneel. Fout tonen, Frank blijft werken.
            raise UpdateFailed(f"{err}. Vul een nieuw token in via Configureren → Joulo.") from err
        except JouloError as err:
            raise UpdateFailed(str(err)) from err
        self.last_raw = {"ere_position": position, "energy": energy}
        return parse_ere(position, energy, now.strftime("%Y-%m"))
