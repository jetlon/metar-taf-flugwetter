"""Constants for the METAR/TAF Flugwetter integration."""

DOMAIN = "metar_taf"

# NOAA Aviation Weather Center - öffentliche, unauthentifizierte JSON-API.
# metar-taf.com selbst kann nicht direkt ausgelesen werden (Cloudflare
# Managed Challenge blockiert einfache HTTP-Requests) - die API liefert
# dieselben METAR/TAF-Rohdaten, die metar-taf.com nur anzeigt.
METAR_URL = "https://aviationweather.gov/api/data/metar"
TAF_URL = "https://aviationweather.gov/api/data/taf"

CONF_ICAO = "icao"
DEFAULT_ICAO = "EDHL"

CONF_SCAN_INTERVAL_MINUTES = "scan_interval_minutes"
DEFAULT_SCAN_INTERVAL_MINUTES = 15
MIN_SCAN_INTERVAL_MINUTES = 5
MAX_SCAN_INTERVAL_MINUTES = 1440

KT_TO_KMH = 1.852
SM_TO_KM = 1.609344
