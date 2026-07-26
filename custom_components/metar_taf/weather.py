"""Weather platform for the METAR/TAF Flugwetter integration."""

from __future__ import annotations

from homeassistant.components.weather import (
    Forecast,
    WeatherEntity,
    WeatherEntityFeature,
)
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import (
    UnitOfLength,
    UnitOfPressure,
    UnitOfSpeed,
    UnitOfTemperature,
)
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity import DeviceInfo
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .const import CONF_ICAO, DOMAIN
from .coordinator import MetarTafCoordinator


async def async_setup_entry(
    hass: HomeAssistant,
    entry: ConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Set up die METAR/TAF Weather-Entity aus einem Config Entry."""
    coordinator: MetarTafCoordinator = hass.data[DOMAIN][entry.entry_id]
    async_add_entities([MetarTafWeatherEntity(coordinator, entry)])


class MetarTafWeatherEntity(CoordinatorEntity[MetarTafCoordinator], WeatherEntity):
    """Bündelt die METAR-Beobachtung und TAF-Vorhersage als Weather-Entity."""

    _attr_has_entity_name = True
    _attr_name = None
    _attr_native_temperature_unit = UnitOfTemperature.CELSIUS
    _attr_native_pressure_unit = UnitOfPressure.HPA
    _attr_native_wind_speed_unit = UnitOfSpeed.KILOMETERS_PER_HOUR
    _attr_native_visibility_unit = UnitOfLength.KILOMETERS
    _attr_supported_features = WeatherEntityFeature.FORECAST_HOURLY

    def __init__(self, coordinator: MetarTafCoordinator, entry: ConfigEntry) -> None:
        super().__init__(coordinator)
        icao = entry.data[CONF_ICAO]
        station_name = (coordinator.data or {}).get("station_name")
        device_name = f"{station_name} ({icao})" if station_name else f"Flugwetter {icao}"

        self._attr_unique_id = f"{entry.entry_id}_weather"
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, entry.entry_id)},
            name=device_name,
            manufacturer="NOAA Aviation Weather Center",
            model=f"METAR/TAF {icao}",
            configuration_url="https://aviationweather.gov/",
        )

    def _is_night(self) -> bool:
        sun = self.hass.states.get("sun.sun")
        return sun is not None and sun.state == "below_horizon"

    @property
    def condition(self) -> str | None:
        data = self.coordinator.data
        if not data:
            return None
        condition = data.get("condition")
        if condition == "sunny" and self._is_night():
            return "clear-night"
        return condition

    @property
    def native_temperature(self) -> float | None:
        return (self.coordinator.data or {}).get("temperature")

    @property
    def native_pressure(self) -> float | None:
        return (self.coordinator.data or {}).get("pressure")

    @property
    def humidity(self) -> float | None:
        return (self.coordinator.data or {}).get("humidity")

    @property
    def native_wind_speed(self) -> float | None:
        return (self.coordinator.data or {}).get("wind_speed")

    @property
    def native_wind_gust_speed(self) -> float | None:
        return (self.coordinator.data or {}).get("wind_gust")

    @property
    def wind_bearing(self) -> float | None:
        data = self.coordinator.data or {}
        if data.get("wind_direction_variable"):
            return None
        return data.get("wind_direction")

    @property
    def native_visibility(self) -> float | None:
        return (self.coordinator.data or {}).get("visibility")

    async def async_forecast_hourly(self) -> list[Forecast] | None:
        """Liefert die TAF-Vorhersagezeitfenster als Home-Assistant-Forecast."""
        data = self.coordinator.data
        if not data:
            return None

        forecasts: list[Forecast] = []
        for period in data.get("taf_forecast", []):
            if period.get("von") is None:
                continue
            forecasts.append(
                {
                    "datetime": period["von"],
                    "condition": period.get("bedingung"),
                    "native_wind_speed": period.get("windgeschwindigkeit_kmh"),
                    "native_wind_gust_speed": period.get("boeen_kmh"),
                    "wind_bearing": period.get("windrichtung"),
                    "native_visibility": period.get("sicht_km"),
                }
            )
        return forecasts or None
