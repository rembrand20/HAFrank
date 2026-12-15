"""Constanten voor HAFrank."""

from datetime import date

DOMAIN = "hafrank"
API_URL = "https://frank-graphql-prod.graphcdn.app/"

CONF_AUTH_TOKEN = "auth_token"
CONF_REFRESH_TOKEN = "refresh_token"
CONF_SITE_REFERENCE = "site_reference"
CONF_SITE_ADDRESS = "site_address"
CONF_IMPORT_SENSOR = "import_sensor"
CONF_EXPORT_SENSOR = "export_sensor"
CONF_GAS_SENSOR = "gas_sensor"
CONF_FEED_IN_MODE = "feed_in_mode"
CONF_FEED_IN_MARKUP = "feed_in_markup"
CONF_CONTRACT_START = "contract_start"
CONF_MANUAL_MONTHS = "manual_months"

FEED_IN_AUTO = "auto"
FEED_IN_NETTING = "saldering"
FEED_IN_MARKET = "marktprijs"
FEED_IN_MODES = [FEED_IN_AUTO, FEED_IN_NETTING, FEED_IN_MARKET]

# Einde van de salderingsregeling in Nederland.
NETTING_END = date(2027, 1, 1)

# Prijzen van morgen worden rond 13:00 gepubliceerd.
TOMORROW_PUBLISH_HOUR = 13

FRONTEND_URL = "/hafrank/hafrank-card.js"

# Joulo: alleen ERE's uitlezen (https://developer.joulo.nl).
CONF_JOULO_TOKEN = "joulo_token"
JOULO_URL = "https://api.joulo.nl/functions/v1/api/"
