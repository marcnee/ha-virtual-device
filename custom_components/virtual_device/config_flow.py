"""Config flow for Virtual Device: named services, the devices are their config subentries."""

from __future__ import annotations

from typing import Any

import voluptuous as vol
from homeassistant.config_entries import (
    ConfigEntry,
    ConfigFlow,
    ConfigFlowResult,
    ConfigSubentryFlow,
)
from homeassistant.core import callback
from homeassistant.helpers.selector import TextSelector

from .const import CONF_NAME, DEFAULT_SERVICE_NAME, DOMAIN, SUBENTRY_TYPE_DEVICE
from .device_flow import VirtualDeviceSubentryFlow


class VirtualDeviceConfigFlow(ConfigFlow, domain=DOMAIN):
    """Set up a service. Virtual devices are added to it afterwards."""

    VERSION = 2
    MINOR_VERSION = 2

    async def async_step_user(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        """Ask for the name of the service, which groups its devices."""
        if user_input is not None:
            title = user_input[CONF_NAME].strip() or DEFAULT_SERVICE_NAME
            return self.async_create_entry(title=title, data={})
        name = vol.Required(CONF_NAME, default=DEFAULT_SERVICE_NAME)
        return self.async_show_form(step_id="user", data_schema=vol.Schema({name: TextSelector()}))

    @classmethod
    @callback
    def async_get_supported_subentry_types(
        cls, config_entry: ConfigEntry
    ) -> dict[str, type[ConfigSubentryFlow]]:
        """Virtual devices are subentries of the service."""
        return {SUBENTRY_TYPE_DEVICE: VirtualDeviceSubentryFlow}
