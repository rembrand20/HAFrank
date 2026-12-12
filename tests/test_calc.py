"""Rekenlogica."""

from datetime import UTC, date, datetime, timedelta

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
