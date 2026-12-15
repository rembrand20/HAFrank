"""HAFrank: Frank Energie kwartierprijzen en saldo in Home Assistant."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

from homeassistant.components.frontend import add_extra_js_url
from homeassistant.components.http import StaticPathConfig
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import Platform
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.event import async_track_time_change

from .api import FrankApi, Tokens
from .const import (
    CONF_AUTH_TOKEN,
    CONF_EXPORT_SENSOR,
    CONF_FEED_IN_MARKUP,
    CONF_FEED_IN_MODE,
    CONF_GAS_SENSOR,
    CONF_IMPORT_SENSOR,
    CONF_JOULO_TOKEN,
    CONF_REFRESH_TOKEN,
    DOMAIN,
    FEED_IN_AUTO,
    FRONTEND_URL,
)
from .coordinator import AccountCoordinator, PriceCoordinator
from .joulo import JouloApi, JouloCoordinator
from .live import LiveTracker

PLATFORMS = [Platform.SENSOR, Platform.BINARY_SENSOR]


@dataclass
class HAFrankData:
    prices: PriceCoordinator
    account: AccountCoordinator | None
    live: LiveTracker | None
    options: dict
    joulo: JouloCoordinator | None = None


type HAFrankConfigEntry = ConfigEntry[HAFrankData]


async def _register_card(hass: HomeAssistant) -> None:
    """Lever de dashboardkaart mee, zodat je geen aparte resource hoeft toe te voegen."""
    if hass.data.get(f"{DOMAIN}_card"):
        return
    hass.data[f"{DOMAIN}_card"] = True
    path = Path(__file__).parent / "frontend" / "hafrank-card.js"
    await hass.http.async_register_static_paths([StaticPathConfig(FRONTEND_URL, str(path), True)])
    version = (Path(__file__).parent / "manifest.json").stat().st_mtime_ns
    add_extra_js_url(hass, f"{FRONTEND_URL}?v={version}")


def _opt(entry: ConfigEntry, key: str, default=None):
    return entry.options.get(key, entry.data.get(key, default))


async def async_setup_entry(hass: HomeAssistant, entry: HAFrankConfigEntry) -> bool:
    session = async_get_clientsession(hass)
    tokens = None
    if entry.data.get(CONF_AUTH_TOKEN):
        tokens = Tokens(entry.data[CONF_AUTH_TOKEN], entry.data[CONF_REFRESH_TOKEN])
    api = FrankApi(session, tokens)

    prices = PriceCoordinator(hass, entry, api)
    await prices.async_config_entry_first_refresh()

    account = None
    if tokens:
        account = AccountCoordinator(hass, entry, api, prices)
        await account.async_config_entry_first_refresh()

    live = None
    if _opt(entry, CONF_IMPORT_SENSOR) or _opt(entry, CONF_EXPORT_SENSOR) or _opt(entry, CONF_GAS_SENSOR):
        live = LiveTracker(
            hass,
            entry.entry_id,
            prices,
            _opt(entry, CONF_IMPORT_SENSOR),
            _opt(entry, CONF_EXPORT_SENSOR),
            _opt(entry, CONF_GAS_SENSOR),
            _opt(entry, CONF_FEED_IN_MODE, FEED_IN_AUTO),
            float(_opt(entry, CONF_FEED_IN_MARKUP, 0.0) or 0.0),
        )
        await live.async_start()

    joulo = None
    if token := entry.options.get(CONF_JOULO_TOKEN):
        joulo = JouloCoordinator(hass, entry, JouloApi(session, token))
        # Geen first_refresh: als Joulo even niet werkt, moet de rest van HAFrank gewoon starten.
        await joulo.async_refresh()

    entry.runtime_data = HAFrankData(prices, account, live, dict(entry.options), joulo)

    @callback
    def _quarter(now: datetime) -> None:
        # Nieuw kwartier: sensoren tonen de nieuwe prijs, zonder extra API-aanroep.
        prices.async_update_listeners()

    @callback
    def _midnight(now: datetime) -> None:
        hass.async_create_task(prices.async_request_refresh())

    entry.async_on_unload(async_track_time_change(hass, _quarter, minute=[0, 15, 30, 45], second=1))
    entry.async_on_unload(async_track_time_change(hass, _midnight, hour=0, minute=0, second=5))
    entry.async_on_unload(entry.add_update_listener(_reload))

    await _register_card(hass)
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    return True


async def _reload(hass: HomeAssistant, entry: HAFrankConfigEntry) -> None:
    # Alleen herladen als de opties veranderen, niet bij een vernieuwd token.
    if dict(entry.options) == entry.runtime_data.options:
        return
    await hass.config_entries.async_reload(entry.entry_id)


async def async_unload_entry(hass: HomeAssistant, entry: HAFrankConfigEntry) -> bool:
    ok = await hass.config_entries.async_unload_platforms(entry, PLATFORMS)
    if ok and entry.runtime_data.live:
        await entry.runtime_data.live.async_stop()
    return ok
