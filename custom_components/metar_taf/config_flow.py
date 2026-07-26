"""Config flow for the METAR/TAF Flugwetter integration."""

from __future__ import annotations

import voluptuous as vol

from homeassistant import config_entries
from homeassistant.core import callback
from homeassistant.data_entry_flow import FlowResult

from .const import (
    CONF_ICAO,
    CONF_SCAN_INTERVAL_MINUTES,
    DEFAULT_ICAO,
    DEFAULT_SCAN_INTERVAL_MINUTES,
    DOMAIN,
    MAX_SCAN_INTERVAL_MINUTES,
    MIN_SCAN_INTERVAL_MINUTES,
)
from .coordinator import async_validate_icao


def _user_schema(default_icao: str, default_scan: int) -> vol.Schema:
    return vol.Schema(
        {
            vol.Required(CONF_ICAO, default=default_icao): vol.All(
                str, vol.Upper, vol.Length(min=4, max=4)
            ),
            vol.Required(
                CONF_SCAN_INTERVAL_MINUTES, default=default_scan
            ): vol.All(
                vol.Coerce(int),
                vol.Range(min=MIN_SCAN_INTERVAL_MINUTES, max=MAX_SCAN_INTERVAL_MINUTES),
            ),
        }
    )


def _options_schema(default_scan: int) -> vol.Schema:
    return vol.Schema(
        {
            vol.Required(
                CONF_SCAN_INTERVAL_MINUTES, default=default_scan
            ): vol.All(
                vol.Coerce(int),
                vol.Range(min=MIN_SCAN_INTERVAL_MINUTES, max=MAX_SCAN_INTERVAL_MINUTES),
            )
        }
    )


class MetarTafConfigFlow(config_entries.ConfigFlow, domain=DOMAIN):
    """Handle a config flow for METAR/TAF Flugwetter."""

    VERSION = 1

    async def async_step_user(self, user_input: dict | None = None) -> FlowResult:
        """Fragt ICAO-Code und Abfrageintervall ab."""
        errors: dict[str, str] = {}

        if user_input is not None:
            icao = user_input[CONF_ICAO]
            await self.async_set_unique_id(icao)
            self._abort_if_unique_id_configured()

            if not await async_validate_icao(self.hass, icao):
                errors["base"] = "invalid_icao"
            else:
                return self.async_create_entry(
                    title=f"METAR/TAF {icao}",
                    data={CONF_ICAO: icao},
                    options={CONF_SCAN_INTERVAL_MINUTES: user_input[CONF_SCAN_INTERVAL_MINUTES]},
                )

        return self.async_show_form(
            step_id="user",
            data_schema=_user_schema(DEFAULT_ICAO, DEFAULT_SCAN_INTERVAL_MINUTES),
            errors=errors,
        )

    @staticmethod
    @callback
    def async_get_options_flow(
        config_entry: config_entries.ConfigEntry,
    ) -> MetarTafOptionsFlow:
        """Options-Flow, um das Abfrageintervall nachträglich zu ändern."""
        return MetarTafOptionsFlow(config_entry)


class MetarTafOptionsFlow(config_entries.OptionsFlow):
    """Erlaubt das nachträgliche Ändern des Abfrageintervalls über 'Konfigurieren'."""

    def __init__(self, config_entry: config_entries.ConfigEntry) -> None:
        self._config_entry = config_entry

    async def async_step_init(self, user_input: dict | None = None) -> FlowResult:
        """Einziger Options-Schritt: Abfrageintervall abfragen/ändern."""
        if user_input is not None:
            return self.async_create_entry(title="", data=user_input)

        current = self._config_entry.options.get(
            CONF_SCAN_INTERVAL_MINUTES, DEFAULT_SCAN_INTERVAL_MINUTES
        )
        return self.async_show_form(
            step_id="init", data_schema=_options_schema(current)
        )
