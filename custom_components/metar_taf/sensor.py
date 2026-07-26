"""Sensor platform for the METAR/TAF Flugwetter integration."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from homeassistant.components.sensor import (
    SensorDeviceClass,
    SensorEntity,
    SensorEntityDescription,
    SensorStateClass,
)
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import (
    UnitOfLength,
    UnitOfPressure,
    UnitOfSpeed,
    UnitOfTemperature,
)
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity import DeviceInfo, EntityCategory
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.helpers.update_coordinator import CoordinatorEntity
from homeassistant.util import dt as dt_util

from .const import CONF_ICAO, DOMAIN
from .coordinator import MetarTafCoordinator, degrees_to_compass


@dataclass(frozen=True, kw_only=True)
class MetarTafSensorDescription(SensorEntityDescription):
    """Beschreibt einen einzelnen METAR/TAF-Messwert."""


SENSOR_DESCRIPTIONS: tuple[MetarTafSensorDescription, ...] = (
    MetarTafSensorDescription(
        key="temperature",
        translation_key="temperature",
        name="Temperatur",
        native_unit_of_measurement=UnitOfTemperature.CELSIUS,
        device_class=SensorDeviceClass.TEMPERATURE,
        state_class=SensorStateClass.MEASUREMENT,
    ),
    MetarTafSensorDescription(
        key="dewpoint",
        translation_key="dewpoint",
        name="Taupunkt",
        native_unit_of_measurement=UnitOfTemperature.CELSIUS,
        device_class=SensorDeviceClass.TEMPERATURE,
        state_class=SensorStateClass.MEASUREMENT,
    ),
    MetarTafSensorDescription(
        key="wind_direction",
        translation_key="wind_direction",
        name="Windrichtung",
        icon="mdi:compass-outline",
    ),
    MetarTafSensorDescription(
        key="wind_speed",
        translation_key="wind_speed",
        name="Windgeschwindigkeit",
        native_unit_of_measurement=UnitOfSpeed.KILOMETERS_PER_HOUR,
        device_class=SensorDeviceClass.WIND_SPEED,
        state_class=SensorStateClass.MEASUREMENT,
    ),
    MetarTafSensorDescription(
        key="wind_gust",
        translation_key="wind_gust",
        name="Windböen",
        native_unit_of_measurement=UnitOfSpeed.KILOMETERS_PER_HOUR,
        device_class=SensorDeviceClass.WIND_SPEED,
        state_class=SensorStateClass.MEASUREMENT,
    ),
    MetarTafSensorDescription(
        key="visibility",
        translation_key="visibility",
        name="Sichtweite",
        native_unit_of_measurement=UnitOfLength.KILOMETERS,
        device_class=SensorDeviceClass.DISTANCE,
        state_class=SensorStateClass.MEASUREMENT,
    ),
    MetarTafSensorDescription(
        key="pressure",
        translation_key="pressure",
        name="Luftdruck (QNH)",
        native_unit_of_measurement=UnitOfPressure.HPA,
        device_class=SensorDeviceClass.PRESSURE,
        state_class=SensorStateClass.MEASUREMENT,
    ),
    MetarTafSensorDescription(
        key="cloud_cover",
        translation_key="cloud_cover",
        name="Bewölkung",
        icon="mdi:weather-cloudy",
    ),
    MetarTafSensorDescription(
        key="flight_category",
        translation_key="flight_category",
        name="Flugkategorie",
        icon="mdi:airplane",
    ),
    MetarTafSensorDescription(
        key="weather_phenomena",
        translation_key="weather_phenomena",
        name="Wetterphänomene",
        icon="mdi:weather-pouring",
    ),
    MetarTafSensorDescription(
        key="observation_time",
        translation_key="observation_time",
        name="Beobachtungszeit",
        device_class=SensorDeviceClass.TIMESTAMP,
        entity_category=EntityCategory.DIAGNOSTIC,
    ),
    MetarTafSensorDescription(
        key="taf_valid_until",
        translation_key="taf_valid_until",
        name="TAF gültig bis",
        icon="mdi:calendar-clock",
        device_class=SensorDeviceClass.TIMESTAMP,
    ),
)


async def async_setup_entry(
    hass: HomeAssistant,
    entry: ConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Set up METAR/TAF sensors from a config entry."""
    coordinator: MetarTafCoordinator = hass.data[DOMAIN][entry.entry_id]

    async_add_entities(
        MetarTafSensor(coordinator, entry, description)
        for description in SENSOR_DESCRIPTIONS
    )


class MetarTafSensor(CoordinatorEntity[MetarTafCoordinator], SensorEntity):
    """Repräsentiert einen einzelnen METAR/TAF-Messwert."""

    entity_description: MetarTafSensorDescription
    _attr_has_entity_name = True

    def __init__(
        self,
        coordinator: MetarTafCoordinator,
        entry: ConfigEntry,
        description: MetarTafSensorDescription,
    ) -> None:
        super().__init__(coordinator)
        self.entity_description = description
        icao = entry.data[CONF_ICAO]
        station_name = (coordinator.data or {}).get("station_name")
        device_name = f"{station_name} ({icao})" if station_name else f"Flugwetter {icao}"

        self._attr_unique_id = f"{entry.entry_id}_{description.key}"
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, entry.entry_id)},
            name=device_name,
            manufacturer="NOAA Aviation Weather Center",
            model=f"METAR/TAF {icao}",
            configuration_url="https://aviationweather.gov/",
        )

    @property
    def native_value(self):
        """Aktuellen Wert aus den zuletzt geladenen Koordinator-Daten liefern."""
        if self.coordinator.data is None:
            return None
        value = self.coordinator.data.get(self.entity_description.key)
        if self.entity_description.device_class == SensorDeviceClass.TIMESTAMP:
            return dt_util.parse_datetime(value) if value else None
        if self.entity_description.key == "weather_phenomena":
            return value or "Kein signifikantes Wetter"
        if self.entity_description.key == "wind_direction":
            data = self.coordinator.data
            if data.get("wind_direction_variable"):
                return "Variabel"
            return degrees_to_compass(value)
        return value

    @property
    def extra_state_attributes(self) -> dict[str, Any] | None:
        """Zusätzliche Attribute je nach Sensor-Typ."""
        data = self.coordinator.data
        if data is None:
            return None
        key = self.entity_description.key

        if key == "wind_direction":
            return {
                "grad": data.get("wind_direction"),
                "variabel": data.get("wind_direction_variable", False),
            }
        if key == "visibility":
            return {
                "mindestens": data.get("visibility_at_least", False),
                "rohwert": data.get("visibility_raw"),
            }
        if key == "cloud_cover":
            return {
                "code": data.get("cloud_cover_code"),
                "schichten": data.get("cloud_layers", []),
            }
        if key == "flight_category":
            return {"roh_metar": data.get("raw_metar")}
        if key == "weather_phenomena":
            return {"code": data.get("weather_phenomena_code")}
        if key == "taf_valid_until":
            return {
                "roh_taf": data.get("raw_taf"),
                "gueltig_von": data.get("taf_valid_from"),
                "herausgegeben": data.get("taf_issued"),
                "vorhersage": data.get("taf_forecast", []),
            }
        return None
