"""Binaire sensor: is stroom nu goedkoop (goedkoopste kwart van de dag)?"""

from __future__ import annotations

from homeassistant.components.binary_sensor import BinarySensorEntity
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback
from homeassistant.helpers.update_coordinator import CoordinatorEntity
from homeassistant.util import dt as dt_util

from . import HAFrankConfigEntry
from .calc import level, price_at
from .coordinator import PriceCoordinator
from .sensor import device


class CheapNow(CoordinatorEntity[PriceCoordinator], BinarySensorEntity):
    _attr_has_entity_name = True
    _attr_translation_key = "cheap_now"

    def __init__(self, entry: HAFrankConfigEntry) -> None:
        super().__init__(entry.runtime_data.prices)
        self._attr_unique_id = f"{entry.entry_id}_cheap_now"
        self._attr_device_info = device(entry)
        self._attr_extra_state_attributes = {"hafrank": "cheap_now"}

    @property
    def is_on(self) -> bool | None:
        prices = self.coordinator.data.today.electricity
        p = price_at(prices, dt_util.now())
        return None if p is None else level(prices, p) == "goedkoop"


async def async_setup_entry(hass: HomeAssistant, entry: HAFrankConfigEntry, add: AddConfigEntryEntitiesCallback) -> None:
    add([CheapNow(entry)])
