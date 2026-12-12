"""Gedeelde fixtures."""

import json
from pathlib import Path

import pytest

FIXTURES = Path(__file__).parent / "fixtures"


@pytest.fixture(autouse=True)
def auto_enable_custom_integrations(enable_custom_integrations):
    """Laat HA de integratie uit custom_components laden."""
    return


@pytest.fixture
def prices_response() -> dict:
    """Echt API-antwoord van 12 december 2026 (96 kwartieren)."""
    return json.loads((FIXTURES / "prices_2026-12-12.json").read_text())
