"""Instelscherm, opstarten, sensoren en live saldo, met een nagebootste Frank-API."""

from __future__ import annotations

from datetime import datetime
from typing import Any

import pytest
from freezegun.api import FrozenDateTimeFactory
from homeassistant import config_entries
from homeassistant.core import HomeAssistant
from homeassistant.data_entry_flow import FlowResultType
from homeassistant.helpers import entity_registry as er
from pytest_homeassistant_custom_component.common import async_fire_time_changed
from pytest_homeassistant_custom_component.test_util.aiohttp import AiohttpClientMocker, AiohttpClientMockResponse

from custom_components.hafrank.const import API_URL, DOMAIN

NOW = "2026-12-12 08:50:00+00:00"  # 09:50 in Nederland

ACCOUNT = {
    "me": {"advancedPaymentAmount": 120.0},
    "monthSummary": {
        # Getallen uit de Frank-app, t/m 11 december 2026.
        "actualCostsUntilLastMeterReadingDate": 166.74,
        "expectedCostsUntilLastMeterReadingDate": 239.71,
        "expectedCosts": 636.45,
        "lastMeterReadingDate": "2026-12-11",
        "gasExcluded": False,
    },
    "periodUsageAndCosts": {
        # Frank heeft pas 12 van de 24 uur binnen (zoals 14,9 i.p.v. 29,2 kWh).
        "electricity": {
            "usageTotal": 9.8,
            "costsTotal": 3.71,
            "items": [
                {
                    "from": f"2026-12-10T{h + 23 - 24 if h else 23:02d}:00:00.000Z",
                    "till": None,
                    "usage": 0.8 if h < 12 else None,
                    "costs": 0.3,
                }
                for h in range(24)
            ],
        },
        "feedIn": {"usageTotal": 1.6, "costsTotal": -0.31},
        "gas": {"usageTotal": 4.2, "costsTotal": 7.14},
    },
    "userSites": [{"reference": "SITE1", "deliveryStartDate": "2026-03-01"}],
    "invoices": {
        "allInvoices": [
            {"startDate": "2026-11-01", "periodDescription": "November 2026", "totalAmount": 118.4},
            {"startDate": "2026-12-01", "periodDescription": "December 2026", "totalAmount": 636.45},
        ],
        "previousPeriodInvoice": {"startDate": "2026-11-01", "periodDescription": "November 2026", "totalAmount": 118.4},
        "currentPeriodInvoice": {"startDate": "2026-12-01", "periodDescription": "December 2026", "totalAmount": 120.0},
    },
}


# Een volledige dag zoals Frank die per dag geeft (voor 'deze maand').
DAY_USAGE = {
    "electricity": {"usageTotal": 20.0, "costsTotal": 6.0, "items": [{"usage": 0.8} for _ in range(24)]},
    "feedIn": {"usageTotal": 1.0, "costsTotal": -0.1, "items": []},
    "gas": {"usageTotal": 3.0, "costsTotal": 4.5, "items": []},
}
usage_days: list[str] = []
# Frank's maandcijfers (monthInsights); leeg = Frank heeft geen meterstanden.
INSIGHTS: dict[str, dict] = {}
insight_calls: list[str] = []


@pytest.fixture
def frank_api(aioclient_mock: AiohttpClientMocker, prices_response: dict) -> list[dict[str, Any]]:
    """Beantwoord elke GraphQL-query zoals Frank dat zou doen."""
    calls: list[dict[str, Any]] = []
    usage_days.clear()
    insight_calls.clear()

    async def handler(method, url, data):
        calls.append(data)
        q = data["query"]
        if "marketPrices" in q:
            if data["variables"]["date"] == "2026-12-12":
                body = prices_response
            else:
                body = {"data": None, "errors": [{"message": "No marketprices found for segment ELECTRICITY"}]}
        elif "login(" in q:
            ok = data["variables"]["password"] == "goed"
            body = (
                {"data": {"login": {"authToken": "A", "refreshToken": "R"}}}
                if ok
                else {"data": None, "errors": [{"message": "user-error:password-invalid"}]}
            )
        elif "monthSummary" in q:
            body = {"data": ACCOUNT}
        elif "monthInsights" in q:
            period = data["variables"]["date"]
            insight_calls.append(period)
            if period in INSIGHTS:
                body = {"data": {"monthInsights": INSIGHTS[period]}}
            else:
                body = {"data": {"monthInsights": None}, "errors": [{"message": "user-error:missing-meter-readings"}]}
        elif "query Usage" in q:
            usage_days.append(data["variables"]["date"])
            body = {"data": {"periodUsageAndCosts": DAY_USAGE}}
        elif "userSites" in q:
            body = {
                "data": {
                    "userSites": [
                        {
                            "reference": "SITE1",
                            "status": "IN_DELIVERY",
                            "segments": ["ELECTRICITY", "GAS"],
                            "address": {"addressFormatted": "Teststraat 1"},
                        }
                    ]
                }
            }
        else:
            body = {"data": None, "errors": [{"message": "Graphql validation error"}]}
        return AiohttpClientMockResponse("post", url, json=body)

    aioclient_mock.post(API_URL, side_effect=handler)
    return calls


def _state(hass: HomeAssistant, key: str):
    ent_reg = er.async_get(hass)
    entry_id = next(e for e in hass.config_entries.async_entries(DOMAIN)).entry_id
    for prefix in ("", "live_", "account_"):
        eid = ent_reg.async_get_entity_id("binary_sensor" if key == "cheap_now" else "sensor", DOMAIN, f"{entry_id}_{prefix}{key}")
        if eid:
            return hass.states.get(eid)
    raise AssertionError(f"Geen entiteit voor {key}")


async def _setup_meters(hass: HomeAssistant) -> None:
    hass.states.async_set("sensor.p1_import", "1000.000", {"unit_of_measurement": "kWh", "device_class": "energy"})
    hass.states.async_set("sensor.p1_export", "500.000", {"unit_of_measurement": "kWh", "device_class": "energy"})
    hass.states.async_set("sensor.p1_gas", "2000.000", {"unit_of_measurement": "m³", "device_class": "gas"})


METERS = {
    "import_sensor": "sensor.p1_import",
    "export_sensor": "sensor.p1_export",
    "gas_sensor": "sensor.p1_gas",
    "feed_in_mode": "auto",
    "feed_in_markup": 0.0,
}


@pytest.mark.freeze_time(NOW)
async def test_prices_only_with_live_balance(hass: HomeAssistant, frank_api, freezer: FrozenDateTimeFactory) -> None:
    await hass.config.async_set_time_zone("Europe/Amsterdam")
    await _setup_meters(hass)

    result = await hass.config_entries.flow.async_init(DOMAIN, context={"source": config_entries.SOURCE_USER})
    assert result["type"] is FlowResultType.MENU
    result = await hass.config_entries.flow.async_configure(result["flow_id"], {"next_step_id": "prices_only"})
    assert result["step_id"] == "meters"
    result = await hass.config_entries.flow.async_configure(result["flow_id"], METERS)
    assert result["type"] is FlowResultType.CREATE_ENTRY
    await hass.async_block_till_done()

    price = _state(hass, "electricity_price")
    # 09:45-10:00 NL: 0,3704 all-in (zie fixture)
    assert float(price.state) == pytest.approx(0.3704, abs=1e-4)
    assert price.attributes["level"] == "normaal"
    assert len(price.attributes["prices_today"]) == 96
    assert price.attributes["prices_tomorrow"] == []
    assert _state(hass, "cheap_now").state == "off"
    assert float(_state(hass, "price_min").state) == pytest.approx(0.3104, abs=1e-4)
    assert _state(hass, "cheapest_hour").state.startswith("2026-12-12T22:")
    assert float(_state(hass, "gas_price").state) > 1
    # T/m 2026 saldering: teruglevering telt tegen de all-in prijs.
    assert _state(hass, "feed_in_price").state == price.state

    # De stand bij het opstarten is het nulpunt: 1,5 kWh verbruik, 0,5 kWh terug, 0,1 m³ gas.
    hass.states.async_set("sensor.p1_import", "1001.500", {"unit_of_measurement": "kWh"})
    hass.states.async_set("sensor.p1_export", "500.500", {"unit_of_measurement": "kWh"})
    hass.states.async_set("sensor.p1_gas", "2000.100", {"unit_of_measurement": "m³"})
    await hass.async_block_till_done()
    data = hass.config_entries.async_entries(DOMAIN)[0].runtime_data.live
    assert data.today.import_kwh == pytest.approx(1.5)
    assert data.today.import_cost == pytest.approx(1.5 * 0.3704, abs=1e-3)
    assert data.today.export_kwh == pytest.approx(0.5)
    assert data.today.export_revenue == pytest.approx(0.5 * 0.3704, abs=1e-3)
    assert data.today.gas_m3 == pytest.approx(0.1)

    # Wijzigingen binnen 10 s komen alsnog door (nalevering).
    hass.states.async_set("sensor.p1_export", "500.800", {"unit_of_measurement": "kWh"})
    await hass.async_block_till_done()
    freezer.tick(11)
    async_fire_time_changed(hass)
    await hass.async_block_till_done()
    assert float(_state(hass, "today_export_kwh").state) == pytest.approx(0.8)

    # Na 10 s worden de sensoren bijgewerkt.
    freezer.tick(15)
    hass.states.async_set("sensor.p1_import", "1003.100", {"unit_of_measurement": "kWh"})
    await hass.async_block_till_done()
    net = float(_state(hass, "today_net").state)
    assert net == pytest.approx(data.today.net, abs=1e-3)
    assert net < 0


async def test_live_ignores_first_reading_and_resets(hass: HomeAssistant, frank_api, freezer: FrozenDateTimeFactory) -> None:
    """Meterstand die al bestond telt niet als verbruik; een reset van de teller ook niet."""
    freezer.move_to(NOW)
    await hass.config.async_set_time_zone("Europe/Amsterdam")
    await _setup_meters(hass)
    result = await hass.config_entries.flow.async_init(DOMAIN, context={"source": config_entries.SOURCE_USER})
    result = await hass.config_entries.flow.async_configure(result["flow_id"], {"next_step_id": "prices_only"})
    await hass.config_entries.flow.async_configure(result["flow_id"], METERS)
    await hass.async_block_till_done()
    live = hass.config_entries.async_entries(DOMAIN)[0].runtime_data.live

    for value in ("1000.000", "1000.200", "3.000", "3.100"):
        hass.states.async_set("sensor.p1_import", value, {"unit_of_measurement": "kWh"})
        await hass.async_block_till_done()
    assert live.today.import_kwh == pytest.approx(0.3)

    # Volgende dag: dagteller weer op nul (gisteren en deze maand komen van Frank).
    freezer.move_to("2026-12-12 23:00:01+00:00")
    live._midnight(datetime.fromisoformat("2026-12-13T00:00:01+01:00"))
    assert live.today.import_kwh == 0


@pytest.mark.freeze_time(NOW)
async def test_login_flow_and_account(hass: HomeAssistant, frank_api) -> None:
    await hass.config.async_set_time_zone("Europe/Amsterdam")
    result = await hass.config_entries.flow.async_init(DOMAIN, context={"source": config_entries.SOURCE_USER})
    result = await hass.config_entries.flow.async_configure(result["flow_id"], {"next_step_id": "login"})
    result = await hass.config_entries.flow.async_configure(result["flow_id"], {"email": "jij@voorbeeld.nl", "password": "fout"})
    assert result["errors"] == {"base": "invalid_auth"}
    result = await hass.config_entries.flow.async_configure(result["flow_id"], {"email": "jij@voorbeeld.nl", "password": "goed"})
    assert result["step_id"] == "meters"
    result = await hass.config_entries.flow.async_configure(result["flow_id"], {"feed_in_mode": "auto", "feed_in_markup": 0.0})
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["title"] == "Frank Energie – Teststraat 1"
    assert "password" not in result["data"]
    assert result["data"]["auth_token"] == "A"
    await hass.async_block_till_done()

    # Zelfde verschil als de Frank-app: € -72,97
    assert float(_state(hass, "month_difference").state) == pytest.approx(-72.97)
    assert float(_state(hass, "actual_costs_until_reading").state) == pytest.approx(166.74)
    assert float(_state(hass, "yesterday_export_revenue").state) == pytest.approx(0.31 + 1.6 * 0.11085, abs=1e-3)
    # Frank's dagkosten zijn zonder energiebelasting; HAFrank telt die erbij (EB uit de prijzen).
    eb_kwh, eb_m3 = 0.11085, 0.7268
    imp, gas, terug = 3.71 + 9.8 * eb_kwh, 7.14 + 4.2 * eb_m3, 0.31 + 1.6 * eb_kwh  # 2026: saldering
    assert float(_state(hass, "yesterday_import_cost").state) == pytest.approx(imp, abs=1e-3)
    assert float(_state(hass, "yesterday_net").state) == pytest.approx(terug - imp - gas, abs=1e-3)
    assert float(_state(hass, "previous_invoice").state) == pytest.approx(118.4)
    # Onvolledige dag bij Frank is herkenbaar.
    y = _state(hass, "yesterday_import_kwh")
    assert y.attributes["complete"] is False
    assert y.attributes["hours_with_data"] == 12
    assert y.attributes["hours_sum"] == pytest.approx(9.6)
    # Eerste dag: nog geen dagverschil, wel de datum.
    # Deze maand t/m 11 dec uit Frank's dagcijfers: 1-10 dec opgevraagd, 11 dec uit de accountquery.
    assert sorted(usage_days) == [f"2026-12-{d:02d}" for d in range(1, 11)]
    m = _state(hass, "month_import_kwh")
    assert float(m.state) == pytest.approx(10 * 20.0 + 9.8)
    assert m.attributes["month_days"] == 11
    assert m.attributes["month_until"] == "2026-12-11"
    assert float(_state(hass, "month_export_kwh").state) == pytest.approx(10 * 1.0 + 1.6)
    assert float(_state(hass, "month_gas_m3").state) == pytest.approx(10 * 3.0 + 4.2)
    # Afgeronde dagen worden niet opnieuw opgevraagd.
    entry = hass.config_entries.async_entries(DOMAIN)[0]
    await entry.runtime_data.account.async_refresh()
    assert len(usage_days) == 10
    # Zonder P1-meter: geen P1-sensoren.
    ent_reg = er.async_get(hass)
    assert not [e for e in er.async_entries_for_config_entry(ent_reg, entry.entry_id) if "_live_" in e.unique_id]
    d = _state(hass, "day_difference")
    assert d.state == "unknown"
    assert d.attributes["day_date"]

    # Diagnose bevat het ruwe antwoord, zonder tokens of e-mailadres.
    from custom_components.hafrank.diagnostics import async_get_config_entry_diagnostics

    diag = await async_get_config_entry_diagnostics(hass, hass.config_entries.async_entries(DOMAIN)[0])
    assert diag["entry"]["auth_token"] == "**REDACTED**"
    assert diag["entry"]["email"] == "**REDACTED**"
    assert diag["account_raw"]["periodUsageAndCosts"]["electricity"]["usageTotal"] == 9.8
    # Account-query stuurt het token mee.
    acc = [c for c in frank_api if "monthSummary" in c["query"]]
    assert acc and acc[0]["variables"] == {"site": "SITE1", "date": "2026-12-11"}


@pytest.mark.freeze_time(NOW)
async def test_contract_year_and_earlier_months(hass: HomeAssistant, frank_api) -> None:
    """Contractjaar uit Frank's leverdatum; eerdere maanden handmatig uit de app."""
    await hass.config.async_set_time_zone("Europe/Amsterdam")
    result = await hass.config_entries.flow.async_init(DOMAIN, context={"source": config_entries.SOURCE_USER})
    result = await hass.config_entries.flow.async_configure(result["flow_id"], {"next_step_id": "login"})
    result = await hass.config_entries.flow.async_configure(result["flow_id"], {"email": "jij@voorbeeld.nl", "password": "goed"})
    await hass.config_entries.flow.async_configure(result["flow_id"], {"feed_in_mode": "auto", "feed_in_markup": 0.0})
    await hass.async_block_till_done()
    entry = hass.config_entries.async_entries(DOMAIN)[0]

    total = _state(hass, "year_total")
    assert total.attributes["start"] == "2026-03-01"
    assert total.attributes["end"] == "2027-03-01"
    assert float(total.state) == pytest.approx(-72.97)  # alleen december is bekend
    assert total.attributes["missing_months"] == [f"2026-{m:02d}" for m in range(3, 12)]
    assert _state(hass, "year_end").state == "2027-02-28"
    forecast = float(_state(hass, "month_forecast").state)
    assert forecast == pytest.approx(636.45 * 166.74 / 239.71 - 636.45, abs=0.01)
    assert _state(hass, "current_invoice").attributes["termijnen"]["2026-12"] == 636.45

    # Eerdere maanden invullen via Configureren -> Contractjaar.
    result = await hass.config_entries.options.async_init(entry.entry_id)
    assert result["type"] is FlowResultType.MENU
    result = await hass.config_entries.options.async_configure(result["flow_id"], {"next_step_id": "contract"})
    assert result["step_id"] == "contract"
    result = await hass.config_entries.options.async_configure(result["flow_id"], {"contract_start": "2026-03-01"})
    assert result["step_id"] == "months"
    earlier = {f"2026-{m:02d}": -10.0 for m in range(3, 12)}
    earlier["2026-07"] = 25.5  # een maand bijbetalen
    result = await hass.config_entries.options.async_configure(result["flow_id"], earlier)
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert entry.options["contract_start"] is None  # gelijk aan Frank, dus niet overschreven
    await hass.async_block_till_done()

    total = _state(hass, "year_total")
    expected = sum(earlier.values()) - 72.97
    assert float(total.state) == pytest.approx(expected, abs=0.01)
    assert total.attributes["missing_months"] == []
    # Verrekend: maart t/m oktober (oktober op de factuur van december).
    settled = sum(v for k, v in earlier.items() if k <= "2026-10")
    assert float(_state(hass, "year_settled").state) == pytest.approx(settled, abs=0.01)
    assert float(_state(hass, "year_pending").state) == pytest.approx(earlier["2026-11"] - 72.97, abs=0.01)
    assert float(_state(hass, "year_forecast").state) == pytest.approx(expected + 72.97 + forecast, abs=0.02)
    # Meterinstellingen zijn behouden.
    assert entry.options["feed_in_mode"] == "auto"


def test_remember_month() -> None:
    from custom_components.hafrank.coordinator import remember_month

    hist: dict = {}
    assert remember_month(hist, {"last_meter_reading": "2026-11-29", "month_difference": -30.0})
    assert hist["2026-11"]["final"] is False
    assert remember_month(hist, {"last_meter_reading": "2026-11-30", "month_difference": -35.0})
    assert hist["2026-11"]["final"] is True
    # Nieuwe maand: november blijft staan.
    assert remember_month(hist, {"last_meter_reading": "2026-12-02", "month_difference": -5.0})
    assert hist["2026-11"]["difference"] == -35.0
    # Een oudere, onvolledige stand overschrijft een afgesloten maand niet.
    assert not remember_month(hist, {"last_meter_reading": "2026-11-15", "month_difference": 99.0})
    assert hist["2026-11"]["difference"] == -35.0


def test_day_difference_like_the_app() -> None:
    """Dagverschil = stand t/m dag D min stand t/m dag D−1 (cijfers van 11 dec uit de Frank-app)."""
    from custom_components.hafrank.coordinator import day_summary, remember_day

    days: dict = {}
    first = {"last_meter_reading": "2026-12-10", "actual_costs_until_reading": 155.84, "expected_costs_until_reading": 217.92}
    assert remember_day(days, first)
    # Eén dag gezien: nog geen dagverschil.
    assert day_summary(days, datetime(2026, 12, 10).date())["day_difference"] is None
    remember_day(days, {"last_meter_reading": "2026-12-11", "actual_costs_until_reading": 166.74, "expected_costs_until_reading": 239.71})
    d = day_summary(days, datetime(2026, 12, 11).date())
    assert d == {"day_date": "2026-12-11", "day_expected": 21.79, "day_actual": 10.9, "day_difference": -10.89}
    # Op de 1e van de maand is de maandstand zelf de dag.
    remember_day(days, {"last_meter_reading": "2027-01-01", "actual_costs_until_reading": 12.0, "expected_costs_until_reading": 20.0})
    assert day_summary(days, datetime(2027, 1, 1).date())["day_difference"] == -8.0
    # Oude dagen worden opgeruimd.
    remember_day(days, {"last_meter_reading": "2027-03-31", "actual_costs_until_reading": 1.0, "expected_costs_until_reading": 1.0})
    assert "2026-12-10" not in days


@pytest.mark.freeze_time(NOW)
async def test_old_p1_sensors_are_removed(hass: HomeAssistant, frank_api) -> None:
    """Na de update verdwijnen de P1-sensoren voor deze maand en gisteren uit het register."""
    from pytest_homeassistant_custom_component.common import MockConfigEntry

    await hass.config.async_set_time_zone("Europe/Amsterdam")
    await _setup_meters(hass)
    entry = MockConfigEntry(domain=DOMAIN, data={}, options=METERS)
    entry.add_to_hass(hass)
    ent_reg = er.async_get(hass)
    for key in ("month_net", "yesterday_import_kwh", "today_net"):
        ent_reg.async_get_or_create("sensor", DOMAIN, f"{entry.entry_id}_live_{key}", config_entry=entry)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    live = {e.unique_id.split("_live_")[1] for e in er.async_entries_for_config_entry(ent_reg, entry.entry_id) if "_live_" in e.unique_id}
    assert "month_net" not in live and "yesterday_import_kwh" not in live
    assert "today_net" in live
    assert _state(hass, "today_net").attributes["estimate"] is True


@pytest.mark.freeze_time(NOW)
async def test_year_from_frank_month_insights(hass: HomeAssistant, frank_api, monkeypatch) -> None:
    """Eerdere maanden komen van Frank (monthInsights) en gaan voor wat je zelf invulde."""
    monkeypatch.setitem(
        INSIGHTS,
        "2026-11",
        {
            "expectedCosts": 500.0,
            "expectedCostsUntilLastMeterReading": 500.0,
            "actualCostsUntilLastMeterReading": 489.82,
            "lastMeterReadingDate": "2026-11-30",
        },
    )
    monkeypatch.setitem(
        INSIGHTS,
        "2026-12",
        {
            "expectedCosts": 636.45,
            "expectedCostsUntilLastMeterReading": 239.71,
            "actualCostsUntilLastMeterReading": 166.74,
            "lastMeterReadingDate": "2026-12-11",
        },
    )
    await hass.config.async_set_time_zone("Europe/Amsterdam")
    result = await hass.config_entries.flow.async_init(DOMAIN, context={"source": config_entries.SOURCE_USER})
    result = await hass.config_entries.flow.async_configure(result["flow_id"], {"next_step_id": "login"})
    result = await hass.config_entries.flow.async_configure(result["flow_id"], {"email": "jij@voorbeeld.nl", "password": "goed"})
    await hass.config_entries.flow.async_configure(result["flow_id"], {"feed_in_mode": "auto", "feed_in_markup": 0.0})
    await hass.async_block_till_done()
    entry = hass.config_entries.async_entries(DOMAIN)[0]
    # Handmatig ingevuld november wordt genegeerd: Frank weet het zelf.
    hass.config_entries.async_update_entry(entry, options={**entry.options, "manual_months": {"2026-11": 496.34}})
    await hass.async_block_till_done()

    total = _state(hass, "year_total")
    months = {m["month"]: m for m in total.attributes["months"]}
    assert months["2026-11"]["difference"] == pytest.approx(-10.18)
    assert months["2026-11"]["source"] == "frank"
    assert months["2026-11"]["expected"] == 500.0
    assert months["2026-12"]["difference"] == pytest.approx(-72.97)
    assert float(total.state) == pytest.approx(-10.18 - 72.97)
    # Maart t/m oktober: Frank heeft geen meterstanden.
    assert total.attributes["missing_months"] == [f"2026-{m:02d}" for m in range(3, 11)]
    # Afgesloten maanden worden niet opnieuw opgevraagd, de lopende maand wel.
    before = list(insight_calls)
    await entry.runtime_data.account.async_refresh()
    new = insight_calls[len(before) :]
    assert "2026-11" not in new and "2026-12" in new
    # Eenmalige proef met een dag in plaats van een maand, voor de diagnose.
    assert entry.runtime_data.account.day_probe["asked"] == "2026-12-11"
    assert "2026-12-11" in insight_calls
    # Verschil per dag deze maand voor de grafiek (nog geen dagen gezien = leeg).
    days = _state(hass, "month_difference").attributes["days"]
    assert [d["date"] for d in days][:2] == ["2026-12-01", "2026-12-02"] and len(days) == 11


ERE_POSITION = {
    "compliance_year": 2026,
    "effective_fee_pct": 20,
    "indicative_price_per_ere": 0.451,
    "year_ere": 640.2,
    "paid": {"ere": 300.0, "net_eur": 108.0, "price_per_ere": 0.45},
    "payable": {"ere": 100.0, "net_eur": 36.0, "price_per_ere": 0.45},
    "reserved": {"ere": 50.0, "net_eur": 11.1, "price_per_ere": 0.2775},
    "unsold": {"ere": 190.2, "forecast_net_eur": 37.3},
    "forecast_confidence": "medium",
    "total_expected_eur": 230.5,
    "quarters": [
        {"quarter": "2026-Q1", "ere": 150.0, "sold_ere": 150.0, "price_per_ere": 0.48},
        {"quarter": "2026-Q2", "ere": 150.0, "sold_ere": 150.0, "price_per_ere": 0.42},
        {"quarter": "2026-Q3", "ere": 150.0, "sold_ere": 150.0, "price_per_ere": 0.2775},
        {"quarter": "2026-Q4", "ere": 190.2, "sold_ere": 0.0, "price_per_ere": None},
    ],
}
ERE_ENERGY = {
    "total_kwh": 1924.0,
    "total_ere_credits": 640.2,
    "months": [{"month": "2026-11", "kwh": 300.0, "ere_credits": 99.8}, {"month": "2026-12", "kwh": 120.0, "ere_credits": 39.9}],
}


@pytest.fixture
def joulo_api(aioclient_mock: AiohttpClientMocker) -> list[str]:
    """Joulo met token 'jpt_goed'; elk ander token geeft 401."""
    from custom_components.hafrank.const import JOULO_URL

    seen: list[str] = []
    for path, body in (("ere-position", ERE_POSITION), ("energy", ERE_ENERGY)):
        aioclient_mock.get(JOULO_URL + path, json=body)
    return seen


@pytest.mark.freeze_time(NOW)
async def test_joulo_ere(hass: HomeAssistant, frank_api, joulo_api, aioclient_mock: AiohttpClientMocker) -> None:
    from pytest_homeassistant_custom_component.common import MockConfigEntry

    from custom_components.hafrank.diagnostics import async_get_config_entry_diagnostics

    await hass.config.async_set_time_zone("Europe/Amsterdam")
    entry = MockConfigEntry(domain=DOMAIN, data={}, options={"joulo_token": "jpt_geheim"})
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()

    assert float(_state(hass, "ere_year").state) == pytest.approx(640.2)
    assert float(_state(hass, "ere_month").state) == pytest.approx(39.9)
    assert float(_state(hass, "ere_paid").state) == pytest.approx(108.0)
    assert float(_state(hass, "ere_to_receive").state) == pytest.approx(36.0 + 11.1)
    assert float(_state(hass, "ere_unsold").state) == pytest.approx(190.2)
    forecast = _state(hass, "ere_forecast_year")
    assert float(forecast.state) == pytest.approx(230.5)
    assert forecast.attributes["estimate"] is True
    assert float(_state(hass, "ere_price").state) == pytest.approx(0.451)
    assert float(_state(hass, "ere_fee").state) == 20
    year = _state(hass, "ere_year")
    assert [q["quarter"] for q in year.attributes["quarters"]][0] == "2026-Q1"
    assert year.attributes["months"][-1] == {"month": "2026-12", "ere": 39.9, "kwh": 120.0}

    # Juiste aanroep: Bearer-token en het kalenderjaar.
    calls = [c for c in aioclient_mock.mock_calls if "joulo" in str(c[1])]
    assert any("year=2026" in str(c[1]) for c in calls)
    assert any("from=2026-01" in str(c[1]) and "to=2026-12" in str(c[1]) for c in calls)
    assert all(c[3]["Authorization"] == "Bearer jpt_geheim" for c in calls)

    # Het token komt nooit in de diagnose.
    diag = await async_get_config_entry_diagnostics(hass, entry)
    assert "jpt_geheim" not in str(diag)
    assert diag["joulo_parsed"]["ere_paid"] == 108.0


@pytest.mark.freeze_time(NOW)
async def test_joulo_options_and_bad_token(hass: HomeAssistant, frank_api, aioclient_mock: AiohttpClientMocker) -> None:
    from pytest_homeassistant_custom_component.common import MockConfigEntry

    from custom_components.hafrank.const import JOULO_URL

    aioclient_mock.get(JOULO_URL + "ere-position", status=401, json={"error": "invalid token"})
    await hass.config.async_set_time_zone("Europe/Amsterdam")
    entry = MockConfigEntry(domain=DOMAIN, data={}, options={})
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()

    result = await hass.config_entries.options.async_init(entry.entry_id)
    assert result["type"] is FlowResultType.MENU and "joulo" in result["menu_options"]
    result = await hass.config_entries.options.async_configure(result["flow_id"], {"next_step_id": "joulo"})
    result = await hass.config_entries.options.async_configure(result["flow_id"], {"joulo_token": "jpt_fout"})
    assert result["errors"] == {"base": "joulo_auth"}
    # Leeg = Joulo uit; de rest van HAFrank blijft werken.
    result = await hass.config_entries.options.async_configure(result["flow_id"], {"joulo_token": ""})
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert entry.options["joulo_token"] is None
    await hass.async_block_till_done()
    assert _state(hass, "electricity_price").state not in ("unknown", "unavailable")


@pytest.mark.freeze_time(NOW)
async def test_joulo_down_does_not_block_frank(hass: HomeAssistant, frank_api, aioclient_mock: AiohttpClientMocker) -> None:
    from pytest_homeassistant_custom_component.common import MockConfigEntry

    from custom_components.hafrank.const import JOULO_URL

    aioclient_mock.get(JOULO_URL + "ere-position", status=500)
    await hass.config.async_set_time_zone("Europe/Amsterdam")
    entry = MockConfigEntry(domain=DOMAIN, data={}, options={"joulo_token": "jpt_x"})
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    assert _state(hass, "ere_paid").state == "unavailable"
    assert _state(hass, "electricity_price").state not in ("unknown", "unavailable")
