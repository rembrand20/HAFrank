"""Rekenlogica."""

from datetime import UTC, date, datetime, timedelta

import pytest

from custom_components.hafrank.api import parse_prices
from custom_components.hafrank.calc import (
    Ledger,
    cheapest_block,
    feed_in_mode_for,
    feed_in_price,
    level,
    meter_delta,
    price_at,
)


def _prices(resp):
    return parse_prices(resp["data"]["marketPrices"]["electricityPrices"])


def test_parse_and_total(prices_response):
    prices = _prices(prices_response)
    assert len(prices) == 96
    first = prices[0]
    assert first.end - first.start == timedelta(minutes=15)
    assert round(first.total, 4) == 0.3892


def test_price_at_and_level(prices_response):
    prices = _prices(prices_response)
    moment = datetime(2026, 12, 12, 8, 50, tzinfo=UTC)  # 09:50 NL
    p = price_at(prices, moment)
    assert p.start == datetime(2026, 12, 12, 8, 45, tzinfo=UTC)
    assert level(prices, p) == "normaal"
    assert level(prices, min(prices, key=lambda x: x.total)) == "goedkoop"
    assert level(prices, max(prices, key=lambda x: x.total)) == "duur"


def test_cheapest_block(prices_response):
    prices = _prices(prices_response)
    moment = datetime(2026, 12, 12, 8, 50, tzinfo=UTC)
    start, avg = cheapest_block(prices, 4, moment)
    assert start >= datetime(2026, 12, 12, 8, 45, tzinfo=UTC)
    # Geen ander blok van 4 kwartieren vanaf nu is goedkoper.
    future = [p for p in prices if p.end > moment]
    best = min(sum(p.total for p in future[i : i + 4]) / 4 for i in range(len(future) - 3))
    assert abs(avg - best) < 1e-9


def test_feed_in_modes(prices_response):
    p = _prices(prices_response)[0]
    assert feed_in_mode_for("auto", date(2026, 12, 31)) == "saldering"
    assert feed_in_mode_for("auto", date(2027, 1, 1)) == "marktprijs"
    assert feed_in_price(p, "auto", 0.0, date(2026, 12, 12)) == p.total
    assert feed_in_price(p, "auto", -0.01, date(2027, 1, 2)) == p.market - 0.01
    assert feed_in_price(p, "saldering", 0.0, date(2027, 1, 2)) == p.total


def test_ledger_and_delta():
    led = Ledger()
    led.add_import(2.0, 0.35)
    led.add_export(1.0, 0.20)
    led.add_gas(1.0, 1.70)
    assert round(led.net, 4) == round(0.20 - 0.70 - 1.70, 4)
    assert Ledger(led.as_dict()).net == led.net
    assert meter_delta(None, 100, 25) == 0
    assert meter_delta(100, 100.5, 25) == 0.5
    assert meter_delta(100, 99, 25) == 0  # teller gereset
    assert meter_delta(100, 200, 25) == 0  # storing


def test_contract_year():
    from custom_components.hafrank.calc import contract_year, months_between

    assert contract_year(date(2024, 3, 15), date(2026, 12, 12)) == (date(2026, 3, 15), date(2027, 3, 15))
    assert contract_year(date(2024, 3, 15), date(2026, 3, 14)) == (date(2025, 3, 15), date(2026, 3, 15))
    assert contract_year(date(2024, 2, 29), date(2026, 12, 1)) == (date(2026, 2, 28), date(2027, 2, 28))
    assert months_between(date(2026, 3, 15), date(2027, 3, 15))[0] == "2026-03"
    assert len(months_between(date(2026, 3, 15), date(2027, 3, 15))) == 12
    assert months_between(date(2026, 3, 15), date(2027, 3, 15))[-1] == "2027-02"


def test_month_forecast_matches_app():
    from custom_components.hafrank.calc import month_forecast

    # App t/m 11 dec: verwacht 239,71, werkelijk 166,74. Stel hele maand verwacht 636,45.
    f = month_forecast(166.74, 239.71, 636.45)
    assert round(f, 2) == round(636.45 * 166.74 / 239.71 - 636.45, 2)
    assert f < 0
    assert month_forecast(None, 239.71, 636.45) is None


def test_year_summary():
    from custom_components.hafrank.calc import year_summary

    stored = {
        "2026-11": {"difference": -40.0, "final": True},
        "2026-12": {"difference": -72.97, "final": False},
    }
    manual = {"2026-09": 10.0, "2026-10": -20.0, "2026-11": -999.0}  # opgeslagen gaat voor handmatig
    s = year_summary(date(2026, 9, 1), date(2027, 9, 1), "2026-12", stored, manual, forecast=-190.0)
    assert s["total"] == round(10 - 20 - 40 - 72.97, 2)
    # Verrekend: maanden t/m oktober (oktober komt op de factuur van december).
    assert s["settled"] == -10.0
    assert s["pending"] == round(-40 - 72.97, 2)
    assert s["total_with_forecast"] == round(10 - 20 - 40 - 190, 2)
    assert s["missing_months"] == []
    assert [m["month"] for m in s["months"]] == ["2026-09", "2026-10", "2026-11", "2026-12"]
    s2 = year_summary(date(2026, 9, 1), date(2027, 9, 1), "2026-12", stored, {}, None)
    assert s2["missing_months"] == ["2026-09", "2026-10"]


def test_energy_tax_matches_frank_app():
    """11 december: HAFrank toonde -6,83, de Frank-app 10,90 werkelijk."""
    from custom_components.hafrank.calc import add_energy_tax

    d = {
        "yesterday_import_kwh": 14.9,
        "yesterday_import_cost": 3.70,
        "yesterday_export_kwh": 1.9,
        "yesterday_export_revenue": 0.35,
        "yesterday_gas_m3": 3.54,
        "yesterday_gas_cost": 3.48,
    }
    add_energy_tax(d, 0.11085, 0.7268, netting=True)
    assert round(d["yesterday_net"], 2) == -10.84  # Frank: 10,90 (rest: vaste kosten)
    assert d["yesterday_excl_energy_tax"]["import_cost"] == 3.70


def test_book_hours(prices_response):
    from custom_components.hafrank.calc import book_hours, hour_price

    prices = _prices(prices_response)
    h = datetime(2026, 12, 12, 8, 0, tzinfo=UTC)  # 09:00-10:00 NL
    hp = hour_price(prices, h)
    quarters = [p for p in prices if h <= p.start < h + timedelta(hours=1)]
    assert len(quarters) == 4
    assert hp.total == pytest.approx(sum(p.total for p in quarters) / 4)

    day = datetime(2026, 12, 11, 23, 0, tzinfo=UTC)
    books = book_hours(
        {"import": [(h, 2.0), (h - timedelta(hours=1), 1.0)], "export": [(h, 0.5)]},
        lambda kind, start: hour_price(prices, start),
        {"today": (day, day + timedelta(days=1)), "before": (day - timedelta(days=1), day)},
        "saldering",
        0.0,
    )
    assert books["today"].import_kwh == 3.0
    assert books["today"].export_revenue == pytest.approx(0.5 * hp.total)
    assert books["before"].import_kwh == 0
