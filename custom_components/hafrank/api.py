"""Client voor de (onofficiële) GraphQL-API van Frank Energie.

Alle queries staan in dit bestand, zodat een wijziging aan Frank's kant
op één plek opgelost kan worden.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass, field
from datetime import date, datetime
from typing import Any

import aiohttp

from .const import API_URL

_LOGGER = logging.getLogger(__name__)

Q_PRICES = """
query Prices($date: String!) {
  marketPrices(date: $date, resolution: PT15M) {
    electricityPrices { from till marketPrice marketPriceTax sourcingMarkupPrice energyTaxPrice }
    gasPrices { from till marketPrice marketPriceTax sourcingMarkupPrice energyTaxPrice }
  }
}
"""

M_LOGIN = """
mutation Login($email: String!, $password: String!) {
  login(email: $email, password: $password) { authToken refreshToken }
}
"""

M_RENEW = """
mutation Renew($authToken: String!, $refreshToken: String!) {
  renewToken(authToken: $authToken, refreshToken: $refreshToken) { authToken refreshToken }
}
"""

Q_SITES = """
query Sites {
  userSites { reference status segments deliveryStartDate deliveryEndDate address { addressFormatted } }
}
"""

Q_ACCOUNT = """
query Account($site: String!, $date: String!) {
  me { advancedPaymentAmount }
  monthSummary(siteReference: $site) {
    actualCostsUntilLastMeterReadingDate
    expectedCostsUntilLastMeterReadingDate
    expectedCosts
    lastMeterReadingDate
    gasExcluded
    meterReadingDayCompleteness
  }
  periodUsageAndCosts(date: $date, siteReference: $site) {
    electricity { usageTotal costsTotal items { from till usage costs } }
    feedIn { usageTotal costsTotal items { from till usage costs } }
    gas { usageTotal costsTotal items { from till usage costs } }
  }
  invoices(siteReference: $site) {
    allInvoices { startDate periodDescription totalAmount }
    previousPeriodInvoice { startDate periodDescription totalAmount }
    currentPeriodInvoice { startDate periodDescription totalAmount }
  }
  userSites { reference deliveryStartDate }
}
"""


Q_USAGE = """
query Usage($site: String!, $date: String!) {
  periodUsageAndCosts(date: $date, siteReference: $site) {
    electricity { usageTotal costsTotal items { usage } }
    feedIn { usageTotal costsTotal items { usage } }
    gas { usageTotal costsTotal items { usage } }
  }
}
"""


Q_MONTH_INSIGHTS = """
query MonthInsights($site: String!, $date: String!) {
  monthInsights(date: $date, siteReference: $site) {
    expectedCosts
    expectedCostsUntilLastMeterReading
    actualCostsUntilLastMeterReading
    lastMeterReadingDate
    meterReadingDayCompleteness
  }
}
"""


class FrankError(Exception):
    """Algemene fout bij de Frank-API."""


class FrankAuthError(FrankError):
    """Inloggen mislukt of token verlopen."""


@dataclass(frozen=True)
class Price:
    """Prijs voor één periode (kwartier voor stroom)."""

    start: datetime
    end: datetime
    market: float
    market_tax: float
    markup: float
    energy_tax: float

    @property
    def total(self) -> float:
        """All-in prijs: marktprijs + btw + inkoopvergoeding + energiebelasting."""
        return self.market + self.market_tax + self.markup + self.energy_tax


@dataclass
class DayPrices:
    """Prijzen van één dag."""

    electricity: list[Price] = field(default_factory=list)
    gas: list[Price] = field(default_factory=list)


@dataclass
class Tokens:
    """Tokens van een ingelogde gebruiker."""

    auth: str
    refresh: str


def _dt(value: str) -> datetime:
    return datetime.fromisoformat(value.replace("Z", "+00:00"))


def parse_prices(rows: list[dict[str, Any]] | None) -> list[Price]:
    """Zet API-rijen om naar Price-objecten."""
    return [
        Price(
            start=_dt(r["from"]),
            end=_dt(r["till"]),
            market=float(r["marketPrice"]),
            market_tax=float(r["marketPriceTax"]),
            markup=float(r["sourcingMarkupPrice"]),
            energy_tax=float(r["energyTaxPrice"]),
        )
        for r in rows or []
    ]


class FrankApi:
    """Asynchrone client."""

    def __init__(self, session: aiohttp.ClientSession, tokens: Tokens | None = None) -> None:
        self._session = session
        self.tokens = tokens

    async def _query(self, query: str, variables: dict[str, Any] | None = None, *, auth: bool = False) -> dict[str, Any]:
        headers = {"Content-Type": "application/json"}
        if auth:
            if not self.tokens:
                raise FrankAuthError("Niet ingelogd")
            headers["Authorization"] = f"Bearer {self.tokens.auth}"
        try:
            async with self._session.post(
                API_URL,
                json={"query": query, "variables": variables or {}},
                headers=headers,
                timeout=aiohttp.ClientTimeout(total=30),
            ) as resp:
                if resp.status >= 500:
                    raise FrankError(f"Frank API gaf HTTP {resp.status}")
                body = await resp.json(content_type=None)
        except (aiohttp.ClientError, TimeoutError) as err:
            raise FrankError(f"Verbinding met Frank mislukt: {err}") from err

        errors = body.get("errors") or []
        for err in errors:
            msg = str(err.get("message", ""))
            if "auth" in msg or "password" in msg or "not-authorised" in msg:
                raise FrankAuthError(msg)
        if errors and not body.get("data"):
            raise FrankError("; ".join(str(e.get("message")) for e in errors))
        return body.get("data") or {}

    async def probe_month_insights(self, site: str, period: str) -> dict[str, Any]:
        """Proef: geeft Frank ook cijfers als je een dag vraagt i.p.v. een maand?
        Alleen voor de diagnose; geeft het ruwe antwoord (of de fout) terug."""
        try:
            return {"data": await self._query(Q_MONTH_INSIGHTS, {"site": site, "date": period}, auth=True)}
        except FrankError as err:
            return {"error": str(err)}

    async def prices(self, day: date) -> DayPrices | None:
        """Prijzen van een dag, of None als Frank ze nog niet heeft."""
        try:
            data = await self._query(Q_PRICES, {"date": day.isoformat()})
        except FrankError as err:
            if "No marketprices found" in str(err):
                return None
            raise
        mp = data.get("marketPrices") or {}
        result = DayPrices(parse_prices(mp.get("electricityPrices")), parse_prices(mp.get("gasPrices")))
        return result if result.electricity else None

    async def login(self, email: str, password: str) -> Tokens:
        """Inloggen; geeft tokens terug. Het wachtwoord wordt niet bewaard."""
        data = await self._query(M_LOGIN, {"email": email, "password": password})
        res = data.get("login") or {}
        if not res.get("authToken"):
            raise FrankAuthError("Geen token ontvangen")
        self.tokens = Tokens(res["authToken"], res["refreshToken"])
        return self.tokens

    async def renew(self) -> Tokens:
        """Vernieuw het token met het refresh-token."""
        if not self.tokens:
            raise FrankAuthError("Niet ingelogd")
        data = await self._query(M_RENEW, {"authToken": self.tokens.auth, "refreshToken": self.tokens.refresh})
        res = data.get("renewToken") or {}
        if not res.get("authToken"):
            raise FrankAuthError("Token vernieuwen mislukt")
        self.tokens = Tokens(res["authToken"], res["refreshToken"])
        return self.tokens

    async def sites(self) -> list[dict[str, Any]]:
        """Leveringsadressen van de gebruiker."""
        data = await self._query(Q_SITES, auth=True)
        return data.get("userSites") or []

    async def account(self, site: str, day: date) -> dict[str, Any]:
        """Voorschot, maandoverzicht, verbruik van `day` en facturen."""
        return await self._query(Q_ACCOUNT, {"site": site, "date": day.isoformat()}, auth=True)

    async def month_insights(self, site: str, period: str) -> dict[str, Any] | None:
        """Verwacht en werkelijk van één maand ('2026-11'), ook voor eerdere maanden.
        None als Frank (nog) geen meterstanden voor die maand heeft."""
        try:
            data = await self._query(Q_MONTH_INSIGHTS, {"site": site, "date": period}, auth=True)
        except FrankAuthError:
            raise
        except FrankError as err:
            if "reading" in str(err).lower() or "meter" in str(err).lower():
                return None
            raise
        return data.get("monthInsights")

    async def usage(self, site: str, day: date) -> dict[str, Any]:
        """Verbruik en kosten van één dag (stroom, teruglevering, gas)."""
        data = await self._query(Q_USAGE, {"site": site, "date": day.isoformat()}, auth=True)
        return data.get("periodUsageAndCosts") or {}
