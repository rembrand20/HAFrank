"""Instelscherm voor HAFrank."""

from __future__ import annotations

from collections.abc import Mapping
from datetime import date
from typing import Any

import voluptuous as vol
from homeassistant.config_entries import ConfigEntry, ConfigFlow, ConfigFlowResult, OptionsFlow
from homeassistant.const import CONF_EMAIL, CONF_PASSWORD
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers import selector
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.util import dt as dt_util

from .api import FrankApi, FrankAuthError, FrankError, Tokens
from .calc import contract_year, month_key, months_between
from .const import (
    CONF_AUTH_TOKEN,
    CONF_CONTRACT_START,
    CONF_EXPORT_SENSOR,
    CONF_FEED_IN_MARKUP,
    CONF_FEED_IN_MODE,
    CONF_GAS_SENSOR,
    CONF_IMPORT_SENSOR,
    CONF_JOULO_TOKEN,
    CONF_MANUAL_MONTHS,
    CONF_REFRESH_TOKEN,
    CONF_SITE_ADDRESS,
    CONF_SITE_REFERENCE,
    DOMAIN,
    FEED_IN_AUTO,
    FEED_IN_MODES,
)
from .joulo import JouloApi, JouloAuthError, JouloError

_PASSWORD = selector.TextSelector(selector.TextSelectorConfig(type=selector.TextSelectorType.PASSWORD))

# Achtervoegsels van de unique_id's van de HomeWizard P1-integratie.
HOMEWIZARD_HINTS = {
    CONF_IMPORT_SENSOR: "total_power_import_kwh",
    CONF_EXPORT_SENSOR: "total_power_export_kwh",
    CONF_GAS_SENSOR: "total_gas_m3",
}


def homewizard_defaults(hass: HomeAssistant) -> dict[str, str]:
    """Zoek de tellerstand-sensoren van een HomeWizard P1-meter."""
    found: dict[str, str] = {}
    for ent in er.async_get(hass).entities.values():
        if ent.platform != "homewizard" or ent.disabled:
            continue
        for key, suffix in HOMEWIZARD_HINTS.items():
            if key not in found and ent.unique_id.endswith(suffix):
                found[key] = ent.entity_id
    return found


def meter_schema(hass: HomeAssistant, current: Mapping[str, Any]) -> vol.Schema:
    defaults = {**homewizard_defaults(hass), **{k: v for k, v in current.items() if v}}
    energy = selector.EntitySelector(selector.EntitySelectorConfig(domain="sensor", device_class="energy"))
    gas = selector.EntitySelector(selector.EntitySelectorConfig(domain="sensor", device_class="gas"))

    def opt(key: str) -> vol.Optional:
        return vol.Optional(key, description={"suggested_value": defaults.get(key)})

    return vol.Schema(
        {
            opt(CONF_IMPORT_SENSOR): energy,
            opt(CONF_EXPORT_SENSOR): energy,
            opt(CONF_GAS_SENSOR): gas,
            vol.Required(CONF_FEED_IN_MODE, default=current.get(CONF_FEED_IN_MODE, FEED_IN_AUTO)): selector.SelectSelector(
                selector.SelectSelectorConfig(options=FEED_IN_MODES, translation_key="feed_in_mode", mode=selector.SelectSelectorMode.LIST)
            ),
            vol.Required(CONF_FEED_IN_MARKUP, default=current.get(CONF_FEED_IN_MARKUP, 0.0)): selector.NumberSelector(
                selector.NumberSelectorConfig(
                    min=-0.5, max=0.5, step=0.001, unit_of_measurement="€/kWh", mode=selector.NumberSelectorMode.BOX
                )
            ),
        }
    )


class HAFrankConfigFlow(ConfigFlow, domain=DOMAIN):
    VERSION = 1

    def __init__(self) -> None:
        self._data: dict[str, Any] = {}
        self._sites: dict[str, str] = {}
        self._api: FrankApi | None = None

    @staticmethod
    @callback
    def async_get_options_flow(entry: ConfigEntry) -> OptionsFlow:
        return HAFrankOptionsFlow()

    async def async_step_user(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        return self.async_show_menu(step_id="user", menu_options=["login", "prices_only"])

    async def async_step_prices_only(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        await self.async_set_unique_id("prices_only")
        self._abort_if_unique_id_configured()
        return await self.async_step_meters()

    async def async_step_login(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        errors: dict[str, str] = {}
        if user_input is not None:
            self._api = FrankApi(async_get_clientsession(self.hass))
            try:
                tokens = await self._api.login(user_input[CONF_EMAIL], user_input[CONF_PASSWORD])
                sites = await self._api.sites()
            except FrankAuthError:
                errors["base"] = "invalid_auth"
            except FrankError:
                errors["base"] = "cannot_connect"
            else:
                self._data = {CONF_EMAIL: user_input[CONF_EMAIL], CONF_AUTH_TOKEN: tokens.auth, CONF_REFRESH_TOKEN: tokens.refresh}
                self._sites = {
                    s["reference"]: (s.get("address") or {}).get("addressFormatted") or s["reference"] for s in sites if s.get("reference")
                }
                if not self._sites:
                    errors["base"] = "no_sites"
                elif len(self._sites) == 1:
                    return await self._select_site(next(iter(self._sites)))
                else:
                    return await self.async_step_site()
        return self.async_show_form(
            step_id="login",
            data_schema=vol.Schema(
                {
                    vol.Required(CONF_EMAIL, default=(user_input or {}).get(CONF_EMAIL, "")): selector.TextSelector(
                        selector.TextSelectorConfig(type=selector.TextSelectorType.EMAIL, autocomplete="username")
                    ),
                    vol.Required(CONF_PASSWORD): selector.TextSelector(
                        selector.TextSelectorConfig(type=selector.TextSelectorType.PASSWORD, autocomplete="current-password")
                    ),
                }
            ),
            errors=errors,
        )

    async def async_step_site(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        if user_input is not None:
            return await self._select_site(user_input[CONF_SITE_REFERENCE])
        return self.async_show_form(
            step_id="site",
            data_schema=vol.Schema(
                {
                    vol.Required(CONF_SITE_REFERENCE): selector.SelectSelector(
                        selector.SelectSelectorConfig(options=[selector.SelectOptionDict(value=k, label=v) for k, v in self._sites.items()])
                    )
                }
            ),
        )

    async def _select_site(self, reference: str) -> ConfigFlowResult:
        await self.async_set_unique_id(reference)
        self._abort_if_unique_id_configured()
        self._data[CONF_SITE_REFERENCE] = reference
        self._data[CONF_SITE_ADDRESS] = self._sites.get(reference, reference)
        return await self.async_step_meters()

    async def async_step_meters(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        if user_input is not None:
            title = f"Frank Energie – {self._data[CONF_SITE_ADDRESS]}" if CONF_SITE_ADDRESS in self._data else "Frank Energie prijzen"
            return self.async_create_entry(title=title, data=self._data, options=user_input)
        return self.async_show_form(step_id="meters", data_schema=meter_schema(self.hass, {}))

    async def async_step_reauth(self, entry_data: Mapping[str, Any]) -> ConfigFlowResult:
        return await self.async_step_reauth_confirm()

    async def async_step_reauth_confirm(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        entry = self._get_reauth_entry()
        errors: dict[str, str] = {}
        if user_input is not None:
            api = FrankApi(async_get_clientsession(self.hass))
            try:
                tokens: Tokens = await api.login(entry.data[CONF_EMAIL], user_input[CONF_PASSWORD])
            except FrankAuthError:
                errors["base"] = "invalid_auth"
            except FrankError:
                errors["base"] = "cannot_connect"
            else:
                return self.async_update_reload_and_abort(
                    entry, data_updates={CONF_AUTH_TOKEN: tokens.auth, CONF_REFRESH_TOKEN: tokens.refresh}
                )
        return self.async_show_form(
            step_id="reauth_confirm",
            data_schema=vol.Schema(
                {vol.Required(CONF_PASSWORD): selector.TextSelector(selector.TextSelectorConfig(type=selector.TextSelectorType.PASSWORD))}
            ),
            description_placeholders={"email": entry.data.get(CONF_EMAIL, "")},
            errors=errors,
        )


class HAFrankOptionsFlow(OptionsFlow):
    def __init__(self) -> None:
        self._start: date | None = None

    async def async_step_init(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        if CONF_SITE_REFERENCE not in self.config_entry.data:
            return self.async_show_menu(step_id="init", menu_options=["meters", "joulo"])
        return self.async_show_menu(step_id="init", menu_options=["meters", "contract", "joulo"])

    async def async_step_joulo(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        """Joulo-token voor de ERE's. Leeg = Joulo uit."""
        errors: dict[str, str] = {}
        if user_input is not None:
            token = (user_input.get(CONF_JOULO_TOKEN) or "").strip()
            if not token:
                return self._save({CONF_JOULO_TOKEN: None})
            try:
                await JouloApi(async_get_clientsession(self.hass), token).ere_position(dt_util.now().year)
            except JouloAuthError:
                errors["base"] = "joulo_auth"
            except JouloError:
                errors["base"] = "joulo_connect"
            else:
                return self._save({CONF_JOULO_TOKEN: token})
        has_token = bool(self.config_entry.options.get(CONF_JOULO_TOKEN))
        return self.async_show_form(
            step_id="joulo",
            data_schema=vol.Schema({vol.Optional(CONF_JOULO_TOKEN): _PASSWORD}),
            errors=errors,
            description_placeholders={"status": "Er is al een token ingesteld." if has_token else "Nog geen token ingesteld."},
        )

    def _save(self, changes: dict[str, Any]) -> ConfigFlowResult:
        return self.async_create_entry(data={**self.config_entry.options, **changes})

    async def async_step_meters(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        if user_input is not None:
            # Lege velden weghalen, zodat een sensor ook uitgezet kan worden.
            cleared = {k: user_input.get(k) for k in (CONF_IMPORT_SENSOR, CONF_EXPORT_SENSOR, CONF_GAS_SENSOR)}
            return self._save({**user_input, **cleared})
        return self.async_show_form(step_id="meters", data_schema=meter_schema(self.hass, self.config_entry.options))

    def _account_data(self) -> dict[str, Any]:
        runtime = getattr(self.config_entry, "runtime_data", None)
        account = runtime.account if runtime else None
        return (account.data if account else None) or {}

    async def async_step_contract(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        """Start van het contractjaar. Standaard de leverdatum die Frank doorgeeft."""
        if user_input is not None:
            self._start = date.fromisoformat(user_input[CONF_CONTRACT_START])
            return await self.async_step_months()
        api_start = self._account_data().get("contract_start_api")
        current = self.config_entry.options.get(CONF_CONTRACT_START) or (str(api_start)[:10] if api_start else None)
        return self.async_show_form(
            step_id="contract",
            data_schema=vol.Schema({vol.Required(CONF_CONTRACT_START, description={"suggested_value": current}): selector.DateSelector()}),
            description_placeholders={"api_start": str(api_start)[:10] if api_start else "onbekend"},
        )

    async def async_step_months(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        """Verschil per maand uit de Frank-app, voor maanden van vóór HAFrank."""
        assert self._start is not None
        today = dt_util.now().date()
        begin, _end = contract_year(self._start, today)
        current = month_key(today)
        months = [m for m in months_between(begin, _end) if m < current]
        manual: dict[str, float] = dict(self.config_entry.options.get(CONF_MANUAL_MONTHS) or {})
        if user_input is not None:
            manual = {m: float(user_input[m]) for m in months if user_input.get(m) is not None}
            api_start = self._account_data().get("contract_start_api")
            start = self._start.isoformat()
            # Alleen bewaren als het afwijkt van wat Frank zelf doorgeeft.
            override = None if api_start and str(api_start)[:10] == start else start
            return self._save({CONF_CONTRACT_START: override, CONF_MANUAL_MONTHS: manual})
        money = selector.NumberSelector(
            selector.NumberSelectorConfig(min=-5000, max=5000, step=0.01, unit_of_measurement="€", mode=selector.NumberSelectorMode.BOX)
        )
        schema = vol.Schema({vol.Optional(m, description={"suggested_value": manual.get(m)}): money for m in months})
        return self.async_show_form(
            step_id="months",
            data_schema=schema,
            description_placeholders={"start": begin.isoformat(), "end": _end.isoformat()},
        )
