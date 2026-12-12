"""Instelscherm voor HAFrank."""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

import voluptuous as vol
from homeassistant.config_entries import ConfigEntry, ConfigFlow, ConfigFlowResult, OptionsFlow
from homeassistant.const import CONF_EMAIL, CONF_PASSWORD
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers import selector
from homeassistant.helpers.aiohttp_client import async_get_clientsession

from .api import FrankApi, FrankAuthError, FrankError, Tokens
from .const import (
    CONF_AUTH_TOKEN,
    CONF_EXPORT_SENSOR,
    CONF_FEED_IN_MARKUP,
    CONF_FEED_IN_MODE,
    CONF_GAS_SENSOR,
    CONF_IMPORT_SENSOR,
    CONF_REFRESH_TOKEN,
    CONF_SITE_ADDRESS,
    CONF_SITE_REFERENCE,
    DOMAIN,
    FEED_IN_AUTO,
    FEED_IN_MODES,
)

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
    async def async_step_init(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        if user_input is not None:
            return self.async_create_entry(data=user_input)
        return self.async_show_form(step_id="init", data_schema=meter_schema(self.hass, self.config_entry.options))
