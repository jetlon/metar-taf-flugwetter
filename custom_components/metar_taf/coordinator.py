"""DataUpdateCoordinator for the METAR/TAF Flugwetter integration."""

from __future__ import annotations

import logging
import math
from datetime import datetime, timedelta, timezone
from typing import Any

import aiohttp
import async_timeout

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed

from .const import (
    CONF_ICAO,
    CONF_SCAN_INTERVAL_MINUTES,
    DEFAULT_SCAN_INTERVAL_MINUTES,
    DOMAIN,
    KT_TO_KMH,
    METAR_URL,
    SM_TO_KM,
    TAF_URL,
)

_LOGGER = logging.getLogger(__name__)

REQUEST_TIMEOUT = 15

_COMPASS_POINTS = [
    "N", "NNO", "NO", "ONO", "O", "OSO", "SO", "SSO",
    "S", "SSW", "SW", "WSW", "W", "WNW", "NW", "NNW",
]

# Vereinfachte Dekodierung gängiger METAR/TAF-Wettercodes (wxString).
# Deckt die in Europa üblichen Meldungen ab, ist aber keine vollständige
# METAR-Wettercode-Implementierung.
_WX_INTENSITY = {"-": "leicht", "+": "stark"}
_WX_DESCRIPTOR = {
    "MI": "seicht", "PR": "teilweise", "BC": "in Bänken", "DR": "treibend",
    "BL": "aufgewirbelt", "SH": "Schauer", "TS": "Gewitter", "FZ": "gefrierend",
}
_WX_PHENOMENON = {
    "DZ": "Sprühregen", "RA": "Regen", "SN": "Schnee", "SG": "Schneegriesel",
    "IC": "Eiskristalle", "PL": "Eiskörner", "GR": "Hagel", "GS": "Graupel",
    "UP": "unbek. Niederschlag", "BR": "Dunst", "FG": "Nebel", "FU": "Rauch",
    "VA": "Vulkanasche", "DU": "Staub", "SA": "Sand", "HZ": "Trübung",
    "PY": "Gischt", "PO": "Staubwirbel", "SQ": "Böenwalze",
    "FC": "Trichterwolke/Tornado", "SS": "Sandsturm", "DS": "Staubsturm",
    "NSW": "keine signifikanten Wetterphänomene mehr",
}

# Bedeckungsgrad-Codes (METAR/TAF-Wolkenschichten und Gesamt-Bewölkung).
_CLOUD_COVER_TEXT = {
    "SKC": "Wolkenlos",
    "CLR": "Wolkenlos",
    "NSC": "Keine signifikante Bewölkung",
    "NCD": "Keine Wolken erkannt",
    "FEW": "Wenige Wolken",
    "SCT": "Aufgelockerte Bewölkung",
    "BKN": "Stark bewölkt",
    "OVC": "Bedeckte Wolken",
    "VV": "Himmel verdeckt",
}


def decode_cloud_cover(code: str | None) -> str | None:
    """Übersetzt einen Bedeckungsgrad-Code (z. B. 'OVC') in ausgeschriebenen deutschen Text."""
    if not code:
        return None
    return _CLOUD_COVER_TEXT.get(code, code)


# Bedeckungsgrad-Rangfolge, um aus einer TAF-Wolkenschichtenliste die
# dichteste Schicht zu bestimmen (METAR liefert das bereits fertig im
# Feld "cover", TAF-Vorhersageperioden aber nicht).
_COVER_RANK = {"SKC": 0, "CLR": 0, "NSC": 0, "NCD": 0, "FEW": 1, "SCT": 2, "BKN": 3, "OVC": 4, "VV": 4}


def _densest_cover_code(clouds: list[dict[str, Any]] | None) -> str | None:
    if not clouds:
        return "SKC"
    return max((c.get("cover") for c in clouds), key=lambda code: _COVER_RANK.get(code, 0))


def to_ha_condition(wx_code: str | None, cover_code: str | None) -> str:
    """Bildet METAR-Wettercode + Bedeckungsgrad auf einen Home-Assistant-Standardzustand ab.

    Vereinfachte Zuordnung für die gängigsten europäischen Meldungen;
    Tag/Nacht-Unterscheidung ("sunny" vs. "clear-night") übernimmt die
    Weather-Entity anhand von sun.sun.
    """
    code = (wx_code or "").upper()

    def has(*tokens: str) -> bool:
        return any(token in code for token in tokens)

    if has("TS"):
        return "lightning-rainy" if has("RA", "SH", "DZ", "GR", "GS", "SN") else "lightning"
    if has("GR", "GS", "PL"):
        return "hail"
    if has("SN", "SG") and has("RA", "DZ"):
        return "snowy-rainy"
    if has("SN", "SG"):
        return "snowy"
    if has("RA", "DZ", "SH"):
        return "pouring" if code.startswith("+") else "rainy"
    if has("FG", "BR", "HZ", "FU", "VA", "DU", "SA"):
        return "fog"
    if has("SQ", "FC", "SS", "DS"):
        return "exceptional"

    if cover_code in ("OVC", "VV", "BKN"):
        return "cloudy"
    if cover_code in ("SCT", "FEW"):
        return "partlycloudy"
    return "sunny"


def calc_relative_humidity(temp_c: float | None, dewpoint_c: float | None) -> float | None:
    """Berechnet die relative Luftfeuchtigkeit aus Temperatur/Taupunkt (Magnus-Formel)."""
    if temp_c is None or dewpoint_c is None:
        return None

    def saturation_vapor_pressure(t: float) -> float:
        return 6.112 * math.exp((17.62 * t) / (243.12 + t))

    humidity = 100 * saturation_vapor_pressure(dewpoint_c) / saturation_vapor_pressure(temp_c)
    return round(min(max(humidity, 0), 100), 1)


def degrees_to_compass(degrees: float | None) -> str | None:
    """Wandelt eine Windrichtung in Grad in die 16-Punkte-Himmelsrichtung um."""
    if degrees is None:
        return None
    index = int((degrees % 360) / 22.5 + 0.5) % 16
    return _COMPASS_POINTS[index]


def decode_weather(code: str | None) -> str | None:
    """Übersetzt einen METAR-Wettercode (z. B. '-SHRA') in einen deutschen Kurztext."""
    if not code:
        return None
    remaining = code
    words: list[str] = []
    if remaining.startswith("VC"):
        words.append("in der Umgebung")
        remaining = remaining[2:]
    elif remaining[0] in _WX_INTENSITY:
        words.append(_WX_INTENSITY[remaining[0]])
        remaining = remaining[1:]
    while len(remaining) >= 2:
        token, remaining = remaining[:2], remaining[2:]
        words.append(_WX_DESCRIPTOR.get(token) or _WX_PHENOMENON.get(token) or token)
    return " ".join(words) if words else code


def _kt_to_kmh(value: float | None) -> float | None:
    return round(value * KT_TO_KMH, 1) if value is not None else None


def _parse_visibility(raw: Any) -> tuple[float | None, bool, str | None]:
    """Wandelt das visib-Feld (Statute Miles, ggf. mit '+') in km um.

    Rückgabe: (Kilometer, mindestens_flag, Rohwert-Text)
    """
    if raw is None:
        return None, False, None
    raw_str = str(raw).strip()
    at_least = raw_str.endswith("+")
    numeric_part = raw_str[:-1] if at_least else raw_str
    try:
        miles = float(numeric_part)
    except ValueError:
        return None, at_least, raw_str
    return round(miles * SM_TO_KM, 1), at_least, raw_str


def _epoch_to_iso(epoch: int | None) -> str | None:
    if epoch is None:
        return None
    return datetime.fromtimestamp(epoch, tz=timezone.utc).isoformat()


def _clouds_to_layers(clouds: list[dict[str, Any]] | None) -> list[dict[str, Any]]:
    return [
        {
            "bedeckung": decode_cloud_cover(layer.get("cover")),
            "bedeckung_code": layer.get("cover"),
            "hoehe_ft": layer.get("base"),
            "typ": layer.get("type"),
        }
        for layer in (clouds or [])
    ]


def _parse_metar(entry: dict[str, Any]) -> dict[str, Any]:
    wdir = entry.get("wdir")
    wind_direction = wdir if isinstance(wdir, (int, float)) else None
    visibility_km, visibility_at_least, visibility_raw = _parse_visibility(entry.get("visib"))
    wx_code = entry.get("wxString")

    return {
        "temperature": entry.get("temp"),
        "dewpoint": entry.get("dewp"),
        "wind_direction": wind_direction,
        "wind_direction_variable": wdir == "VRB",
        "wind_speed": _kt_to_kmh(entry.get("wspd")),
        "wind_gust": _kt_to_kmh(entry.get("wgst")),
        "visibility": visibility_km,
        "visibility_at_least": visibility_at_least,
        "visibility_raw": visibility_raw,
        "pressure": entry.get("altim"),
        "cloud_cover": decode_cloud_cover(entry.get("cover")),
        "cloud_cover_code": entry.get("cover"),
        "cloud_layers": _clouds_to_layers(entry.get("clouds")),
        "flight_category": entry.get("fltCat"),
        "weather_phenomena": decode_weather(wx_code),
        "weather_phenomena_code": wx_code,
        "humidity": calc_relative_humidity(entry.get("temp"), entry.get("dewp")),
        "condition": to_ha_condition(wx_code, entry.get("cover")),
        "raw_metar": entry.get("rawOb"),
        "observation_time": entry.get("reportTime"),
        "station_name": entry.get("name"),
    }


def _parse_taf(entry: dict[str, Any] | None) -> dict[str, Any]:
    if entry is None:
        return {
            "raw_taf": None,
            "taf_valid_from": None,
            "taf_valid_until": None,
            "taf_issued": None,
            "taf_forecast": [],
        }

    periods = []
    for fcst in entry.get("fcsts", []):
        visib_km, visib_at_least, visib_raw = _parse_visibility(fcst.get("visib"))
        clouds = fcst.get("clouds")
        wx_code = fcst.get("wxString")
        periods.append({
            "von": _epoch_to_iso(fcst.get("timeFrom")),
            "bis": _epoch_to_iso(fcst.get("timeTo")),
            "aenderung": fcst.get("fcstChange"),
            "wahrscheinlichkeit": fcst.get("probability"),
            "windrichtung": fcst.get("wdir"),
            "windgeschwindigkeit_kmh": _kt_to_kmh(fcst.get("wspd")),
            "boeen_kmh": _kt_to_kmh(fcst.get("wgst")),
            "sicht_km": visib_km,
            "sicht_mindestens": visib_at_least,
            "sicht_rohwert": visib_raw,
            "wolken": _clouds_to_layers(clouds),
            "wetter": decode_weather(wx_code),
            "bedingung": to_ha_condition(wx_code, _densest_cover_code(clouds)),
        })

    return {
        "raw_taf": entry.get("rawTAF"),
        "taf_valid_from": _epoch_to_iso(entry.get("validTimeFrom")),
        "taf_valid_until": _epoch_to_iso(entry.get("validTimeTo")),
        "taf_issued": entry.get("issueTime"),
        "taf_forecast": periods,
    }


async def async_validate_icao(hass: HomeAssistant, icao: str) -> bool:
    """Prüft per Testabfrage, ob für den ICAO-Code METAR-Daten existieren."""
    session = async_get_clientsession(hass)
    try:
        async with async_timeout.timeout(REQUEST_TIMEOUT):
            async with session.get(METAR_URL, params={"ids": icao, "format": "json"}) as resp:
                resp.raise_for_status()
                data = await resp.json(content_type=None)
    except (aiohttp.ClientError, TimeoutError):
        return False
    return bool(data)


class MetarTafCoordinator(DataUpdateCoordinator[dict[str, Any]]):
    """Koordinator, der METAR- und TAF-Daten der NOAA Aviation Weather API abruft."""

    def __init__(self, hass: HomeAssistant, entry: ConfigEntry) -> None:
        self._icao = entry.data[CONF_ICAO]
        scan_interval_minutes = entry.options.get(
            CONF_SCAN_INTERVAL_MINUTES, DEFAULT_SCAN_INTERVAL_MINUTES
        )
        super().__init__(
            hass,
            _LOGGER,
            name=f"{DOMAIN}_{self._icao}",
            update_interval=timedelta(minutes=scan_interval_minutes),
        )
        self._session = async_get_clientsession(hass)

    async def _fetch_json(self, url: str) -> Any:
        try:
            async with async_timeout.timeout(REQUEST_TIMEOUT):
                async with self._session.get(
                    url, params={"ids": self._icao, "format": "json"}
                ) as resp:
                    resp.raise_for_status()
                    return await resp.json(content_type=None)
        except (aiohttp.ClientError, TimeoutError) as err:
            raise UpdateFailed(f"Fehler beim Abrufen von {url}: {err}") from err

    async def _async_update_data(self) -> dict[str, Any]:
        metar_data = await self._fetch_json(METAR_URL)
        if not metar_data:
            raise UpdateFailed(f"Keine METAR-Daten für Station {self._icao} gefunden")

        taf_data = await self._fetch_json(TAF_URL)

        data = _parse_metar(metar_data[0])
        data.update(_parse_taf(taf_data[0] if taf_data else None))
        return data
