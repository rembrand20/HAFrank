"""Diagnose: wat Frank precies teruggeeft (zonder tokens of e-mailadres)."""

from __future__ import annotations

from typing import Any

from homeassistant.components.diagnostics import async_redact_data
from homeassistant.core import HomeAssistant

from . import HAFrankConfigEntry
from .const import CONF_AUTH_TOKEN, CONF_REFRESH_TOKEN, CONF_SITE_REFERENCE

REDACT = {CONF_AUTH_TOKEN, CONF_REFRESH_TOKEN, "joulo_token", "email", CONF_SITE_REFERENCE, "reference", "addressFormatted", "site_address"}


async def async_get_config_entry_diagnostics(hass: HomeAssistant, entry: HAFrankConfigEntry) -> dict[str, Any]:
    data = entry.runtime_data
    out: dict[str, Any] = {
        "entry": async_redact_data(dict(entry.data), REDACT),
        "options": async_redact_data(dict(entry.options), REDACT),
    }
    if data.account:
        out["account_raw"] = async_redact_data(data.account.last_raw or {}, REDACT)
        out["account_parsed"] = {k: v for k, v in (data.account.data or {}).items() if k != "yesterday_hours"}
        out["month_history"] = data.account.history
        out["day_history"] = data.account.days
        out["usage_per_day"] = data.account.usage
        out["month_insights"] = data.account.insights
        out["day_probe"] = data.account.day_probe
        manual = entry.options.get("manual_months") or {}
        out["manual_vs_frank"] = {
            k: {"handmatig": v, "frank": (data.account.insights.get(k) or {}).get("difference")} for k, v in manual.items()
        }
    if data.joulo:
        out["joulo_raw"] = data.joulo.last_raw
        out["joulo_parsed"] = data.joulo.data
    if data.live:
        out["live"] = {
            "day": data.live.day,
            "today": data.live.today.as_dict(),
            "sensors": data.live.sensors,
        }
    return out
